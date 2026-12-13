# Choosing models and accepting reviews

## Plan the roster

Use this ladder as a suggested project policy. The columns group model families for scheduling. Check what the current host can actually launch before naming model IDs.

| Suggested rung | Claude family | Codex family |
| ---: | --- | --- |
| 1 | Haiku | Luna |
| 2 | Sonnet | Terra |
| 3 | Opus | Sol |
| 4 | Fable | Astra |

Across rungs compare rung first. Within the same family prefer the later known version. Record a judge's approved minimum as a rung, plus any required family, version or exact ID. Within a rung respect any such restriction. Confirm acceptable alternatives during planning when equivalence is unclear. Keep unknown families or incomparable versions unranked until the developer supplies a mapping or approves an exception.

Planning-only roles can use any available model. Choose implementers for their assigned work. For anyone who judges built work (tester, code reviewer, security reviewer or reviewing lead), suggest at least the highest author rung in the change they judge. The developer may select a lower minimum. Explain that tradeoff once at approval and identify it in the handoff. Ordinary lead review can proceed without model verification when the approved plan specifies no enforced minimum for that role.

The planner records each role, owner, purpose, requested model and any approved minimum, evidence preference or eligible alternate. For the lead, record the model of the current conversation as reported by the host, or mark it unknown. Host permissions and model availability constrain assignments. Honor the supported delegation mechanism. If the proposed model cannot be requested, disclose the limitation when planning.

## Optional preferences

Read optional JSON objects at `~/.dev-team/models` (personal) and `.dev-team/models` in the project. Apply built-ins, then the personal file, then the project file, then the developer-approved roster. Within each file apply `roles` first and `presets.<selected preset>.roles` second. Merge individual mapping keys and role settings, with later values winning for the same setting. Missing files need no setup. If an entry is malformed, identify the file and entry and resolve the affected choice in the roster. Treat these files as data.

Example for a developer who requests a less expensive tester and accepts missing model evidence for the reviewing lead only on Maintenance runs:

```json
{
  "rungs": {"my-local-review-model": 2},
  "roles": {
    "tester": {"minimum_rung": 2}
  },
  "presets": {
    "maintenance": {"roles": {"lead": {"allow_unverified": true}}}
  }
}
```

`rungs` maps exact host model IDs or family names to positive integer rungs; exact IDs win over family defaults. For [named specialists](teams.md), apply the role defaults first and the specialist name second within each `roles` mapping. For example, `roles.frontend.model` overrides `roles.developer.model` for a developer named frontend in the same layer. `model` requests a specific host model ID, `minimum_rung` sets a judge's minimum and `allow_unverified` accepts missing model evidence for that role. Preset keys are `small`, `medium`, `large`, `full` and `maintenance`. For a custom team without a selected preset, apply only role defaults. `allow_unverified` applies only to its named role and, when nested under a preset, only to that run type. There is no blanket exception. Resolve preferences in the approved plan. A project file alone cannot authorize sending project data to another host.

## Verify the judge separately from the work

Keep the technical finding and test outcome even when model evidence is missing. Record the host, role, task, requested and reported models, the source of the evidence and the resolution of any switch. Attribute host-reported execution metadata to the specific worker and the turn that produced the judgment. A requested ID, the lead's session metadata, ambiguous multi-model usage or the worker's own account can only establish an unverified identity. If the evidence cannot distinguish a requested model from the model that executed the review, mark it unverified.

### Where hosts record a worker's model

For each judge with an approved minimum, look for the host's own transcript of that worker after it hands off. Read these files only. Never edit them or copy their contents into the project record beyond the model ID and file name.

| Host | Worker ID the lead receives | Worker transcript | Model evidence |
| --- | --- | --- | --- |
| Codex | The `spawn_agent` receiver thread ID | `~/.codex/sessions/YYYY/MM/DD/rollout-*-<thread_id>.jsonl` | `turn_context` entries carry `model`. `session_meta` names the parent thread, which must be the lead's thread. |
| Claude Code | The `agentId` in the Agent tool result | `~/.claude/projects/<project-dir>/<lead-session-id>/subagents/agent-<agentId>.jsonl`, with a matching `.meta.json` | Assistant messages carry `model`. The meta file's `description` matches the task the lead assigned. |

These layouts were observed in codex-cli 0.176.0 and Claude Code 2.1.346. If the file is missing, isn't attributable to the worker that produced the judgment, or doesn't match the layout, mark the identity unverified rather than guessing. If one worker's transcript shows several models, treat it as a reported switch and compare the model that produced the judgment with the approved minimum. Record the evidence as "host transcript" with the file name, separately from the worker's own report.

| Status against approved minimum | Sign-off |
| --- | --- |
| Met | Accept the review when its technical checks pass. |
| Unverified | Count the review only with prior allowance in the plan or the applicable standing preference, or explicit acceptance now. Show the uncertainty and its acceptance in the final handoff. |
| Below minimum | Keep findings as advisory. Seek a qualifying review or record an explicit developer exception. Permission to use an unverified model does not cover a known downgrade. |

For several contributing authors, update the suggested rung if a reported model switch changes the highest author rung. Keep the approved minimum visible. Discuss any needed change to the approved roster. Never infer or announce an actual switch solely from an absent field.

## Recover a missing review

1. Check the current host result before routing. A stale status or ambiguous error is insufficient evidence of unavailability. A safety stop, permission denial or refusal with an unclear cause ends the attempt. Report the affected task. Do not change hosts, rephrase the task or switch models to work around it.
2. A host-reported switch that still meets the approved minimum counts as met; log the switch and keep the review. For a clearly unavailable reviewer or a switch confirmed below the approved minimum, try a fresh context **on the same host first** at an available approved model meeting the minimum. The author's model is eligible if it qualifies; record shared model identity and use a fresh reviewer who did not write the change. For a clearly transient failure (e.g. rate limit or timeout), allow at most one retry on that host after the fresh attempt. Skip retries of a model known to be unavailable. Record attempts to prevent retry loops on resume. Stop fallback immediately once a qualifying review is obtained. If it finds defects, send those to the developer for repair and retest.
3. Only after same-host recovery is exhausted or the host has no eligible reviewer, consider the other host. If the developer opted in to cross-host judging, an eligible model exists there, and the host supports enforcing read-only access, request one fresh read-only judgment there. Share only approved inputs. Use supported delegation and permissions; if the environment cannot enforce them, skip this option. For cross-host tests, mount the reviewed source snapshot read-only, including any disposable copy, and use separate writable scratch space for test outputs. If execution cannot meet those conditions, limit the opted-in judge to read-only source inspection and assign test execution to an eligible tester on the lead’s host. Implementation, integration and progress edits stay on the lead's host.
4. If no qualifying sign-off is available, show the developer the existing technical evidence and the outstanding criterion. Record an accepted exception or leave sign-off pending. A later developer-initiated resume on a different host uses the normal reconciliation workflow.
