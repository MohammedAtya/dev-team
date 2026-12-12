# dev-team project record

## Scope and approval

On 2026-12-12 the developer approved the next release, including same-host-first reviewer fallback. Deliver the revised standalone skills for Codex and Claude Code, a reproducible Maintenance fixture, and evidence from one real Medium delivery. The default handoff is local. Earlier Maintenance trials and model-reporting observations are in the [release record](docs/release-record.md).

## Approved decisions

- Keep `dev-team` and `maintenance-team` as the main entries, plus four direct shortcuts for the Small (3), Medium (5), Large (7), and Full (9) presets. Counts include the lead. The lead and planner propose the actual roles from the work. Record each role's purpose, responsibilities and requested model. Approve scope, criteria and roster together. Ask before changing the team size.
- Maintenance defaults to a lead/tester/reviewer, planner/recorder, and developer. Authentication, permissions, payments, personal data, migrations, or a large change warrant a fresh independent reviewer. Propose a fourth reviewer for risky Maintenance in the plan. If a new risk calls for a roster change during delivery, take it back to the developer.
- Use the four configurable model tiers Haiku/Luna, Sonnet/Terra, Opus/Sol and Fable/Astra in ascending order. Within a tier prefer a newer version where available. Planning-only roles may use any model. The suggested model for testers and reviewers (including a reviewing lead) is at least the highest contributing author's tier. A per-run approval overrides project or personal defaults. Disclose a lower-than-suggested choice during approval and in the handoff.
- Apply the approved minimum throughout fallback. Record the task, role, requested model, worker-specific host evidence, any switch, resolution and sign-off. Technical findings and reproduced test results remain usable when the model is unknown. Mark the model requirement met, unverified, or below the approved minimum. An unverified review may count through explicit acceptance or a role-specific preference, optionally scoped to a preset. A host-reported switch that meets the approved minimum is logged and remains eligible. A switch below it requires a recorded exception to count. Ordinary lead reviews without an approved minimum need no model evidence.
- Try a fresh reviewer on the same host first when the requested reviewer is unavailable. Use only a candidate that meets the approved minimum, including when it shares the author's model. Allow at most one retry for a clearly transient availability failure. Additional read-only judging on the other host requires opt-in. A safety stop or refusal with an unclear cause ends that attempt. Implementation stays on the lead's host. Resuming the whole project on another host through its on-disk record remains available.
- The planner owns the active project record. Store release evidence separately so a new task can be resumed from the root record.

## Assignments and verification

| Owner | Deliverable and acceptance check | Status |
| --- | --- | --- |
| Planner | Update the README, active project record and historical release record. | Done. Medium evidence recorded in the release record. |
| Skill author | Update the six skill entries and shared model policy. Validate entry points, links and precedence on both host layouts. | All six passed skill validation. Both hosts discovered all six. |
| Fixture author | Preserve a reproducible Maintenance baseline and replay the regression against the buggy and repaired code. | Reproducible baseline, repairs and suites committed in `3350899`. |
| Verification owner | Run a real Medium delivery through approval, both developers, integration and independent testing. Record which review evidence supports sign-off. Exercise unavailable-model routing separately in simulation. | Done on Claude Code. All 10 criteria passed independent testing. Tester sign-off counted under the developer's prior allowance for unverified identity. Ten simulated routing cases match the policy. Replays are in `tests/medium/` and `tests/reviewer-routing/`. |

Follow-up trials on 2026-12-13 ran Small, Large, Full and risky Maintenance on Claude Code, and Medium on Codex. All passed independent replays. They led to two skill clarifications and worker-level model verification, recorded in the [release record](docs/release-record.md). Open gaps: no live model fallback, reviewer recovery or cross-host judging, and the clarified integration rule hasn't been re-run on Codex. The repository stays private until the developer releases it.