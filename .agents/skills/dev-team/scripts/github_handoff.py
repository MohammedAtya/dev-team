"""Decide a GitHub draft PR handoff or reconcile it using offline evidence."""

import argparse
from datetime import datetime
import json
import re
import sys

# Importing a bundled helper must leave a managed installation untouched.
previous_bytecode_setting = sys.dont_write_bytecode
sys.dont_write_bytecode = True
from github_intake import parse_reference, read_json, validate_account, validate_repo, verify_issue
sys.dont_write_bytecode = previous_bytecode_setting


BRANCH = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_./-]{0,254}")
COMMIT = re.compile(r"[0-9a-fA-F]{40}")
PULL_URL = re.compile(r"(?ai:https://github\.com)/([^/]+/[^/]+)/pull/([1-9][0-9]{0,9})")
UTC_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
TARGET_FIELDS = "account repo issue head base commit"
IDENTITY_FIELDS = "account repo issue local_head local_commit"
PULL_FIELDS = "url head_repo head base commit state draft issue"
HISTORY = ("none", "lookup_required", "failed_rechecked", "created_rechecked")


def fields(value, names, label):
    if not isinstance(value, dict) or value.keys() != set(names.split()):
        raise ValueError(f"invalid {label} fields")
    return value


def boolean(value):
    if type(value) is not bool:
        raise ValueError("expected a JSON boolean")
    return value


def choice(value, allowed, label):
    if value not in allowed:
        raise ValueError(f"invalid {label}")
    return value


def optional(validate, value):
    return None if value is None else validate(value)


def branch(value):
    if (not isinstance(value, str) or not BRANCH.fullmatch(value) or ".." in value
            or value == "HEAD" or value.endswith(".")
            or any(not part or part.startswith(".") or part.endswith(".lock")
                   for part in value.split("/"))):
        raise ValueError("invalid branch name")
    return value


def commit(value):
    if not isinstance(value, str) or not COMMIT.fullmatch(value) or value == "0" * 40:
        raise ValueError("expected a full GitHub commit ID")
    return value.lower()


def pull_url(value, repo):
    match = PULL_URL.fullmatch(value) if isinstance(value, str) else None
    if not match or validate_repo(match[1]) != repo or int(match[2]) > 2147483647:
        raise ValueError("invalid pull request URL for the verified repository")
    return f"https://github.com/{repo}/pull/{match[2]}"


def target(value):
    value = fields(value, TARGET_FIELDS, "target")
    repo = validate_repo(value["repo"])
    head, base = branch(value["head"]), branch(value["base"])
    if head == base:
        raise ValueError("head and base must be different branches")
    return {
        "account": validate_account(value["account"]), "repo": repo,
        "issue": parse_reference(value["issue"], repo)["url"],
        "head": head, "base": base, "commit": commit(value["commit"]),
    }


def pull(value, repo):
    value = fields(value, PULL_FIELDS, "pull request")
    issue = value["issue"]
    if issue is not None:
        if not isinstance(issue, str) or not issue.startswith("https://"):
            raise ValueError("expected a neutral GitHub.com issue URL from the pull request")
        issue = parse_reference(issue)["url"]
    return {
        "url": pull_url(value["url"], repo),
        "head_repo": optional(validate_repo, value["head_repo"]),
        "head": branch(value["head"]), "base": branch(value["base"]),
        "commit": commit(value["commit"]), "draft": boolean(value["draft"]), "issue": issue,
        "state": choice(value["state"], ("OPEN", "CLOSED", "MERGED"), "pull request state"),
    }


def lookup(value, repo):
    if value is None:
        return None
    value = fields(value, "complete all_states pulls", "pull request lookup")
    complete = boolean(value["complete"])
    all_states = boolean(value["all_states"])
    if not isinstance(value["pulls"], list):
        raise ValueError("expected a list of pull requests")
    return complete, all_states, [pull(row, repo) for row in value["pulls"]]


