# Maintenance trial replay

From the repository root, run:

```sh
python3 tests/maintenance/replay.py
```

The original task was to add a JSON output option to a two-argument total calculator, preserve plain integer output, and charge zero for zero units. Both live trials started from `baseline.py`. Each host directory contains its original submitted program (`repair.py`) and regression suite (`suite.py`).

The replay copies the artifacts to a temporary directory under their original filenames and runs them using the Python standard library. It reproduces the original wrong charge, checks that each suite detects it, reruns the suite against the corresponding repair, and exercises each repaired CLI with eight independent plain-text and JSON checks. It replays the delivered code. Agent delegation, approval and handoff observations from the live sessions are recorded in the [release record](../../docs/release-record.md).
