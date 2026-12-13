"""Offline checks for the lead's batch reservation calculator."""

import json
from pathlib import Path
import runpy
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/dev-team/scripts/limits.py"
check = runpy.run_path(str(SCRIPT))["check"]
NEW = {"launches": 0, "retries": 0}


def run(state, *flags):
    return subprocess.run([sys.executable, "-B", SCRIPT, *flags],
                          input=state, text=True, capture_output=True, timeout=10)


class LimitTests(unittest.TestCase):
    def test_no_limits_and_zero_limits(self):
        result = check(NEW, launches=20, retries=10)
        self.assertEqual(result["decision"], "allow")
        self.assertEqual(result["remaining"], {})
        self.assertEqual(result["checkpoint"], {"launches": 20, "retries": 10})
        self.assertEqual(check(dict(NEW, max_launches=0), launches=1)["decision"], "pause")
        state = dict(NEW, max_retries=0)
        self.assertEqual(check(state, launches=1)["decision"], "allow")
        self.assertEqual(check(state, launches=1, retries=1)["decision"], "pause")

    def test_reserve_parallel_batch_after_planner_and_resume(self):
        state = dict(NEW, max_launches=3, max_retries=1)
        planner = check(state, launches=1)["checkpoint"]
        denied = check(planner, launches=3)
        self.assertEqual(denied["decision"], "pause")
        self.assertEqual(denied["checkpoint"], planner)
        self.assertEqual(denied["remaining"], {"launches": 2, "retries": 1})
        # After developer approval of a smaller roster, reserve both together.
        batch = check(planner, launches=2)
        self.assertEqual(batch["decision"], "allow")
        self.assertEqual(batch["remaining"]["launches"], 0)
        resumed = json.loads(json.dumps(batch["checkpoint"]))
        self.assertEqual(check(resumed)["decision"], "allow")  # Handoff to existing worker.
        self.assertEqual(check(resumed, launches=1)["decision"], "pause")  # New planner.
        self.assertEqual(state["launches"], 0)  # No implicit mutation of caller state.

    def test_failed_start_and_retry_use_both_allowances(self):
        failed = check(dict(NEW, max_launches=1, max_retries=1), launches=1)["checkpoint"]
        self.assertEqual(check(failed, launches=1, retries=1)["decision"], "pause")
        # The developer approves an increase, preserving prior attempts.
        retry = check(dict(failed, max_launches=3), launches=1, retries=1)
        self.assertEqual(retry["remaining"], {"launches": 1, "retries": 0})
        state = retry["checkpoint"]
        self.assertEqual(check(state, launches=1, retries=1)["decision"], "pause")
        self.assertEqual(check(state, launches=1)["decision"], "allow")  # New review.

    def test_spend_needs_fresh_non_decreasing_evidence(self):
        state = dict(NEW, max_usd="1.00", spent_usd="0.50")
        for evidence in (None, "0.49"):
            result = check(state, launches=1, spent_usd=evidence)
            self.assertEqual(result["decision"], "pause")
            self.assertEqual(result["checkpoint"], state)
            self.assertNotIn("usd", result["remaining"])
        exact = check(state, spent_usd="0.999999999999999999999")
        self.assertEqual(exact["decision"], "allow")
        self.assertEqual(exact["remaining"]["usd"], "0.000000000000000000001")

    def test_threshold_or_overshoot_stops_but_preserves_spend(self):
        for threshold, observed in (("1", "1.00"), ("0", "0"), ("1", "1.25")):
            state = dict(NEW, max_usd=threshold)
            result = check(state, launches=1, spent_usd=observed)
            self.assertEqual(result["decision"], "pause")
            self.assertEqual(result["checkpoint"], dict(state, spent_usd=observed))
            self.assertEqual(result["remaining"]["usd"], "0")
        state = dict(NEW, max_launches=0, max_usd="5")
        denied = check(state, launches=1, spent_usd="0.10")
        self.assertEqual(denied["checkpoint"], dict(state, spent_usd="0.10"))
        self.assertEqual(denied["remaining"], {"launches": 0, "usd": "4.90"})

    def test_invalid_checkpoints_and_attempts(self):
        for state in (None, {}, {"launches": 0}, dict(NEW, retries=1),
                      dict(NEW, max_retries=True), dict(NEW, max_launches=-1),
                      dict(NEW, max_launch=3), dict(NEW, max_usd=1.25),
                      dict(NEW, max_usd="NaN"), dict(NEW, spent_usd="-1")):
            with self.subTest(state=state), self.assertRaises(ValueError):
                check(state)
        for kwargs in ({"launches": -1}, {"retries": 1}, {"spent_usd": "1e3"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                check(NEW, **kwargs)

    def test_cli_rejects_repeated_options(self):
        state = json.dumps(dict(NEW, max_launches=1, max_retries=0, max_usd="2"))
        for flags in (
            ("--launches", "3", "--launches", "1", "--spent-usd=1"),
            ("--launches=0", "--launches=1", "--spent-usd=1"),
            ("--retries", "1", "--retries=0", "--spent-usd=1"),
            ("--spent-usd", "3", "--spent-usd", "1"),
            ("--spent-usd=3", "--spent-usd=1"),
        ):
            with self.subTest(flags=flags):
                result = run(state, *flags)
                self.assertEqual(result.returncode, 2, result)
                self.assertEqual(result.stdout, "")

    def test_cli_exit_status(self):
        state = json.dumps(dict(NEW, max_usd="1.5"))
        allowed = run(state, "--launches", "1", "--spent-usd", "0.2")
        self.assertEqual(allowed.returncode, 0, allowed.stderr)
        saved = json.loads(allowed.stdout)["checkpoint"]
        self.assertEqual(saved["launches"], 1)
        paused = run(json.dumps(saved))
        self.assertEqual(paused.returncode, 1)
        self.assertEqual(json.loads(paused.stdout)["decision"], "pause")
        self.assertEqual(run('{"launches":1,"launches":0,"retries":0}').returncode, 2)
        self.assertEqual(run(state, "--launches", "-1").returncode, 2)


if __name__ == "__main__":
    unittest.main()
