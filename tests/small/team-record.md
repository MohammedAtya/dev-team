# DEV-TEAM-PLAN

Approved by the developer on 2026-12-13.

## Request

`python3 notes.py search TERM` prints the notes whose text contains TERM, case-insensitively, in the same format as `list`. `python3 notes.py delete ID` removes that note and prints `Deleted note ID`. An unknown or non-numeric ID prints an error to stderr, changes nothing and exits 1. Existing add and list behavior and IDs must keep working.

## Scope

- In: `search` and `delete` subcommands in notes.py, an updated usage string, and unittest coverage in test_notes.py.
- Out or deferred: edit/update, deleting several notes, regex or fuzzy search, result counts, file locking or atomic writes, renumbering IDs.

## Acceptance criteria

1. `search TERM` prints each match as `ID: text`, in file order, in the same format as `list`, and exits 0.
2. Matching is a case-insensitive substring match (`search MILK` finds "buy milk").
3. With no match, stdout and stderr are empty and the exit code is 0.
4. `delete ID` on an existing note prints `Deleted note ID` to stdout, exits 0 and removes only that note. A later `list` confirms it.
5. An unknown ID gives one stderr error line, empty stdout and exit 1. notes.json is byte-for-byte unchanged, and a missing file stays missing.
6. A non-numeric ID (for example `abc` or `1.5`) behaves exactly like criterion 5: stderr error, empty stdout, exit 1, file byte-for-byte unchanged.
7. Regression: `add` and `list` output and exit codes are unchanged, and the existing test still passes.
8. After a delete the remaining IDs are unchanged, and the next `add` uses the max+1 rule. Tests cover deleting a middle note and the highest note.

## Decisions

- D1: multi-word `search` joins its args with a space, like `add`.
- D2: keep the max+1 ID rule. Deleting the highest note lets its ID be reissued. This is accepted.
- D3: error wording is `error: no note with id N` and `error: invalid note id 'X'`. Tests check only that stderr is non-empty and names the input.
- D4: argument-count errors (`delete` with no ID or extra args, `search` with no term) print usage to stderr and exit 2.
- D5: if notes.json is missing, `search` is silent with exit 0. `delete` gives the unknown-ID error with exit 1 and creates no file.
- D6: only ASCII-digit IDs are accepted. Anything else, including signs and whitespace, counts as non-numeric.

## Roster (Small preset, 3)

- Lead/tester/reviewer: claude-opus-5-5, as reported by the host session (unverified). Ordinary lead review, no enforced minimum. The suggested minimum would be rung 2.
- Planner/recorder: Sonnet.
- Full-stack developer: Sonnet (rung 2).
- No independent reviewer, because of the risk profile. The lead does a quick defensive check on ID parsing and on no write happening on failure. No cross-host judging.

## Constraints for every worker

Only `python3 ...` and `git ...` commands. ASCII-only command text. No pipes, chains, redirection, env-var prefixes or background jobs. Everything stays local, and nothing is committed.

## Tasks

| ID | Owner | Depends on | Deliverable | Check |
|----|-------|-----------|-------------|-------|
| T0 | planner | approval | this file | lead confirms it matches the approved answers |
| T1+T2 | developer | none (runs in parallel with T0, outputs are independent) | notes.py with `search` and `delete`; unittest tests for criteria 1-8 in test_notes.py using the existing subprocess harness | `python3 -m unittest -v test_notes.py` passes |
| T3 | lead | T1+T2 | final verification and review | full suite passes, every criterion has a test that would fail without the feature, ID parsing and no-write-on-failure checked, `git status` shows changes only to notes.py, test_notes.py and DEV-TEAM-PLAN.md |

## Status / Handoff

- T0: done.
- T1+T2: done (developer). Changed paths: notes.py (search, delete, USAGE constant) and test_notes.py (13 new tests across SearchTest, DeleteTest and UsageTest, plus the original test). Red check: breaking delete's unknown-ID check and removing casefold made 3 tests fail, and restoring them made all pass.
- T3: done (lead).
  - `python3 -m unittest -v test_notes.py`: 14 tests OK.
  - End-to-end CLI walkthrough in a temp dir, run from a scratchpad script. add, list, search, case-insensitive search (casefold matches Strasse with a sharp s), no-match, delete, unknown ID, non-numeric ID, a non-ASCII digit and the leading-zero ID 007 all behaved per spec. The store was byte-identical after the failed deletes, and the next add used max+1.
  - Reviewed the git diff.
  - Defensive check found one defect: a numeric delete ID over 4300 digits raised a ValueError traceback (exit 1, file unchanged, but no clean error line). The developer fixed it by catching ValueError and reporting an unknown ID, and added the regression test test_delete_huge_numeric_id, which failed before the fix and passed after. The lead re-verified it.
- Acceptance criteria 1-8 are all met, each with automated tests.
- Gaps and notes:
  - The lead's model identity (claude-opus-5-5) comes from host session metadata and is unverified. That is acceptable because no minimum was enforced.
  - There is an untracked __pycache__/ from the test runs. No .gitignore exists, and the developer can delete it.
  - Nothing is committed.
- Next action: the developer reviews the local changes and decides on a commit.
