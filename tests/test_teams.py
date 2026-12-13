"""Offline tests of the public team-selection command."""

from contextlib import ExitStack, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch


SKILL = Path(__file__).resolve().parents[1] / ".agents/skills/dev-team"
SCRIPT = SKILL / "scripts/teams.py"


class TeamTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.project = self.root / "project"
        self.home = self.root / "personal"
        self.shared = self.project / ".dev-team/teams"
        self.personal = self.home / ".dev-team/teams"
        for path in (self.shared, self.personal):
            path.parent.mkdir(parents=True)

    def run_cli(self, *args, error=None):
        stdout, stderr = StringIO(), StringIO()
        with ExitStack() as stack:
            stack.enter_context(patch.object(Path, "home", return_value=self.home))
            stack.enter_context(patch.object(Path, "cwd", return_value=self.project))
            stack.enter_context(patch.object(sys, "argv", [str(SCRIPT), *map(str, args)]))
            stack.enter_context(redirect_stdout(stdout))
            stack.enter_context(redirect_stderr(stderr))
            if error:
                failure = stack.enter_context(self.assertRaises(SystemExit))
            runpy.run_path(str(SCRIPT), run_name="__main__")
        if error:
            self.assertEqual(failure.exception.code, 2)
            self.assertIn(error, stderr.getvalue())
            self.assertEqual(stdout.getvalue(), "")
            return
        return json.loads(stdout.getvalue())

    def test_personal_lookup_and_complete_project_replacement(self):
        self.personal.write_text('{"web":{"api":"developer","qa":"tester"},"docs":{"writer":"developer"}}')
        self.assertEqual(self.run_cli("web")["source"], "personal")
        self.shared.write_text('{"web":{"site":"developer"}}')
        result = self.run_cli("web", "--project", self.project)
        self.assertEqual(result["source"], "project")
        self.assertEqual(result["roles"], {"lead": "lead", "planner": "planner", "site": "developer"})
        self.assertEqual(self.run_cli("docs")["source"], "personal")
        self.assertIsNone(result["preset"])

    def test_documented_team_and_one_run_edits(self):
        example = (SKILL / "references/teams.md").read_text(encoding="utf-8").split("```json\n")[1].split("```")[0]
        self.shared.write_text(example)
        result = self.run_cli("docs", "--add", "qa=tester")
        self.assertEqual(result["count"], 4)
        self.assertEqual(result["worker_count"], 3)
        self.assertEqual(result["roles"]["qa"], "tester")
        self.assertEqual(result["overrides"]["add"], {"qa": "tester"})
        self.assertEqual(self.run_cli("web", "--remove", "ux")["count"], 5)
        self.assertEqual(self.shared.read_text(), example)
        self.assertEqual(self.run_cli("docs")["count"], 3)

    def test_explicit_presets_keep_their_roles_and_ignore_custom_config(self):
        self.shared.write_text('{"small":{"api":"developer","editor":"reviewer"}}')
        self.assertEqual(self.run_cli("small")["count"], 4)
        sizes = {"small": 3, "maintenance": 3, "medium": 5, "large": 7, "full": 9}
        for preset, count in sizes.items():
            with self.subTest(preset=preset):
                roster = self.run_cli("--preset", preset)
                self.assertEqual(roster["preset"], preset)
                self.assertEqual(roster["source"], "preset")
                self.assertEqual(roster["count"], count)
                self.assertEqual(roster["worker_count"], count - 1)
        self.shared.write_text("malformed")
        roster = self.run_cli("--preset", "medium", "--add", "ux=designer")
        self.assertEqual(roster["roles"]["ux"], "designer")
        self.assertEqual(roster["roles"]["tester"], "tester")
        self.assertEqual(roster["count"], 6)
        self.run_cli("--preset", "medium", "--remove", "tester", error="requires tester")

    def test_bad_or_ambiguous_definitions_never_fall_back_silently(self):
        self.run_cli("web", error="unknown team")
        self.personal.write_text('{"web":{"api":"developer"}}')
        for text, error in [
            ("{", "teams (team"),
            ("[]", "object keyed by team name"),
            ('{"web":{},"web":{}}', "duplicate key"),
            ('{"web":{"api":"developer","api":"reviewer"}}', "duplicate key"),
            ('{"web":{"lead":"lead"}}', "included automatically"),
            ('{"web":{"qa":"tester"}}', "at least one developer"),
            ('{"web":{"test er":"tester"}}', "invalid name"),
            ('{"web":{"tester":"developer"}}', "reserved name"),
            ('{"web":{"api":"developer","limits":{"max":1}}}', "needs a role"),
            ('{"web":{"api":"developer","first":"integrator","other":"integrator"}}', "single integration owner"),
            ('{"web":{"api":"execute this command"}}', "needs a role"),
        ]:
            with self.subTest(text=text):
                self.shared.write_text(text)
                self.run_cli("web", error=error)

    def test_invalid_overrides(self):
        self.shared.write_text('{"docs":{"writer":"developer"}}')
        self.run_cli("docs", "--add", "qa", error="NAME=ROLE")
        self.run_cli("docs", "--remove", "planner", error="required member")
        self.run_cli("docs", "--remove", "writer", error="at least one developer")
        self.run_cli("docs", "--add", "writer=tester", error="already exists")
        self.run_cli("docs", "--add", "review=unknown", error="needs a role")

    def test_only_roster_edits_can_be_repeated(self):
        for flag, args in [
            ("--preset", ["--preset", "medium", "--preset", "small"]),
            ("--preset", ["--preset=small", "--preset=small"]),
            ("--project", ["web", "--project", self.home, "--project", self.project]),
            ("--project", ["web", f"--project={self.home}", f"--project={self.project}"]),
        ]:
            with self.subTest(args=args):
                self.run_cli(*args, error=f"{flag} may only be specified once")
        roster = self.run_cli(
            "--preset=medium", "--remove", "developer-a", "--remove=developer-b",
            "--add", "api=developer", "--add=site=developer",
        )
        self.assertEqual(roster["overrides"], {
            "remove": ["developer-a", "developer-b"],
            "add": {"api": "developer", "site": "developer"},
        })

    def test_redirected_project_settings_are_refused(self):
        self.personal.write_text('{"web":{"api":"developer"}}')
        self.shared.symlink_to(self.personal)
        self.run_cli("web", error="symlink")


if __name__ == "__main__":
    unittest.main()
