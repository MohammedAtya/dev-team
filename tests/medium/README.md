# Medium trial replay

From the repository root, run:

```sh
python3 tests/medium/replay.py
```

The live trial asked `/medium-dev-team` in Claude Code to build a stdlib Python word-count CLI in an empty repository. One developer owned the counting module, a second owned the CLI and integrated both, and an independent tester verified the result. `delivered/` holds the four files the team produced. `team-record.md` is the planner's final project record, with the approved decisions, task evidence and model identity table.

`codex/` holds the same request delivered by `$medium-dev-team` in codex-cli 0.176.0, with its own `delivered/` files and `team-record.md`.

The replay copies each host's delivered files to a temporary directory, runs that team's suite (21 tests for Claude Code, 1 test with 3 subcases for Codex), and runs eight independent CLI checks that the team did not write. It replays the delivered code. The approval, delegation and handoff observations are in the [release record](../../docs/release-record.md).
