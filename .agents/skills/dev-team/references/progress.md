# Optional project progress dashboard

The developer can ask for a local progress dashboard when approving a plan or resuming a run. The planner records the approved tasks in `.dev-team/progress.json` under the project root. A project with an existing Markdown record can opt in by recording the task state it can verify against the current checkout and handoffs. Projects can continue using their Markdown record alone.

## Record checkpoints

- Keep one planner responsible for editing the snapshot. Use stable task IDs from the approved plan and connect dependencies by ID. Record actual status when approved assignments start, at handoffs, after checks, at pauses and after resume reconciliation. Use the top-level `next_action` to report the next team action, including what must happen before work can resume after a pause. Put the cause of a task-specific blocker on the affected task.
- Mark a task `done` only after its required evidence is available and matches the checkout being handed off. Summarize the relevant result in `evidence`. Record the changed paths or revision, checks run and their outcomes in the Markdown record. When reopening work, remove or revise stale evidence and reassess any dependent work whose checks may no longer hold.
- On resume, reconcile the latest snapshot, the Markdown record and any chat checkpoint against the checkout, actual handoffs and test results. Keep prior approvals, decisions, cumulative usage and pending reservations in the Markdown record. Apply the existing [run-limit rules](limits.md) before restarting workers. If no planner can run, relay the checkpoint and pending work in chat for the planner to reconcile when available.
- Validate the content against the format below. Write the complete UTF-8 JSON to a temporary file in `.dev-team`, then use an atomic rename over `progress.json` such as `os.replace`. Use ordinary project files and directories. Update the snapshot timestamp on each saved checkpoint. For a changed task, update its task timestamp when known. Read the saved state with the status command.

## Snapshot format

The top-level object requires integer `version` with value `1`, a project name in `project`, a checkpoint timestamp in `updated_at`, a `next_action` and a `tasks` array. An empty `tasks` array is valid.

| Task field | Rule |
| --- | --- |
| `id`, `title`, `owner` | Required strings. Every task ID is unique. Use the approved role or owner name. |
| `status` | Required. Use `pending`, `in_progress`, `blocked` or `done`. |
| `depends_on` | Required array of task IDs in this snapshot. Use `[]` for a task without dependencies. Dependencies must be acyclic. |
| `blocker` | Required for `blocked`. Omit it once the task can proceed. |
| `evidence` | Required for `done`. Optional for other statuses when evidence is useful to a handoff. |
| `remaining_hours` | Optional finite nonnegative number for unfinished work, including blocked work. Omission means no estimate. Use zero only for an estimate of zero hours. For nonzero numbers written as decimals or with an exponent, use at most 324 decimal places and a value below `1e309`. Remove the field when the task is complete. |
| `updated_at` | Optional timestamp for this task. Omission means the task update time is unknown. |
| `next_action` | Optional task-level action. |

Use nonblank, single-line strings without control characters. Timestamps use an ISO date and time with an explicit offset or `Z`, as in the example. JSON keys must be unique. The status command displays the documented fields.

```json
{
  "version": 1,
  "project": "Wordcount CLI",
  "updated_at": "2026-12-13T10:15:00Z",
  "next_action": "Obtain the encoding fixture and rerun the saved CLI tests.",
  "tasks": [
    {
      "id": "core",
      "title": "Count words",
      "owner": "developer-a",
      "status": "done",
      "depends_on": [],
      "evidence": "python3 -B tests/test_core.py passed all 4 checks in revision abc1234.",
      "updated_at": "2026-12-13T09:50:00Z"
    },
    {
      "id": "cli",
      "title": "Validate encoding through the CLI",
      "owner": "tester",
      "status": "blocked",
      "depends_on": ["core"],
      "blocker": "The approved encoding fixture is unavailable.",
      "remaining_hours": 1.5,
      "updated_at": "2026-12-13T10:15:00Z",
      "next_action": "Run python3 -B tests/test_cli.py when the fixture arrives."
    },
    {
      "id": "handoff",
      "title": "Verify the integrated changes",
      "owner": "lead",
      "status": "pending",
      "depends_on": ["cli"]
    }
  ]
}
```

## View the snapshot

Use Python 3.9 or later and the actual path to [scripts/progress.py](../scripts/progress.py) in the installed skill. Run from the project root or select it with `--project`.

```sh
python3 -B /path/to/dev-team/scripts/progress.py --project /path/to/project
python3 -B /path/to/dev-team/scripts/progress.py --project /path/to/project --html /path/to/progress.html
```

The command prints text by default. Open the generated HTML file in a browser and run the command again after newer checkpoints. The snapshot update time shows which checkpoint you are viewing. Any hours subtotal covers unfinished tasks with recorded estimates, and the view identifies missing estimates and blocked effort.
