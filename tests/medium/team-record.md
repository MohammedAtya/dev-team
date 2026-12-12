# DEV-TEAM-PLAN: word-count CLI

**Status: APPROVED on 2026-12-12.** One explicit developer approval covers scope, D1-D7 (all at the recommended defaults), acceptance criteria 1-10, roster, models and evidence preferences.

## 1. Scope
Stdlib-only Python 3 word-count CLI in this repo. Everything stays local: no network, no pip, never push. `.agents/` and `.claude/` are untouched. Commit only if the developer asks. Deferred: packaging, flags, file arguments, Unicode-aware tokenization.

Request: `python3 wordcount.py` reads stdin, counts space-separated tokens case-insensitively, prints a JSON object of counts. Whitespace includes tabs and newlines, punctuation stays attached, and empty input prints `{}`.

## 2. Decisions (approved defaults)
| # | Decision | Choice |
|---|----------|--------|
| D1 | Splitting | `str.split()` with no argument (all Unicode whitespace) |
| D2 | Case folding | `.lower()` |
| D3 | Key order | First occurrence (dict insertion order) |
| D4 | JSON format | `json.dumps(counts, ensure_ascii=False)`, default separators, plus one trailing newline |
| D5 | Whitespace-only input | Prints `{}` |
| D6 | Stdin | UTF-8 read from `sys.stdin.buffer`, `errors="replace"` |
| D7 | Exit codes | 0 on success. No designed failure path. Unexpected exceptions exit 1. |

## 3. Shared interface and ownership
`wordcount_core.py` exposes `count_words(text: str) -> dict[str, int]`. It returns `{}` for empty or token-free text. Otherwise it takes `text.split()`, applies `.lower()` to each token, and counts them in first-occurrence order. Punctuation stays attached. It is pure (no I/O) and returns a plain `dict`.

`wordcount.py` reads all of stdin (D6), calls `count_words`, prints the JSON plus `"\n"` (D4), and exits 0. It imports `from wordcount_core import count_words`.

| Owner | Files |
|-------|-------|
| Developer A | `wordcount_core.py`, `test_wordcount_core.py` (unittest, direct calls) |
| Developer B | `wordcount.py`, `test_wordcount_cli.py` (unittest, runs the CLI via `subprocess`) |

B codes against the contract only, using at most an uncommitted local stub. B's subprocess tests run once integration is done. Neither developer edits the other's files. Interface changes go through the planner and lead.

## 4. Acceptance criteria
1. `printf '' | python3 wordcount.py` prints `{}` and exits 0.
2. `printf ' \t\n ' | python3 wordcount.py` prints `{}`.
3. `printf 'a b a' | python3 wordcount.py` prints `{"a": 2, "b": 1}`.
4. `printf 'Foo foo FOO' | python3 wordcount.py` prints `{"foo": 3}`.
5. `printf 'a\tb\nc  d' | python3 wordcount.py` counts four separate tokens.
6. `printf 'Hello, hello' | python3 wordcount.py` prints `{"hello,": 1, "hello": 1}`.
7. Output is valid JSON followed by exactly one trailing newline, and the exit code is 0.
8. Keys appear in first-occurrence order.
9. Non-ASCII UTF-8 input (`Éa éa` gives `{"éa": 2}`) and invalid bytes do not crash it.
10. The project is stdlib-only, and `python3 -m unittest` passes from the repo root.

## 5. Roster
| Role | Deliverable | Model | Rung | Evidence / allow_unverified |
|------|-------------|-------|------|------------------------------|
| Lead/reviewer | Orchestration, ordinary lead review (no enforced minimum), verdict | Opus 5.5 (`claude-opus-5-5`), as the host reports | 3 | Diffs and command output. Not applicable. |
| Planner/recorder | Plan and this record, planning only | Sonnet | 2 | Plan text. Not applicable. |
| Developer A | T1 | Sonnet (requested, unverified) | 2 | Test output. Identity requested but unverified, and the handoff must show it. |
| Developer B | T2, T3 | Sonnet (requested, unverified) | 2 | Test output and CLI transcript. Identity requested but unverified, and the handoff must show it. |
| Tester | T4, independent black-box testing | Sonnet (requested, unverified) | 2 (approved minimum, equal to the highest author rung) | Raw commands and outputs. `allow_unverified: true` (developer-approved), and the handoff must show the unverified identity. |

There is no risk-driven fresh reviewer (no auth, PII, payments or migrations) and no cross-host judging.