def push_target(value):
    value = fields(value, "repo account", "push target")
    return {"repo": validate_repo(value["repo"]), "account": validate_account(value["account"])}


def remote_branches(value):
    value = fields(value, "head head_commit base base_exists", "remote branches")
    head_commit = value["head_commit"]
    return {
        "head": branch(value["head"]), "base": branch(value["base"]),
        "head_commit": head_commit if head_commit == "missing" else optional(commit, head_commit),
        "base_exists": optional(boolean, value["base_exists"]),
    }


def outcome(decision, reason, **evidence):
    return {"decision": decision, "reason": reason, **evidence}


def verify_observation(scope, observed):
    account = optional(validate_account, observed["account"])
    repo = optional(validate_repo, observed["repo"])
    local_head = optional(branch, observed["local_head"])
    local_commit = optional(commit, observed["local_commit"])
    if account is not None and account != scope["account"]:
        return outcome("blocked", "account_mismatch"), local_commit
    if repo is not None and repo != scope["repo"]:
        return outcome("blocked", "repository_mismatch"), local_commit
    if local_head is not None and local_head != scope["head"]:
        return outcome("blocked", "checkout_branch_mismatch"), local_commit
    if any(value is None for value in (account, repo, local_head, local_commit, observed["issue"])):
        return outcome("unavailable", "identity_or_checkout_unavailable"), local_commit
    try:
        verify_issue(scope["issue"], repo, account,
                     {"account": account, "repo": repo, "issue": observed["issue"]})
    except ValueError:
        return outcome("blocked", "issue_verification_failed"), local_commit
    return None, local_commit


def read_request(request, names):
    request = fields(request, "version target observed " + names, "request")
    if type(request["version"]) is not int or request["version"] != 1:
        raise ValueError("expected handoff request version 1")
    return target(request["target"])


def creation_history(value, repo):
    value = fields(value, "state pr", "draft creation history")
    state = choice(value["state"], HISTORY, "draft creation history state")
    pr = optional(lambda url: pull_url(url, repo), value["pr"])
    if ((state == "created_rechecked" and pr is None)
            or (state in ("none", "failed_rechecked") and pr is not None)):
        raise ValueError("draft creation history and reported pull request disagree")
    return state, pr


