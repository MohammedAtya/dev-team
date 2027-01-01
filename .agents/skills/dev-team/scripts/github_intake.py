"""Select and verify one GitHub.com issue using offline evidence."""

import argparse
import json
import re
import sys


LOGIN = r"[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*"
REPOSITORY = re.compile(rf"({LOGIN})/([A-Za-z0-9_.-]{{1,100}})")
NUMBER = r"[1-9][0-9]{0,9}"
ISSUE_URL = re.compile(rf"(?ai:https://github\.com)/([^/]+/[^/]+)/issues/({NUMBER})")
ISSUE_SHORT = re.compile(rf"([^/#]+/[^/#]+)#({NUMBER})")
MAX_ISSUE_NUMBER = (1 << 31) - 1
MAX_EVIDENCE_SIZE = 1024 * 1024


def validate_account(value):
    """Return a normalized GitHub login used for identity comparisons."""
    if not isinstance(value, str) or len(value) > 39 or not re.fullmatch(LOGIN, value):
        raise ValueError("account must be a GitHub login")
    return value.lower()


def validate_repo(value):
    """Return a normalized GitHub.com owner/repo name."""
    match = REPOSITORY.fullmatch(value) if isinstance(value, str) else None
    if not match or len(match[1]) > 39 or match[2] in (".", "..") or match[2].lower().endswith(".git"):
        raise ValueError("repository must be a GitHub.com owner/repo name")
    return value.lower()


def _issue_number(value):
    if isinstance(value, str) and re.fullmatch(NUMBER, value):
        value = int(value)
    if type(value) is not int or not 1 <= value <= MAX_ISSUE_NUMBER:
        raise ValueError("issue number must be between 1 and 2147483647")
    return value


def parse_reference(reference, repo=None):
    """Return repo, number and canonical URL for a single issue selection."""
    expected_repo = validate_repo(repo) if repo is not None else None
    if isinstance(reference, str):
        match = ISSUE_URL.fullmatch(reference) or ISSUE_SHORT.fullmatch(reference)
        if match:
            selected_repo = validate_repo(match[1])
            if expected_repo is not None and expected_repo != selected_repo:
                raise ValueError("issue repository does not match the selected repository")
            return _issue_identity(selected_repo, _issue_number(match[2]))
        if not re.fullmatch(r"[0-9]+", reference):
            raise ValueError("use a GitHub.com issue URL, owner/repo#number, or number with --repo")

    number = _issue_number(reference)
    if expected_repo is None:
        raise ValueError("a bare issue number requires --repo owner/repo")
    return _issue_identity(expected_repo, number)


def _issue_identity(repo, number):
    return {"repo": repo, "number": number, "url": f"https://github.com/{repo}/issues/{number}"}


def verify_issue(reference, repo, account, observed):
    """Check observed native-tool identities against an independently selected issue."""
    if repo is None:
        raise ValueError("issue verification requires the selected repository")
    selected = parse_reference(reference, repo)
    expected_account = validate_account(account)
    if observed is None:
        raise ValueError("GitHub evidence is unavailable. Continue with the local workflow.")
    if not isinstance(observed, dict):
        raise ValueError("GitHub evidence must be a JSON object")
    if observed.get("account") is None:
        raise ValueError("authenticated GitHub account is unavailable. Continue with the local workflow.")
    if validate_account(observed["account"]) != expected_account:
        raise ValueError("authenticated account does not match the expected account")
    if observed.get("repo") is None:
        raise ValueError("GitHub repository is unavailable. Continue with the local workflow.")
    if validate_repo(observed["repo"]) != selected["repo"]:
        raise ValueError("observed repository does not match the selected repository")

    issue = observed.get("issue")
    if issue is None:
        raise ValueError("GitHub issue is unavailable. Continue with the local workflow.")
    if not isinstance(issue, dict):
        raise ValueError("observed issue must be a JSON object")
    number = issue.get("number")
    if type(number) is not int or _issue_number(number) != selected["number"]:
        raise ValueError("observed issue number does not match the selected issue")
    url = issue.get("url")
    if not isinstance(url, str) or not ISSUE_URL.fullmatch(url):
        raise ValueError("observed issue requires a GitHub.com issue URL")
    if parse_reference(url) != selected:
        raise ValueError("observed issue URL does not match the selected issue")

    result = {**selected, "account": expected_account}
    visibility = observed.get("visibility")
    if visibility not in (None, "PUBLIC", "PRIVATE", "INTERNAL"):
        raise ValueError("observed repository visibility is invalid")
    state = issue.get("state")
    if state not in (None, "OPEN", "CLOSED"):
        raise ValueError("observed issue state is invalid")
    if visibility == "PUBLIC" and state is not None:
        result["state"] = state
    return result


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _invalid_constant(_value):
    raise ValueError


def read_json(stream):
    """Read bounded JSON evidence without displaying any of its contents on error."""
    raw = stream.read(MAX_EVIDENCE_SIZE + 1)
    if len(raw) > MAX_EVIDENCE_SIZE:
        raise ValueError("GitHub evidence exceeds the input size limit")
    try:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return json.loads(raw, object_pairs_hook=_unique_keys, parse_constant=_invalid_constant)
    except (ValueError, RecursionError, OverflowError):
        raise ValueError("GitHub evidence must be valid UTF-8 JSON with unique keys") from None


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, _message):
        self.exit(2, "github_intake.py: invalid arguments. Use --help for command syntax.\n")


def main():
    parser = _ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    select = commands.add_parser("parse", help="select one issue", allow_abbrev=False)
    select.add_argument("reference")
    select.add_argument("--repo", action="append")
    verify = commands.add_parser("verify", help="verify observed identities from stdin", allow_abbrev=False)
    verify.add_argument("reference")
    verify.add_argument("--repo", action="append", required=True)
    verify.add_argument("--account", action="append", required=True)
    args = parser.parse_args()

    try:
        repos = args.repo or [None]
        if len(repos) != 1 or (args.command == "verify" and len(args.account) != 1):
            raise ValueError("supply --repo and --account at most once")
        if args.command == "verify":
            result = verify_issue(args.reference, repos[0], args.account[0], read_json(sys.stdin.buffer))
        else:
            result = parse_reference(args.reference, repos[0])
    except ValueError as error:
        parser.exit(2, f"github_intake.py: {error}\n")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
