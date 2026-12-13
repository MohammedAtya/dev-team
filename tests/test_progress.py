"""Exercise the offline progress command and its generated dashboard."""

from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


CLI = Path(__file__).resolve().parents[1] / ".agents/skills/dev-team/scripts/progress.py"
TIMESTAMP = "2026-12-13T10:15:00+03:00"


class Markup(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.tags = []
        self.feed(content)

    def handle_starttag(self, tag, attributes):
        self.tags.append((tag, dict(attributes)))


class ProgressTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.project = self.root / "project with spaces"
        self.state = self.project / ".dev-team/progress.json"
        self.state.parent.mkdir(parents=True)
        self.output = self.root / "dashboard.html"
        self.snapshot = {
            "version": 1,
            "project": "Guide and notes",
            "updated_at": TIMESTAMP,
            "next_action": "Wait for the approved fixture.",
            "tasks": [],
        }

    def run_cli(self, *args, cwd=None, success=True):
        result = subprocess.run(
            [sys.executable, "-B", CLI, *args], text=True, capture_output=True,
            cwd=cwd or self.project, timeout=10, encoding="utf-8",
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    def save(self, tasks):
        self.snapshot["tasks"] = tasks
        self.state.write_text(json.dumps(self.snapshot, ensure_ascii=False), encoding="utf-8")

    def render(self):
        text = self.run_cli().stdout
        self.run_cli("--project", self.project, "--html", self.output.name, cwd=self.root)
        return text, self.output.read_text(encoding="utf-8")

    def test_mixed_tasks_and_pause_then_resume(self):
        core = {
            "id": "guide", "title": "Write <guide>", "owner": "developer", "status": "done",
            "depends_on": [], "evidence": "Guide test passed 3 checks.", "updated_at": TIMESTAMP,
        }
        draft = {
            "id": "draft", "title": "Draft release notes", "owner": "writer",
            "status": "in_progress", "depends_on": ["guide"], "remaining_hours": 0.1,
        }
        tests = {
            "id": "tests", "title": "Run fixture tests", "owner": "tester", "status": "blocked",
            "depends_on": ["guide"], "blocker": "The fixture is unavailable.",
            "remaining_hours": 0.2, "next_action": "Run the saved checks when the fixture arrives.",
        }
        archive = {
            "id": "archive", "title": "Archive sample output", "owner": "developer",
            "status": "blocked", "depends_on": [], "blocker": "Review needed.",
        }
        handoff = {
            "id": "handoff", "title": "Verify integration", "owner": "lead",
            "status": "pending", "depends_on": ["draft", "tests"],
        }
        tasks = [core, draft, tests, archive, handoff]
        self.save(tasks)
        source = self.state.read_bytes()
        plan = self.project / "DEV-TEAM-PLAN.md"
        plan.write_bytes(b"# Approved plan\n\nTwo worker launches used. No retries.\n")
        unrelated = self.root / "manual.html"
        unrelated.write_bytes(b"<html>Manual notes</html>")
        original = {path: path.read_bytes() for path in (plan, unrelated)}

        text, html = self.render()
        self.assertIn("1 of 5 tasks complete", text)
        self.assertIn("Pending: 1 | In progress: 1 | Blocked: 2 | Done: 1", text)
        self.assertIn("Depends on: draft, tests", text)
        self.assertIn(TIMESTAMP, text)
        for output in (text, html):
            for value in (
                "Wait for the approved fixture.", "Guide test passed 3 checks.", "tester",
                "The fixture is unavailable.", "Run the saved checks when the fixture arrives.",
                "Partial subtotal", "0.3 h across 2 of 4 unfinished tasks",
                "Unfinished tasks without estimates", "0.2 h across 1 of 2 blocked tasks, 1 without estimates",
            ):
                self.assertIn(value, output)
        markup = Markup(html)
        self.assertIn(("progress", {"aria-label": "Tasks complete", "value": "1", "max": "5"}), markup.tags)
        self.assertIn(("time", {"datetime": TIMESTAMP}), markup.tags)
        self.assertEqual(self.state.read_bytes(), source)

        self.snapshot["next_action"] = "Review draft notes."
        self.snapshot["updated_at"] = "2026-12-13T11:45:00Z"
        tests.update(status="done", evidence="Saved CLI fixture passed 8 checks.")
        for field in ("blocker", "remaining_hours", "next_action"):
            del tests[field]
        self.save(tasks)
        resumed = self.state.read_bytes()
        text, html = self.render()
        self.assertIn("2 of 5 tasks complete", text)
        for output in (text, html):
            self.assertIn("Saved CLI fixture passed 8 checks.", output)
            self.assertIn("Review draft notes.", output)
            self.assertIn("Review needed.", output)
            self.assertNotIn("The fixture is unavailable.", output)
        self.assertEqual(self.state.read_bytes(), resumed)
        for path, data in original.items():
            self.assertEqual(path.read_bytes(), data)
        self.assertEqual(set(self.root.iterdir()), {self.project, self.output, unrelated})

    def test_empty_done_missing_and_zero_estimates(self):
        pending = {"id": "one", "title": "One", "owner": "planner", "status": "pending", "depends_on": []}
        blocked = {**pending, "id": "two", "status": "blocked", "blocker": "Wait for input."}
        for tasks, present, absent in (
            ([], ("No tasks recorded.", "No unfinished tasks."), ("<progress", "Estimated total")),
            ([{**pending, "status": "done", "evidence": "Done."}], ("No unfinished tasks.",), ("Estimated total",)),
            ([pending, blocked], ("No estimates recorded.", "1 blocked task, 1 without estimates"),
             ("Partial subtotal", "Estimated total")),
            ([{**blocked, "remaining_hours": 0}], ("Estimated total", "0 h across 1 of 1 unfinished task",
                                                  "0 h across 1 of 1 blocked task, 0 without estimates"),
             ("Partial subtotal", "No estimates recorded.")),
            ([{**pending, "remaining_hours": 0}, blocked], ("Partial subtotal", "0 h across 1 of 2 unfinished tasks"),
             ("Estimated total",)),
        ):
            with self.subTest(tasks=tasks):
                self.save(tasks)
                for output in self.render():
                    for phrase in present:
                        self.assertIn(phrase, output)
                    for phrase in absent:
                        self.assertNotIn(phrase, output)

    def test_subtotal_preserves_decimal_places_and_large_values(self):
        task = {"title": "Estimate", "owner": "planner", "status": "pending", "depends_on": []}
        self.save([
            {**task, "id": "large", "remaining_hours": 10 ** 50},
            {**task, "id": "precise", "remaining_hours": "PRECISE_ESTIMATE"},
            {**task, "id": "tiny", "remaining_hours": "TINY_ESTIMATE"},
        ])
        # Write exact JSON numbers without first rounding them through a Python float.
        digits = "123456789012345678901"
        snapshot = self.state.read_text(encoding="utf-8").replace('"PRECISE_ESTIMATE"', f"0.{digits}")
        self.state.write_text(snapshot.replace('"TINY_ESTIMATE"', "1e-324"), encoding="utf-8")
        subtotal_digits = digits.ljust(323, "0") + "1"
        for output in self.render():
            self.assertIn(f"{10 ** 50}.{subtotal_digits} h across 3 of 3 unfinished tasks", output)
            self.assertIn(f"0.{digits} h", output)
            self.assertIn(f"0.{'0' * 323}1 h", output)

    def test_invalid_decimal_estimates_preserve_prior_dashboard(self):
        self.save([])
        self.render()
        prior = self.output.read_bytes()
        self.save([{
            "id": "check", "title": "Verify", "owner": "tester", "status": "pending",
            "depends_on": [], "remaining_hours": "ESTIMATE",
        }])
        template = self.state.read_text(encoding="utf-8")
        for value in ("-1e-400", "1e1000000", "1e-1000000"):
            with self.subTest(value=value):
                self.state.write_text(template.replace('"ESTIMATE"', value), encoding="utf-8")
                error = self.run_cli("--html", self.output, success=False)
                self.assertIn("remaining_hours", error.stderr)
                self.assertEqual(error.stdout, "")
                self.assertEqual(self.output.read_bytes(), prior)

    def test_snapshot_text_stays_data_in_html(self):
        hostile = 'Ink & paper <img src="https://example.test/remote" onerror="alert(1)">'
        self.snapshot.update(project=hostile, next_action='Check </p><script>alert(1)</script>')
        self.save([{
            "id": hostile, "title": "Print İpek’s notes", "owner": hostile,
            "status": "blocked", "depends_on": [], "blocker": hostile,
            "evidence": hostile, "next_action": hostile, "remote": "https://example.test/secret",
        }])

        text, html = self.render()
        self.assertIn(hostile, text)
        self.assertIn(escape(hostile), html)
        self.assertIn(escape(self.snapshot["next_action"]), html)
        self.assertIn("İpek’s notes", html)
        self.assertNotIn("https://example.test/secret", html)
        for tag, attributes in Markup(html).tags:
            self.assertNotIn(tag, ("script", "link", "iframe", "img", "object"))
            self.assertTrue({"src", "href", "onerror"}.isdisjoint(attributes))

    def test_invalid_or_missing_state_leaves_output_intact(self):
        missing = self.run_cli("--html", self.output, success=False)
        self.assertIn("no progress snapshot", missing.stderr)
        self.assertIn("progress.json", missing.stderr)
        self.assertFalse(self.output.exists())

        self.save([])
        self.render()
        prior = self.output.read_bytes()
        for data, explanation in (("{", "line 1"), ('{"version":2}', "version 1"), (None, "snapshot")):
            with self.subTest(data=data):
                if data is None:
                    self.state.unlink()
                else:
                    self.state.write_text(data, encoding="utf-8")
                error = self.run_cli("--html", self.output, success=False)
                self.assertIn(explanation, error.stderr)
                self.assertEqual(error.stdout, "")
                self.assertEqual(self.output.read_bytes(), prior)

    def test_refuse_unrelated_files_and_leave_project_records_intact(self):
        self.save([])
        self.render()
        dashboard = self.output.read_bytes()
        notes = self.root / "notes.html"
        notes.write_bytes(b"<html>Personal notes</html>")
        record = self.project / "DEV-TEAM-PLAN.md"
        record.write_bytes(dashboard)
        symlink = self.root / "alias.html"
        symlink.symlink_to(self.output)
        records = (notes, symlink, record, self.state)
        before = {path: path.read_bytes() for path in records}
        for path in records:
            with self.subTest(path=path):
                self.run_cli("--html", path, success=False)
                self.assertEqual(path.read_bytes(), before[path])
        self.assertTrue(symlink.is_symlink())
        self.assertEqual(self.output.read_bytes(), dashboard)

    def test_failed_replace_cleans_temporary_file_and_preserves_previous_output(self):
        self.save([])
        self.render()
        before = {path: path.read_bytes() for path in self.root.iterdir() if path.is_file()}
        write_html = runpy.run_path(str(CLI))["write_html"]
        with patch.object(Path, "replace", side_effect=OSError("injected failed replace")):
            with self.assertRaisesRegex(OSError, "injected"):
                write_html(self.output, self.project, "New content")
        after = {path: path.read_bytes() for path in self.root.iterdir() if path.is_file()}
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
