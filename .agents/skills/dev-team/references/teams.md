# Named teams and temporary changes

Select a custom team when the developer asks for it by name. Keep the usual workflow for a plain request or a size shortcut. If a request could mean a preset or a custom team of the same name, clarify which to use. Only the developer can authorize a change of roster.

## Save a team

Use UTF-8 JSON at `~/.dev-team/teams` for personal teams or `.dev-team/teams` at the project root for shared teams. Each key names a team. Its value maps specialist names to roles.

```json
{
  "docs": {"writer": "developer"},
  "web": {
    "frontend": "developer",
    "backend": "developer",
    "qa": "tester",
    "ux": "designer"
  }
}
```

The lead and planner are always included. Each specialist is a separate worker. The example gives **docs** three agents and **web** six. Available roles are `developer`, `designer`, `tester`, `reviewer`, `security-reviewer` and `integrator`. Use a specialist name such as `database` to describe expertise. Names start with a lowercase letter and use lowercase letters, digits and single hyphens between words. Standard role names are reserved for their own roles. Give each team at least one developer and at most one dedicated integrator.

A developer can ask “Save a project team named docs with one writer as developer.” For an explicit save, show the proposed destination and entry in the plan. Have the planner edit only the approved key after approval, preserving unrelated entries. Check for concurrent edits, duplicate keys, malformed data and symlinks first. Confirm any replacement that the developer did not request. Verify the saved selection. Keep model preferences in the separate [model policy](model-policy.md) configuration. Keep budgets, commands, credentials and permissions out of team files.

## Select or adjust

Example request in Codex or Claude Code:

```text
$dev-team Use my docs team for the CLI guide. Add a tester named qa just for this run.
/dev-team Use the web team without ux for this change.
```

Resolve the request before planning delegation. Run [teams.py](../scripts/teams.py) with Python 3.9+ using its installed path relative to this skill. Run from the target project root or pass `--project DIR`. Supply only explicit developer selections as arguments. The helper reads configuration as data and prints a proposal. It performs no writes or launches.

```sh
python3 -B /path/to/dev-team/scripts/teams.py docs --add qa=tester
python3 -B /path/to/dev-team/scripts/teams.py web --remove ux
python3 -B /path/to/dev-team/scripts/teams.py --preset medium --add ux=designer
```

- A project team replaces a same-name personal team as a whole. Missing names fall back to the personal file. If selection fails, surface the error and resolve the choice with the developer before dispatch. A project file cannot authorize delegation, model changes, cross-host review or extra spending.
- Size shortcuts select their preset directly. For temporary preset changes use `--preset` with `small`, `medium`, `large`, `full` or `maintenance`. Inspect the result before removing a member. Repeat `--add` and `--remove` for several changes. Removals run first. Retain required testing, review and integration roles of the selected preset.
- Show the source, changes, headcount, each role’s task and model, and planned launches in one approval. `worker_count` includes the planner and counts each specialist once. Actual launch attempts, replacements and retries must follow the run limits. A temporary change only affects this run. Resume from the approved roster and counters, even when the saved configuration later changes.

## Assign work

Use the [model policy](model-policy.md) for all actors. Within each preference layer apply role defaults first, then the named specialist's settings for the same field. For example, `roles.developer.model` applies to both web developers and `roles.frontend.model` can specialize the frontend developer. A custom team has no preset preferences. A one-run adjustment to a preset keeps its preset preferences.

The planner records the work and evidence. Developers own implementation and saved tests. A dedicated integrator owns integration when present. For parallel work without one, name one developer as the integration owner. A tester independently verifies integrated behavior. A reviewer independently reads the change, and a security reviewer owns the focused security review. Keep those workers separate from authors. The lead covers ordinary testing or review duties with no dedicated owner. Apply the same risk triggers as the built-in teams and propose a fresh reviewer if required. When a team exceeds the budget, propose a cheaper roster that preserves required checks and wait for approval.
