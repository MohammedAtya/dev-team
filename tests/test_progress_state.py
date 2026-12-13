"""Offline tests of the documented progress snapshot and its read-only loader."""

import copy
from decimal import Decimal
import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest


SKILL = Path(__file__).resolve().parents[1] / ".agents/skills/dev-team"
load_snapshot = runpy.run_path(str(SKILL / "scripts/progress_state.py"))["load_snapshot"]
EXAMPLE = (SKILL / "references/progress.md").read_text(encoding="utf-8").split("```json\n")[1].split("```")[0]


class ProgressStateTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.project = Path(work.name) / "project"
        self.project.mkdir()
        self.path = self.project / ".dev-team/progress.json"

    def publish(self, snapshot):
        self.path.parent.mkdir(exist_ok=True)
        draft = self.path.with_suffix(".tmp")
        draft.write_text(json.dumps(snapshot), encoding="utf-8")
        draft.replace(self.path)

    def test_documented_example_validates_without_writing(self):
        self.path.parent.mkdir()
        self.path.write_text(EXAMPLE, encoding="utf-8")
        markdown = self.project / "DEV-TEAM-PLAN.md"
        markdown.write_bytes(b"Approved scope and limits")
        before = {p: p.read_bytes() for p in self.project.rglob("*") if p.is_file()}

        snapshot = load_snapshot(self.project)

        self.assertEqual(snapshot, json.loads(EXAMPLE, parse_float=Decimal))
        self.assertNotIn("updated_at", snapshot["tasks"][2])
        self.assertEqual(before, {p: p.read_bytes() for p in self.project.rglob("*") if p.is_file()})

    def test_empty_snapshot_and_iso_timestamps(self):
        snapshot = dict(version=1, project="Données", next_action="Approve tasks", tasks=[])
        for timestamp in ("2026-12-13T10:15+03:00", "2026-12-13T10:15:04.1Z", "2026-12-13T10:15:04.000002-05:30"):
            with self.subTest(timestamp=timestamp):
                snapshot["updated_at"] = timestamp
                self.publish(snapshot)
                self.assertEqual(load_snapshot(self.project), snapshot)

    def test_missing_snapshot_does_not_create_state(self):
        with self.assertRaisesRegex(ValueError, r"progress.json: no progress snapshot found\. Opt in"):
            load_snapshot(self.project)
        self.assertFalse(self.path.parent.exists())
        self.path.parent.mkdir()
        with self.assertRaisesRegex(ValueError, "no progress snapshot found"):
            load_snapshot(self.project)
        self.assertEqual(list(self.path.parent.iterdir()), [])

    def test_invalid_json_and_duplicate_keys(self):
        self.path.parent.mkdir()
        for raw, message in (
            (b"{", "line 1 column 2"),
            (b"{\xff}", "utf-8"),
            (b'{"version":1,"version":1}', "duplicate JSON key 'version'"),
            (b'{"tasks":[{"id":"core","id":"cli"}]}', "duplicate JSON key 'id'"),
            (b'{"hours":NaN}', "invalid JSON number NaN"),
            (b'{"hours":Infinity}', "invalid JSON number Infinity"),
            (b"[" * 10000, "JSON is nested too deeply"),
        ):
            with self.subTest(message=message):
                self.path.write_bytes(raw)
                with self.assertRaisesRegex(ValueError, message):
                    load_snapshot(self.project)
                self.assertEqual(self.path.read_bytes(), raw)

    def test_invalid_top_level_fields(self):
        self.publish([])
        with self.assertRaisesRegex(ValueError, "expected a JSON object"):
            load_snapshot(self.project)
        for field, value, message in (
            ("version", 2, "supports version 1"),
            ("version", True, "supports version 1"),
            ("version", 1.0, "supports version 1"),
            ("project", " ", "project must be a nonblank string"),
            ("next_action", "Open\x1b[2J", "next_action contains a control character"),
            ("updated_at", "2026-12-13", "updated_at must be an ISO timestamp"),
            ("updated_at", "2026-12-13T10:15:00", "updated_at must be an ISO timestamp"),
            ("updated_at", "2026-02-29T10:15:00Z", "updated_at must be an ISO timestamp"),
            ("updated_at", "2026-12-13T10:15:00+01:60", "updated_at must be an ISO timestamp"),
            ("tasks", {}, "tasks must be an array"),
            ("tasks", [None], r"tasks\[0\] must be an object"),
        ):
            with self.subTest(field=field, value=value):
                self.publish({**json.loads(EXAMPLE), field: value})
                with self.assertRaisesRegex(ValueError, message):
                    load_snapshot(self.project)

    def test_invalid_task_fields(self):
        for field, value, message in (
            ("id", 3, "id must be a nonblank string"),
            ("owner", "", "owner must be a nonblank string"),
            ("title", "test\ud800", "title contains a control character, surrogate or line separator"),
            ("title", "line\u2028break", "title contains a control character, surrogate or line separator"),
            ("status", "paused", "status must be one of"),
            ("depends_on", "core", "depends_on must be an array"),
            ("depends_on", [False], r"depends_on\[0\] must be a nonblank string"),
            ("blocker", " ", "blocker must be a nonblank string"),
            ("next_action", "line\nbreak", "next_action contains a control character"),
            ("next_action", "line\u2029break", "next_action contains a control character, surrogate or line separator"),
            ("updated_at", "2026-12-13T10:15:00", "updated_at must be an ISO timestamp"),
            ("remaining_hours", -0.2, "remaining_hours must be a finite nonnegative number"),
            ("remaining_hours", "3", "remaining_hours must be a finite nonnegative number"),
            ("remaining_hours", True, "remaining_hours must be a finite nonnegative number"),
        ):
            with self.subTest(field=field, value=value):
                snapshot = json.loads(EXAMPLE)
                snapshot["tasks"][1][field] = value
                self.publish(snapshot)
                with self.assertRaisesRegex(ValueError, message):
                    load_snapshot(self.project)

    def test_remaining_hours_preserves_decimal_precision(self):
        self.path.parent.mkdir()
        estimate = "0.123456789012345678901"
        for raw, expected in (
            (estimate, Decimal(estimate)),
            ("1e-10", Decimal("1e-10")),
            ("1e-324", Decimal("1e-324")),
            ("9e308", Decimal("9e308")),
            ("-0e-400", Decimal(0)),
            (str(10**50), 10**50),
        ):
            with self.subTest(raw=raw):
                self.path.write_text(EXAMPLE.replace('"remaining_hours": 1.5', f'"remaining_hours": {raw}'), encoding="utf-8")
                hours = load_snapshot(self.project)["tasks"][1]["remaining_hours"]
                self.assertIs(type(hours), type(expected))
                self.assertEqual(str(hours), str(expected))

    def test_invalid_remaining_hours_cannot_round_to_zero_or_expand_unbounded(self):
        self.path.parent.mkdir()
        for raw, message in (
            ("-1e-400", "remaining_hours must be a finite nonnegative number"),
            ("1e-400", "remaining_hours must use at most 324 decimal places"),
            ("1e999", "smaller than 1e309"),
            ("1e999999999999999999999999999999", "a JSON number has an unsupported exponent"),
        ):
            with self.subTest(raw=raw):
                self.path.write_text(EXAMPLE.replace('"remaining_hours": 1.5', f'"remaining_hours": {raw}'), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, message):
                    load_snapshot(self.project)

    def test_completion_evidence_and_blockers_match_status(self):
        example = json.loads(EXAMPLE)
        for index, field, message in (
            (0, "evidence", "evidence is required when status is done"),
            (1, "blocker", "blocker is required when status is blocked"),
        ):
            with self.subTest(field=field):
                snapshot = copy.deepcopy(example)
                del snapshot["tasks"][index][field]
                self.publish(snapshot)
                with self.assertRaisesRegex(ValueError, message):
                    load_snapshot(self.project)

        for field, value, message in (
            ("evidence", " ", "evidence must be a nonblank string"),
            ("blocker", "stale blocker", "blocker is only allowed when status is blocked"),
            ("remaining_hours", 0, "remaining_hours is only allowed on unfinished tasks"),
        ):
            with self.subTest(field=field):
                snapshot = copy.deepcopy(example)
                snapshot["tasks"][0][field] = value
                self.publish(snapshot)
                with self.assertRaisesRegex(ValueError, message):
                    load_snapshot(self.project)

    def test_duplicate_unknown_and_cyclic_task_references(self):
        for index, field, value, message in (
            (1, "id", "core", "duplicates task ID 'core'"),
            (0, "depends_on", ["unknown"], "task 'core' depends on unknown task ID 'unknown'"),
            (0, "depends_on", ["core"], "cyclic task dependencies: 'core' -> 'core'"),
            (0, "depends_on", ["handoff"], "cyclic task dependencies"),
        ):
            with self.subTest(index=index, value=value):
                snapshot = json.loads(EXAMPLE)
                snapshot["tasks"][index][field] = value
                self.publish(snapshot)
                with self.assertRaisesRegex(ValueError, message):
                    load_snapshot(self.project)

    def test_pause_and_resume_use_latest_checkpoint(self):
        snapshot = json.loads(EXAMPLE)
        snapshot["next_action"] = "Pause at the launch limit until the developer approves another attempt."
        self.publish(snapshot)
        markdown = self.project / "DEV-TEAM-PLAN.md"
        checkpoint = b'{"launches": 4, "max_launches": 4, "retries": 0}\n'
        markdown.write_bytes(checkpoint)

        resumed = load_snapshot(self.project)
        self.assertIn("launch limit", resumed["next_action"])
        self.assertEqual(resumed["tasks"][1]["blocker"], "The approved encoding fixture is unavailable.")
        self.assertEqual(resumed["tasks"][2]["status"], "pending")

        task = resumed["tasks"][1]
        task.update(status="in_progress", updated_at="2026-12-13T11:00:00+00:00", remaining_hours=0)
        del task["blocker"]
        resumed.update(updated_at=task["updated_at"], next_action="Run saved CLI checks.")
        self.publish(resumed)
        self.assertEqual(load_snapshot(self.project), resumed)

        task.update(status="done", evidence="Saved CLI checks passed after fixture reconciliation.")
        del task["remaining_hours"]
        del task["next_action"]
        resumed.update(updated_at="2026-12-13T11:05:00Z", next_action="Verify the integrated changes.")
        self.publish(resumed)
        self.assertEqual(load_snapshot(self.project), resumed)
        self.assertEqual(markdown.read_bytes(), checkpoint)

    def test_snapshot_and_state_directory_symlinks_are_refused(self):
        outside = self.project.parent / "outside"
        outside.mkdir()
        (outside / "progress.json").write_text(EXAMPLE, encoding="utf-8")
        self.path.parent.mkdir()
        try:
            self.path.symlink_to(outside / "progress.json")
        except (NotImplementedError, OSError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        with self.assertRaisesRegex(ValueError, r"progress.json uses a symlink"):
            load_snapshot(self.project)
        (outside / "progress.json").unlink()
        with self.assertRaisesRegex(ValueError, r"progress.json uses a symlink"):
            load_snapshot(self.project)
        self.path.unlink()
        self.path.parent.rmdir()
        self.path.parent.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, r"\.dev-team uses a symlink"):
            load_snapshot(self.project)

    def test_irregular_snapshot_path_is_refused(self):
        self.path.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "progress.json must be a regular file"):
            load_snapshot(self.project)
        if hasattr(os, "mkfifo"):
            self.path.rmdir()
            os.mkfifo(self.path)
            with self.assertRaisesRegex(ValueError, "progress.json must be a regular file"):
                load_snapshot(self.project)


if __name__ == "__main__":
    unittest.main()