def prepare(request):
    scope = read_request(request, "approval history private_content")
    approval = request["approval"]
    if approval is not None:
        approval = fields(approval, "scope push create private_content", "approval")
        approval_scope = target(approval["scope"])
        for action in ("push", "create", "private_content"):
            boolean(approval[action])
    history, created = creation_history(request["history"], scope["repo"])
    private = boolean(request["private_content"])
    observed = fields(request["observed"], IDENTITY_FIELDS + " remote push_target existing", "observation")
    problem, local_commit = verify_observation(scope, observed)
    remote = optional(remote_branches, observed["remote"])
    destination = optional(push_target, observed["push_target"])
    existing = lookup(observed["existing"], scope["repo"])
    if problem:
        return problem
    if local_commit != scope["commit"]:
        return outcome("blocked", "checkout_commit_mismatch")
    if history == "lookup_required":
        return outcome("requery", "creation_needs_fresh_lookup")
    if existing is None or not existing[0]:
        return outcome("unavailable", "pull_request_lookup_incomplete")
    if history != "none" and not existing[1]:
        return outcome("requery", "creation_needs_all_states_lookup")
    if remote is None:
        return outcome("unavailable", "remote_branches_unavailable")
    if (remote["head"], remote["base"]) != (scope["head"], scope["base"]):
        return outcome("blocked", "remote_refs_mismatch")
    if remote["base_exists"] is None or remote["head_commit"] is None:
        return outcome("unavailable", "remote_branches_unavailable")
    if not remote["base_exists"]:
        return outcome("blocked", "remote_base_missing")

    # Query all open PRs for this branch. A different base or fork is a conflict.
    candidates = existing[2]
    if candidates:
        if len(candidates) == 1:
            candidate = candidates[0]
            if (candidate["state"] == "OPEN" and candidate["draft"]
                    and candidate["head_repo"] == scope["repo"] and candidate["head"] == scope["head"]
                    and candidate["base"] == scope["base"]
                    and candidate["commit"] == remote["head_commit"] == scope["commit"]
                    and (created is None or candidate["url"] == created)):
                if candidate["issue"] != scope["issue"]:
                    return outcome("blocked", "pull_request_issue_mismatch")
                return outcome("reuse", "matching_draft", pr=candidate["url"])
        return outcome("blocked", "pull_request_conflict")
    if history == "created_rechecked":
        return outcome("blocked", "reported_draft_missing")
    if history == "failed_rechecked" and remote["head_commit"] == "missing":
        return outcome("blocked", "attempted_draft_head_missing")
    if remote["head_commit"] not in ("missing", scope["commit"]):
        return outcome("blocked", "remote_head_commit_mismatch")

    action = "push" if remote["head_commit"] == "missing" else "create"
    if approval is None:
        return outcome("blocked", f"{action}_authorization_required")
    if approval_scope != scope:
        return outcome("blocked", "authorization_scope_mismatch")
    if not approval[action]:
        return outcome("blocked", f"{action}_authorization_required")
    if private and not approval["private_content"]:
        return outcome("blocked", "private_content_authorization_required")
    if action == "push":
        if destination is None:
            return outcome("unavailable", "push_target_unavailable")
        if destination != {"repo": scope["repo"], "account": scope["account"]}:
            return outcome("blocked", "push_target_mismatch")
    return outcome(action, "verified_and_authorized")


def check_state(entry):
    if not isinstance(entry, dict):
        raise ValueError("invalid check entry")
    if entry.get("kind") == "status_context":
        fields(entry, "kind state", "status context")
        if entry["state"] == "SUCCESS":
            return "passed"
        if entry["state"] in ("ERROR", "FAILURE"):
            return "failed"
        if entry["state"] in ("PENDING", "EXPECTED"):
            return "pending"
        return "unknown"
    fields(entry, "kind status conclusion", "check run")
    if entry["kind"] != "check_run":
        return "unknown"
    if entry["status"] in ("EXPECTED", "IN_PROGRESS", "PENDING", "QUEUED", "REQUESTED", "WAITING"):
        return "pending" if entry["conclusion"] in (None, "") else "unknown"
    if entry["status"] != "COMPLETED":
        return "unknown"
    if entry["conclusion"] == "SUCCESS":
        return "passed"
    if entry["conclusion"] in ("ACTION_REQUIRED", "CANCELLED", "FAILURE", "STARTUP_FAILURE", "TIMED_OUT"):
        return "failed"
    if entry["conclusion"] == "STALE":
        return "stale"
    # Skipped, neutral or an unexpected conclusion is not evidence of success.
    return "unknown"


def evidence_list(value, names, label):
    fields(value, "complete entries " + names, label)
    complete = boolean(value["complete"])
    if not isinstance(value["entries"], list):
        raise ValueError(f"invalid {label} entries")
    return complete, value["entries"]


def checks(value, current_head):
    if value is None:
        return "unavailable"
    complete, entries = evidence_list(value, "commit", "checks")
    check_head = optional(commit, value["commit"])
    states = {check_state(entry) for entry in entries}
    if check_head is None:
        return "unknown"
    if check_head != current_head:
        return "stale"
    for state in ("failed", "pending", "stale"):
        if state in states:
            return state
    if not complete or "unknown" in states:
        return "unknown"
    return "passed" if states else "absent"


