# Medium trial replay

From the repository root, run:

```sh
python3 tests/medium/replay.py
```

The live trial asked `/medium-dev-team` in Claude Code to build a stdlib Python word-count CLI in an empty repository. One developer owned the counting module, a second owned the CLI and integrated both, and an independent tester verified the result. `delivered/` holds the four files the team produced. `team-record.md` is the planner's final project record, with the approved decisions, task evidence and model identity table.

The replay copies the delivered files to a temporary directory, runs the team's 21-test suite, and runs eight independent CLI checks that the team did not write. It replays the delivered code. The approval, delegation and handoff observations are in the [release record](../../docs/release-record.md).
