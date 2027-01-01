"""Exercise the installed-facing handoff contract without Git or GitHub."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/dev-team/scripts/github_handoff.py"
SHA = "a" * 40
OTHER_SHA = "b" * 40
PULL = "https://github.com/team/project/pull/7"
TARGET = {
    "repo": "Team/Project", "account": "Dev", "issue": "Team/Project#4",
    "head": "feature/Docs", "base": "main", "commit": SHA,
}
IDENTITY = {
    "account": "dev", "repo": "team/project", "local_head": "feature/Docs", "local_commit": SHA,
    "issue": {"number": 4, "url": "https://github.com/Team/Project/issues/4", "state": "OPEN"},
}
PR = {
    "url": PULL, "head_repo": "TEAM/PROJECT", "head": "feature/Docs", "base": "main",
    "commit": SHA, "state": "OPEN", "draft": True, "issue": IDENTITY["issue"]["url"],
}


def prepare_request():
    return deepcopy({
        "version": 1, "target": TARGET, "private_content": False,
        "history": {"state": "none", "pr": None},
        "approval": {"scope": TARGET.copy(), "push": False, "create": False, "private_content": False},
        "observed": {
            **IDENTITY,
            "remote": {"head": "feature/Docs", "base": "main", "head_commit": SHA, "base_exists": True},
            "existing": {"complete": True, "all_states": False, "pulls": []},
            "push_target": {"repo": "team/project", "account": "dev"},
        },
    })


def resume_request():
    return deepcopy({
        "version": 1, "target": TARGET, "pr": PULL,
        "observed": {**IDENTITY, "pr": PR, "checks": None, "reviews": None},
    })


def review(state, sha=SHA, reviewer=101, second=1):
    return {"reviewer": reviewer, "state": state, "commit": sha, "submitted_at": f"2027-01-01T12:00:{second:02d}Z"}


class HandoffTests(unittest.TestCase):
    def run_helper(self, command, request, *, invalid=False):
        raw = request if isinstance(request, bytes) else json.dumps(request).encode()
        result = subprocess.run([sys.executable, "-E", SCRIPT, command], input=raw, capture_output=True, timeout=10)
        if invalid:
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse(result.stdout)
            self.assertNotIn(b"RAW_PRIVATE_TEXT", result.stderr)
            return None
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(b"RAW_PRIVATE_TEXT", result.stdout + result.stderr)
        return json.loads(result.stdout)

    def prepare(self, request, decision, reason):
        result = self.run_helper("prepare", request)
        self.assertEqual((result["decision"], result["reason"]), (decision, reason))
        return result

    def test_push_and_create_require_separate_approval(self):
        request = prepare_request()
        request["observed"]["remote"]["head_commit"] = "missing"
        request["approval"]["create"] = True
        self.prepare(request, "blocked", "push_authorization_required")
        request["approval"].update(push=True, create=False)
        self.prepare(request, "push", "verified_and_authorized")
        request["observed"]["remote"]["head_commit"] = SHA
        self.prepare(request, "blocked", "create_authorization_required")
        request["approval"]["create"] = True
        self.prepare(request, "create", "verified_and_authorized")
        request["approval"] = None
        self.prepare(request, "blocked", "create_authorization_required")

    def test_push_destination_is_verified_only_when_needed(self):
        request = prepare_request()
        request["approval"].update(push=True, create=True)
        request["observed"]["remote"]["head_commit"] = "missing"
        for destination in ({"account": "other", "repo": "team/project"},
                            {"account": "dev", "repo": "team/other"}):
            with self.subTest(destination=destination):
                request["observed"]["push_target"] = destination
                self.prepare(request, "blocked", "push_target_mismatch")
        request["observed"]["push_target"] = None
        self.prepare(request, "unavailable", "push_target_unavailable")
        request["observed"]["remote"]["head_commit"] = SHA
        self.prepare(request, "create", "verified_and_authorized")

    def test_private_content_requires_explicit_scope_for_each_possible_write(self):
        request = prepare_request()
        request["approval"].update(push=True, create=True)
        request["private_content"] = True
        for remote, action in (("missing", "push"), (SHA, "create")):
            with self.subTest(action=action):
                request["observed"]["remote"]["head_commit"] = remote
                request["approval"]["private_content"] = False
                self.prepare(request, "blocked", "private_content_authorization_required")
                request["approval"]["private_content"] = True
                self.prepare(request, action, "verified_and_authorized")
        request["observed"]["issue"]["body"] = "RAW_PRIVATE_TEXT"
        self.prepare(request, "create", "verified_and_authorized")

    def test_stale_scope_or_mismatched_observations_block_writes(self):
        cases = (
            ("approval", "scope", {**TARGET, "commit": OTHER_SHA}, "authorization_scope_mismatch"),
            ("approval", "scope", {**TARGET, "issue": "Team/Project#5"}, "authorization_scope_mismatch"),
            ("approval", "scope", {**TARGET, "account": "other"}, "authorization_scope_mismatch"),
            ("observed", "account", "other", "account_mismatch"),
            ("observed", "repo", "another/project", "repository_mismatch"),
            ("observed", "local_head", "feature/docs", "checkout_branch_mismatch"),
            ("observed", "local_commit", OTHER_SHA, "checkout_commit_mismatch"),
            ("observed", "issue", {"number": 4, "url": "https://github.com/team/project/issues/5"},
             "issue_verification_failed"),
        )
        for group, field, value, reason in cases:
            with self.subTest(reason=reason):
                request = prepare_request()
                request["approval"].update(push=True, create=True)
                request[group][field] = value
                self.prepare(request, "blocked", reason)
        for field, value, reason in (("base", "next", "remote_refs_mismatch"),
                                     ("head", "feature/docs", "remote_refs_mismatch"),
                                     ("base_exists", False, "remote_base_missing"),
                                     ("head_commit", OTHER_SHA, "remote_head_commit_mismatch")):
            with self.subTest(field=field):
                request = prepare_request()
                request["approval"].update(push=True, create=True)
                request["observed"]["remote"][field] = value
                self.prepare(request, "blocked", reason)

    def test_lookup_reuses_only_a_single_verified_matching_draft(self):
        request = prepare_request()
        request["approval"] = None
        lookup = request["observed"]["existing"]
        lookup["pulls"] = [PR]
        self.assertEqual(self.prepare(request, "reuse", "matching_draft")["pr"], PULL)
        for link in (None, "https://github.com/team/project/issues/5"):
            lookup["pulls"] = [{**PR, "issue": link}]
            self.prepare(request, "blocked", "pull_request_issue_mismatch")
        variants = ({"base": "other"}, {"head": "feature/Other"}, {"commit": OTHER_SHA},
                    {"head_repo": None}, {"head_repo": "fork/project"},
                    {"state": "CLOSED"}, {"draft": False})
        for variant in variants:
            with self.subTest(variant=variant):
                lookup["pulls"] = [{**PR, **variant}]
                self.prepare(request, "blocked", "pull_request_conflict")
        lookup["pulls"] = [PR, {**PR, "url": PULL[:-1] + "8"}]
        self.prepare(request, "blocked", "pull_request_conflict")
        lookup.update(pulls=[PR], complete=False)
        self.prepare(request, "unavailable", "pull_request_lookup_incomplete")
        request["observed"]["existing"] = None
        self.prepare(request, "unavailable", "pull_request_lookup_incomplete")

    def test_ambiguous_create_requires_fresh_lookup_and_checks_reported_url(self):
        request = prepare_request()
        request["approval"]["create"] = True
        request["history"]["state"] = "lookup_required"
        self.prepare(request, "requery", "creation_needs_fresh_lookup")
        request["history"]["state"] = "failed_rechecked"
        self.prepare(request, "requery", "creation_needs_all_states_lookup")
        lookup = request["observed"]["existing"]
        lookup["all_states"] = True
        self.prepare(request, "create", "verified_and_authorized")
        request["observed"]["remote"]["head_commit"] = "missing"
        self.prepare(request, "blocked", "attempted_draft_head_missing")
        request["observed"]["remote"]["head_commit"] = SHA
        lookup["pulls"] = [{**PR, "state": "MERGED"}]
        self.prepare(request, "blocked", "pull_request_conflict")
        lookup["pulls"] = [PR]
        self.prepare(request, "reuse", "matching_draft")
        request["history"].update(state="created_rechecked", pr=PULL[:-1] + "8")
        self.prepare(request, "blocked", "pull_request_conflict")
        lookup["pulls"] = []
        self.prepare(request, "blocked", "reported_draft_missing")
        request["history"]["pr"] = PULL
        lookup["pulls"] = [PR]
        self.prepare(request, "reuse", "matching_draft")

    def test_malformed_evidence_is_rejected_without_echoing_input(self):
        for group, field, value in (("approval", "create", "true"), ("approval", "push", 1),
                                    ("approval", "private_content", "RAW_PRIVATE_TEXT"),
                                    ("history", "state", {"attempted": True}),
                                    ("history", "state", "created_rechecked"),
                                    ("history", "pr", PULL),
                                    ("observed", "remote", {"head": "feature/Docs", "base": "main",
                                                             "head_commit": SHA, "base_exists": "false"}),
                                    ("observed", "existing", {"complete": True, "all_states": False,
                                                              "pulls": [{**PR, "draft": 1}]})):
            with self.subTest(field=field):
                request = prepare_request()
                request[group][field] = value
                self.run_helper("prepare", request, invalid=True)
        for bad in (b'{"version":1,"version":2}', b'{"version":NaN}', b' ' * (1024 * 1024 + 1)):
            self.run_helper("prepare", bad, invalid=True)
        for bad in ("main", "refs//feature", "-option", "refs/pull/1\nother", "feature/branch.lock"):
            request = prepare_request()
            request["target"]["head"] = bad
            self.run_helper("prepare", request, invalid=True)

    def test_malformed_arguments_are_redacted(self):
        for args in (("RAW_PRIVATE_TEXT",), ("prepare", "RAW_PRIVATE_TEXT"), ("--hel",)):
            with self.subTest(args=args):
                result = subprocess.run([sys.executable, "-E", SCRIPT, *args], capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertNotIn(b"RAW_PRIVATE_TEXT", result.stdout + result.stderr)

    def test_resume_reports_missing_identity_and_wrong_pr_target(self):
        request = resume_request()
        request["observed"]["account"] = None
        self.assertEqual(self.run_helper("resume", request)["decision"], "unavailable")
        request["observed"]["account"] = "dev"
        for field, value in (("url", PULL[:-1] + "8"), ("head_repo", "fork/project"), ("base", "develop")):
            with self.subTest(field=field):
                request["observed"]["pr"] = {**PR, field: value}
                self.assertEqual(self.run_helper("resume", request)["reason"], "pull_request_target_mismatch")
        request["observed"]["pr"] = {**PR, "issue": None}
        self.assertEqual(self.run_helper("resume", request)["reason"], "pull_request_issue_mismatch")
        for url in ("https://github.com/another/project/pull/7", "https://gıthub.com/team/project/pull/7"):
            request["pr"] = url
            self.run_helper("resume", request, invalid=True)

    def test_resume_distinguishes_current_check_states(self):
        status = lambda state: {"kind": "status_context", "state": state}
        run = lambda status, conclusion: {"kind": "check_run", "status": status, "conclusion": conclusion}
        variants = (
            (None, "unavailable"),
            ({"complete": True, "commit": SHA, "entries": []}, "absent"),
            ({"complete": False, "commit": SHA, "entries": [status("SUCCESS")]}, "unknown"),
            ({"complete": True, "commit": None, "entries": [status("SUCCESS")]}, "unknown"),
            ({"complete": True, "commit": OTHER_SHA, "entries": [status("SUCCESS")]}, "stale"),
            ({"complete": True, "commit": SHA, "entries": [run("IN_PROGRESS", None)]}, "pending"),
            ({"complete": True, "commit": SHA, "entries": [run("COMPLETED", "CANCELLED")]}, "failed"),
            ({"complete": True, "commit": SHA, "entries": [status("ERROR")]}, "failed"),
            ({"complete": True, "commit": SHA, "entries": [run("COMPLETED", "SKIPPED")]}, "unknown"),
            ({"complete": True, "commit": SHA, "entries": [run("COMPLETED", "NEUTRAL")]}, "unknown"),
            ({"complete": True, "commit": SHA, "entries": [run("COMPLETED", "SUCCESS"), status("SUCCESS")]},
             "passed"),
        )
        for evidence, expected in variants:
            with self.subTest(evidence=evidence):
                request = resume_request()
                request["observed"]["checks"] = evidence
                result = self.run_helper("resume", request)
                self.assertEqual(result["checks"], expected)
                self.assertEqual(result["reviews"], "unavailable")

    def test_resume_uses_current_latest_reviews_and_aggregate_with_commit_evidence(self):
        cases = (
            ([], None, True, "absent"),
            ([], "", True, "absent"),  # gh reports a missing decision as an empty string.
            ([review("COMMENTED")], "", True, "absent"),
            ([review("APPROVED")], "", True, "unknown"),
            ([], "REVIEW_REQUIRED", True, "pending"),
            ([], "APPROVED", True, "unknown"),
            ([review("APPROVED")], None, True, "unknown"),
            ([review("APPROVED")], "APPROVED", False, "unknown"),
            ([review("APPROVED", None)], "APPROVED", True, "unknown"),
            ([review("APPROVED", OTHER_SHA)], "APPROVED", True, "stale"),
            ([review("APPROVED"), review("APPROVED", OTHER_SHA, reviewer=102)], "APPROVED", True, "stale"),
            ([review("APPROVED"), review("CHANGES_REQUESTED")], "APPROVED", True, "unknown"),
            ([review("CHANGES_REQUESTED")], "CHANGES_REQUESTED", True, "failed"),
            ([review("APPROVED"), review("DISMISSED", second=2)], "APPROVED", True, "unknown"),
            ([review("DISMISSED", second=2), review("APPROVED")], None, True, "absent"),
            ([review("PENDING", None)], None, True, "pending"),
            ([review("APPROVED", second=2), review("CHANGES_REQUESTED", OTHER_SHA)], "APPROVED", True, "approved"),
            ([review("APPROVED"), review("COMMENTED", OTHER_SHA, second=2)], "APPROVED", True, "approved"),
        )
        for entries, decision, complete, expected in cases:
            with self.subTest(entries=entries, decision=decision, complete=complete):
                request = resume_request()
                request["observed"]["reviews"] = {"decision": decision, "complete": complete, "entries": entries}
                self.assertEqual(self.run_helper("resume", request)["reviews"], expected)

    def test_resume_attributes_pass_to_observed_head_when_checkout_is_behind(self):
        request = resume_request()
        request["observed"]["pr"].update(commit=OTHER_SHA, draft=False)
        request["observed"]["checks"] = {"complete": True, "commit": OTHER_SHA,
                                         "entries": [{"kind": "status_context", "state": "SUCCESS"}]}
        request["observed"]["reviews"] = {"decision": "APPROVED", "complete": True,
                                          "entries": [review("APPROVED", OTHER_SHA)]}
        result = self.run_helper("resume", request)
        self.assertEqual((result["decision"], result["checks"], result["reviews"]), ("stale", "passed", "approved"))
        self.assertEqual((result["local_commit"], result["head"], result["approved_commit"]), (SHA, OTHER_SHA, SHA))
        self.assertIs(result["draft"], False)


if __name__ == "__main__":
    unittest.main()