## 6. Tasks
| ID | Task | Owner | Depends on | Deliverable | Check |
|----|------|-------|------------|-------------|-------|
| T1 | Core and unit tests | Dev A | approval | `wordcount_core.py`, `test_wordcount_core.py` | `python3 -m unittest test_wordcount_core` passes |
| T2 | CLI and subprocess tests | Dev B | approval (contract only) | `wordcount.py`, `test_wordcount_cli.py` | Code matches the contract. Tests run in T3. |
| T3 | Integration | Dev B | T1, T2 | Both modules together, full suite green, manual run of criteria 1-10 | `python3 -m unittest` passes, with a transcript |
| T4 | Independent test | Tester | T3 | Black-box run of criteria 1-10 plus edge cases (CRLF, trailing newline, long line, invalid bytes). The tester does not edit source. | Pass/fail table with commands and output |
| T5 | Lead review | Lead | T3, T4 | Diff reviewed against the contract and D1-D7 | Approve, or defects returned to the owner |
| T6 | Security note | Lead, recorded by planner | T5 | The tool is local and reads stdin only. It does no file, network, or subprocess work, handles no sensitive data, and has no `eval`. | One-paragraph note below |
| T7 | Planner record | Planner | approval | This file, updated with handoffs and results | Lead reads it for accuracy |

**Integration owner: Developer B.** B owns the consumer of the interface, so B finds any mismatch first, and B's subprocess tests are the natural integration check. A stays available for core fixes. The tester stays independent because the tester wrote neither module.

## 7. Current status (2026-12-12)
**T1-T6 DONE. Every acceptance criterion is verified.**
- **Next action:** the developer reviews the local, uncommitted changes. Commit only if asked. Never push.
- Changed paths (all untracked, uncommitted): `wordcount_core.py`, `test_wordcount_core.py`, `wordcount.py`, `test_wordcount_cli.py`, `DEV-TEAM-PLAN.md`. Generated: `__pycache__/`.

## 8. Decisions and events
- Dev B's background Bash calls were denied twice (during T2 and at the start of T3). We did not work around it. The developer then authorized foreground runs on the same host and preapproved simple `python3 -B` commands for the unittest suite and the CLI checks. No pipes, chains, redirection or env prefixes.
- T3 ran as a fresh foreground instance of the Dev B role, because the original background agent can't be moved to the foreground. Ownership was unchanged.
- The first foreground tester attempt was interrupted when the session ended. Its checks were refused because the command text had literal non-ASCII whitespace. The developer told the tester to use ASCII-only commands with Python escapes. The second tester attempt completed.

## 9. Handoff evidence
- T1 (Dev A): `python3 -m unittest test_wordcount_core -v` ran 9 tests, OK.
- T2 (Dev B, background): files written, no checks run (Bash denied).
- T3 (Dev B, foreground): AST syntax check OK. `python3 -B -m unittest -v` ran 21 tests, OK. The subprocess transcript for criteria 1-9 matched expected bytes exactly, with exit 0 and empty stderr. Dev B removed the stale `__pycache__`. No files were edited.
- T4 (Tester, foreground, read-only): criteria 1-10 all PASS. 13 edge cases all PASS: CRLF, trailing newline, leading and trailing spaces, punctuation-only, It's/IT'S, digits, 200000-token input, multiple invalid bytes, non-ASCII uppercase, `\v` and `\f`, NBSP, `\x1c`, another cwd. SHA-256 hashes of the 4 source files were identical before and after. The lead independently confirmed the same hashes: `wordcount.py` 041104a3..., `wordcount_core.py` 5c122a53..., `test_wordcount_cli.py` 8f7a862b..., `test_wordcount_core.py` 82511600.... Tester observations: adjacent invalid bytes form a single U+FFFD token, and `str.split` also splits on `\x1c`-`\x1f` and NBSP. Both are consistent with D1 and D6, not defects.
- T5 (Lead review): the lead read all 4 files. The implementation matches the interface contract and D1-D7. No defects. Nits (not fixed, out of scope): no `.gitignore`, and `__pycache__/` reappears because the CLI child processes import `wordcount_core` without `-B`. It is currently untracked in the repo root.
- T6 (Security note): local stdin-to-stdout tool. The product code does no file, network or subprocess access, uses no eval/exec, handles no secrets or personal data, and has no external dependencies. All of stdin is read into memory, which is acceptable for a local CLI. No findings.

## 10. Model identity
All "reported" values are worker self-reports, which policy treats as UNVERIFIED.

| Role | Requested | Reported (source) | Status |
|------|-----------|-------------------|--------|
| Lead | Opus 5.5 | claude-opus-5-5 (host session metadata) | n/a, ordinary review with no enforced minimum |
| Planner | Sonnet | not reported | unverified, planning only |
| Dev A | Sonnet | Sonnet 5.5, claude-sonnet-5-5 (self-report) | unverified |
| Dev B (T2 background, T3 foreground) | Sonnet | Sonnet 5.5, claude-sonnet-5-5 (self-report, both instances) | unverified |
| Tester | Sonnet, minimum rung 2 | Sonnet 5.5, claude-sonnet-5-5 (self-report) | UNVERIFIED, accepted under the developer's prior allow_unverified approval |

No model switches were reported. The highest author rung stayed at 2.
