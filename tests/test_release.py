"""Exercise the public install commands against disposable skill directories."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".agents/skills"
sys.path.insert(0, str(ROOT))

import install
from scripts.build_release import build


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.package = self.root / "dev-team.pyz"
        build(self.package)
        self.codex = self.root / ".agents/skills"
        self.claude = self.root / ".claude/skills"

    def run_installer(self, *args, script=None, success=True):
        result = subprocess.run(
            [sys.executable, script or self.package, *args, "--project", self.root],
            cwd=self.root, text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    def check_links(self, path):
        text = path.read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)]+)\)", text):
            if "://" not in link:
                target = path.parent / link.split("#")[0]
                self.assertTrue(target.exists(), f"Broken link in {path}: {link}")

    def test_skill_metadata_and_links(self):
        self.assertEqual({p.name for p in SOURCE.iterdir()}, set(install.SKILLS))
        for name in install.SKILLS:
            self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
            self.assertLessEqual(len(name), 64)
            folder = SOURCE / name
            self.assertEqual((ROOT / ".claude/skills" / name).resolve(), folder)
            text = (folder / "SKILL.md").read_text(encoding="utf-8")
            self.assertRegex(text, rf"^---\nname: {name}\ndescription: [^\n]{{1,1024}}\n---\n\s*\S")
        for path in [*SOURCE.rglob("*.md"), *ROOT.glob("*.md"), *ROOT.glob("docs/*.md")]:
            self.check_links(path)

    def test_package_and_checkout_install_the_same_files(self):
        self.run_installer("codex", script=ROOT / "install.py")
        self.assertFalse(self.claude.exists())
        self.run_installer("claude")
        self.run_installer("both")
        config = self.root / ".dev-team/teams"
        config.parent.mkdir()
        config.write_text('{"docs":{"writer":"developer"}}', encoding="utf-8")
        for folder in (self.codex, self.claude):
            self.assertEqual({p.name for p in folder.iterdir()}, set(install.SKILLS))
            for path in SOURCE.rglob("*.md"):
                installed = folder / path.relative_to(SOURCE)
                self.assertEqual(installed.read_bytes(), path.read_bytes())
                self.check_links(installed)
            for name in ("teams.py", "limits.py", "progress.py", "progress_state.py", "knowledge.py",
                         "github_intake.py", "github_handoff.py"):
                path = Path("dev-team/scripts") / name
                self.assertEqual((folder / path).read_bytes(), (SOURCE / path).read_bytes())
            scripts = folder / "dev-team/scripts"
            roster = subprocess.run(
                [sys.executable, "-B", scripts / "teams.py", "docs", "--add", "qa=tester"],
                cwd=self.root, check=True, capture_output=True, timeout=10,
            )
            workers = json.loads(roster.stdout)["worker_count"]
            reservation = subprocess.run(
                [sys.executable, "-B", scripts / "limits.py", "--launches", str(workers)],
                input=b'{"launches":0,"retries":0,"max_launches":4,"max_retries":0}',
                cwd=self.root, check=True, capture_output=True, timeout=10,
            )
            self.assertEqual(json.loads(reservation.stdout)["remaining"], {"launches": 1, "retries": 0})
            self.assertEqual((folder / "dev-team/LICENSE").read_bytes(), (ROOT / "LICENSE").read_bytes())
        self.run_installer("codex", "--uninstall")
        self.assertTrue((self.claude / "dev-team").exists())
        self.run_installer("both", "--uninstall")
        self.run_installer("both", "--uninstall")
        for folder in (self.codex, self.claude):
            self.assertEqual(list(folder.iterdir()), [])

    def test_installed_github_workflow_in_both_layouts_and_packages(self):
        sha = "a" * 40
        for installer in (ROOT / "install.py", self.package):
            self.run_installer("both", script=installer)
            for layout in (self.codex, self.claude):
                with self.subTest(installer=installer.name, layout=layout):
                    scripts = layout / "dev-team/scripts"
                    selection = subprocess.run(
                        [sys.executable, "-E", scripts / "github_intake.py", "parse", "Team/Repo#1"],
                        cwd=self.root, check=True, capture_output=True, timeout=10,
                    )
                    issue = json.loads(selection.stdout)
                    target = {"account": "dev", "repo": issue["repo"], "issue": issue["url"],
                              "head": "feature", "base": "main", "commit": sha}
                    request = {
                        "version": 1, "target": target, "private_content": False,
                        "history": {"state": "none", "pr": None},
                        "approval": {"scope": target, "push": False, "create": True, "private_content": False},
                        "observed": {
                            "account": "dev", "repo": issue["repo"],
                            "issue": {"url": issue["url"], "number": issue["number"]},
                            "local_head": "feature", "local_commit": sha,
                            "remote": {"head": "feature", "head_commit": sha, "base": "main", "base_exists": True},
                            "push_target": None, "existing": {"complete": True, "all_states": False, "pulls": []},
                        },
                    }
                    handoff = subprocess.run(
                        [sys.executable, "-E", scripts / "github_handoff.py", "prepare"],
                        cwd=self.root, check=True, input=json.dumps(request).encode(), capture_output=True, timeout=10,
                    )
                    self.assertEqual(json.loads(handoff.stdout)["decision"], "create")
                    self.assertFalse((scripts / "__pycache__").exists())
            self.run_installer("both", "--uninstall", script=installer)

    def test_dashboard_upgrade_and_uninstall_preserve_project_files(self):
        legacy_bundle = install.bundle()
        for name in ("references/progress.md", "scripts/progress.py", "scripts/progress_state.py"):
            del legacy_bundle[f"dev-team/{name}"]
        with patch.object(install, "bundle", return_value=legacy_bundle):
            install.manage([self.codex, self.claude], "install")

        snapshot = {
            "version": 1,
            "project": "Build a guide",
            "updated_at": "2026-12-13T10:00:00+00:00",
            "next_action": "Review the opening section",
            "tasks": [],
        }
        records = {
            ".dev-team/progress.json": json.dumps(snapshot).encode(),
            ".dev-team/teams": b'{"docs":{"writer":"developer"}}',
            ".dev-team/models": b'{"roles":{"tester":"sol"}}',
            "DEV-TEAM-PLAN.md": b"# Approved plan\n\nUsed two worker launches.\n",
        }
        for name, content in records.items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(content)

        self.run_installer("codex", "--update", script=ROOT / "install.py")
        self.run_installer("claude", "--update")
        outputs = {}
        for folder in (self.codex, self.claude):
            output = self.root / f"{folder.parent.name[1:]}-dashboard.html"
            command = [sys.executable, "-E", folder / "dev-team/scripts/progress.py"]
            report = subprocess.run(command, cwd=self.root, check=True,
                                    capture_output=True, text=True, timeout=10)
            self.assertIn(snapshot["next_action"], report.stdout)
            self.assertIn("No tasks recorded", report.stdout)
            subprocess.run([*command, "--project", self.root, "--html", output], cwd=self.root.parent,
                           check=True, capture_output=True, timeout=10)
            outputs[output.name] = output.read_bytes()
            self.assertIn(b"Build a guide", outputs[output.name])
            self.assertFalse((folder / "dev-team/scripts/__pycache__").exists())
        self.assertEqual(outputs["agents-dashboard.html"], outputs["claude-dashboard.html"])

        self.run_installer("both", "--update")
        self.run_installer("both", "--uninstall", script=ROOT / "install.py")
        for name, content in {**records, **outputs}.items():
            self.assertEqual((self.root / name).read_bytes(), content)

    def test_knowledge_upgrade_and_uninstall_in_both_layouts_and_packages(self):
        added = ("references/knowledge.md", "scripts/knowledge.py")
        legacy_bundle = install.bundle()
        for name in added:
            del legacy_bundle[f"dev-team/{name}"]
        content = (
            b"# Project knowledge\n\n## keep-ids\n- Kind: decision\n- Fact: Keep note IDs stable.\n"
            b"- Why: Links use them.\n- Source: Approved by the developer.\n- Confirmed: 2027-01-01\n"
        )
        knowledge = self.root / ".dev-team/knowledge.md"
        knowledge.parent.mkdir()
        knowledge.write_bytes(content)

        for installer in (ROOT / "install.py", self.package):
            with patch.object(install, "bundle", return_value=legacy_bundle):
                install.manage([self.codex, self.claude], "install")
            for layout in (self.codex, self.claude):
                self.assertFalse(any((layout / "dev-team" / name).exists() for name in added))
            self.run_installer("both", "--update", script=installer)
            for layout in (self.codex, self.claude):
                with self.subTest(installer=installer.name, layout=layout):
                    for name in added:
                        path = Path("dev-team") / name
                        self.assertEqual((layout / path).read_bytes(), (SOURCE / path).read_bytes())
                    scripts = layout / "dev-team/scripts"
                    report = subprocess.run(
                        [sys.executable, "-E", scripts / "knowledge.py", "--kind", "decision"],
                        cwd=self.root, check=True, capture_output=True, timeout=10,
                    )
                    self.assertEqual(json.loads(report.stdout)["entries"][0]["id"], "keep-ids")
                    self.assertFalse((scripts / "__pycache__").exists())
            self.run_installer("both", "--uninstall", script=installer)
            self.assertFalse((self.codex / "dev-team").exists())
            self.assertEqual(knowledge.read_bytes(), content)
            self.assertEqual(list(knowledge.parent.iterdir()), [knowledge])

    def test_update_and_preserve_local_edits(self):
        self.run_installer("both")
        updated = self.root / "new release"
        shutil.copytree(SOURCE, updated / ".agents/skills")
        for file in ("install.py", "LICENSE"):
            shutil.copy(ROOT / file, updated)
        path = Path("dev-team/SKILL.md")
        new = updated / ".agents/skills" / path
        new.write_text(new.read_text() + "\nUpdated.\n")
        self.run_installer("both", script=updated / "install.py", success=False)
        self.run_installer("both", "--update", script=updated / "install.py")
        for folder in (self.codex, self.claude):
            self.assertEqual((folder / path).read_bytes(), new.read_bytes())
        extra = self.claude / "maintenance-team/local.md"
        extra.write_text("local edit")
        for operation in ("--update", "--uninstall"):
            self.run_installer("both", operation, success=False)
            self.assertEqual(extra.read_text(), "local edit")
            self.assertEqual((self.codex / path).read_bytes(), new.read_bytes())

    def test_unmanaged_conflict_and_dangling_symlink(self):
        conflict = self.claude / "full-dev-team"
        conflict.mkdir(parents=True)
        self.run_installer("both", success=False)
        self.assertFalse((self.codex / "dev-team").exists())
        conflict.rmdir()
        conflict.symlink_to(self.root / "missing")
        self.run_installer("both", success=False)
        self.assertTrue(conflict.is_symlink())
        self.assertFalse((self.codex / "dev-team").exists())

    def test_rollback_on_mid_operation_failure(self):
        self.run_installer("both")
        rename = Path.rename

        def fail_once(path, target):
            if path == self.claude / "medium-dev-team":
                raise OSError("injected interruption")
            return rename(path, target)

        with patch.object(Path, "rename", fail_once), self.assertRaisesRegex(OSError, "injected"):
            install.manage([self.codex, self.claude], "uninstall")
        for folder in (self.codex, self.claude):
            self.assertEqual({p.name for p in folder.iterdir()}, set(install.SKILLS))
        self.run_installer("both", "--uninstall")


if __name__ == "__main__":
    unittest.main()