def reviews(value, current_head):
    if value is None:
        return "unavailable"
    complete, entries = evidence_list(value, "decision", "reviews")
    # gh reports a pull request without a review decision as an empty string.
    decision = None if value["decision"] == "" else value["decision"]
    latest = {}
    pending = False
    for entry in entries:
        fields(entry, "reviewer state commit submitted_at", "review")
        reviewer = entry["reviewer"]
        if type(reviewer) is not int or reviewer < 1:
            raise ValueError("invalid reviewer's GitHub user ID")
        review_head = optional(commit, entry["commit"])
        state = entry["state"]
        if state in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            submitted = entry["submitted_at"]
            if not isinstance(submitted, str) or not UTC_TIME.fullmatch(submitted):
                return "unknown"
            try:
                datetime.strptime(submitted, "%Y-%m-%dT%H:%M:%SZ")
            except ValueError:
                return "unknown"
            previous = latest.get(reviewer)
            if previous is None or submitted > previous[0]:
                latest[reviewer] = (submitted, state, review_head)
            elif submitted == previous[0] and (state, review_head) != previous[1:]:
                latest[reviewer] = (submitted, None, None)
        elif state == "PENDING":
            pending = True
        elif state != "COMMENTED":
            return "unknown"
    if (not complete or decision not in (None, "APPROVED", "CHANGES_REQUESTED", "REVIEW_REQUIRED")
            or any(state is None for _, state, _ in latest.values())):
        return "unknown"
    active = [(state, sha) for _, state, sha in latest.values() if state != "DISMISSED"]
    if any(state == "CHANGES_REQUESTED" and sha == current_head for state, sha in active):
        return "failed" if decision != "APPROVED" else "unknown"
    if any(sha is None for _, sha in active):
        return "unknown"
    if any(sha != current_head for _, sha in active):
        return "stale"
    if decision == "REVIEW_REQUIRED" or pending:
        return "pending"
    if active:
        return "approved" if decision == "APPROVED" else "unknown"
    return "absent" if decision is None else "unknown"


def resume(request):
    scope = read_request(request, "pr")
    saved = optional(lambda value: pull_url(value, scope["repo"]), request["pr"])
    observed = fields(request["observed"], IDENTITY_FIELDS + " pr checks reviews", "observation")
    problem, local_commit = verify_observation(scope, observed)
    if problem:
        return {**problem, "checks": "unavailable", "reviews": "unavailable"}
    if saved is None:
        return outcome("unlinked", "no_saved_pull_request", checks="unavailable", reviews="unavailable")
    if observed["pr"] is None:
        return outcome("unavailable", "pull_request_unavailable", checks="unavailable", reviews="unavailable")
    pr = pull(observed["pr"], scope["repo"])
    if (pr["url"], pr["head_repo"], pr["head"], pr["base"]) != (
            saved, scope["repo"], scope["head"], scope["base"]):
        return outcome("blocked", "pull_request_target_mismatch", checks="unavailable", reviews="unavailable")
    if pr["issue"] != scope["issue"]:
        return outcome("blocked", "pull_request_issue_mismatch", checks="unavailable", reviews="unavailable")

    current_head = pr["commit"]
    current = current_head == local_commit == scope["commit"]
    return outcome(
        "reconciled" if current else "stale", "matched" if current else "commit_changed",
        pr=saved, head=current_head, local_commit=local_commit, approved_commit=scope["commit"],
        pr_state=pr["state"], draft=pr["draft"], checks=checks(observed["checks"], current_head),
        reviews=reviews(observed["reviews"], current_head),
    )


class HandoffParser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "github_handoff.py: invalid arguments. Use --help for command syntax.\n")


def main():
    parser = HandoffParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("operation", choices=("prepare", "resume"), help="read a version 1 JSON request from stdin")
    args = parser.parse_args()
    try:
        request = read_json(sys.stdin.buffer)
        result = prepare(request) if args.operation == "prepare" else resume(request)
    except ValueError as error:
        parser.exit(2, f"github_handoff: {error}\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
