# dev-team release record

The developer approved a shared Codex and Claude Code workflow for new projects, feature development, and maintenance of existing projects. The default deliverable is a verified change in the developer's checkout. Publishing requires a separate request.

## First release · approved rosters

| Entry | Agents, including the lead | Division of work |
| --- | ---: | --- |
| `dev-team` | Chosen with the developer | Recommend a roster for the requested scope and confirm it during planning. |
| `small-dev-team` | 3 | Lead/tester/reviewer, planner/recorder, developer. |
| `medium-dev-team` | 5 | Lead/reviewer, planner/recorder, two developers, independent tester. |
| `large-dev-team` | 7 | Medium plus a designer and an independent code reviewer. |
| `full-dev-team` | 9 | Large plus a security reviewer and an integration engineer. |
| `maintenance-team` | 3 | Lead/tester/reviewer, planner/recorder, developer. Establish current behavior, agree on a focused change, and verify the regression and surrounding behavior. |

## First release · verification

The skill author delivered six entries with a shared workflow. All six passed skill validation and installation, collision, and link checks. Codex `skills/list` and the Claude runtime both listed all six.

Both live Maintenance trials stopped for plan approval before editing code. Each delegated implementation to a developer who fixed a seeded zero-unit bug and added JSON output in a temporary fixture. An independent replay produced these results:

| Host | Regression suite on baseline | Regression suite after repair | External plain-text and JSON assertions |
| --- | --- | --- | --- |
| codex-cli 0.176.0 | Failed | 4 passed | 8 passed |
| Claude Code 2.1.345 | Failed | 5 passed | 8 passed |

For cross-host resume, Claude reconciled the pending Codex plan with the checkout and had its planner record approval. A fresh Codex session reconciled that checkpoint and completed implementation.

The four build rosters received structural review of assignments and scheduling. Only Maintenance received end-to-end trials in the first release. Publication was outside the trials.

## Model reporting observations · 2026-12-12

These observations came from Claude Code 2.1.345 and codex-cli 0.176.0 during design of the next release.

- Claude Code's `claude -p --output-format json` output included `modelUsage` keyed by model ID, `canonicalModel` per entry, and the fields `fallback_credit` and `safety_stops`.
- Codex's `codex exec --json` stdout events omitted the model ID. A session log under `~/.codex/sessions/YYYY/MM/DD/rollout-*-<thread_id>.jsonl` recorded the turn model in `turn_context`. A run without an explicit model used `gpt-6.2-sol`.
- These checks established which metadata appeared. Worker identity within a multi-agent run, its behavior during an actual model fallback, and its behavior during a safety reroute were unverified.

## Roster and reviewer policy revision

All six entries passed skill validation. Both Codex and Claude Code discovered all six. Commit `3350899` preserves the original Maintenance fixture, both repairs, their test suites and the [replay instructions](../tests/maintenance/README.md).

Codex adjudicated ten simulated reviewer and tester cases using the installed skills: same-host-first recovery, exhausted same-host attempts with cross-host judging disabled or enabled, a reported model below the approved minimum, ambiguous model attribution, a safety stop, a switch that still meets the minimum, `allow_unverified` precedence, an approved run exception, and an alternate host that can enforce read-only inspection only. All ten outcomes match the policy. Host results were simulated. See the [cases and answers](../tests/reviewer-routing/README.md).

### Live Medium trial · Claude Code 2.1.345

`/medium-dev-team` was asked to build a stdlib Python word-count CLI in an empty repository, with two developers, an integration owner and an independent tester.

- **Approval.** The lead presented one plan covering scope, seven product decisions, ten acceptance criteria, a five-person roster and model preferences. No product files were written before approval.
- **Delegation.** Dev A built the counting module and 9 unit tests. Dev B built the CLI and 12 subprocess tests against the agreed interface, and owned integration. The tester wrote neither module.
- **Verification.** Integration ran 21 tests and matched criteria 1–9 byte for byte. The independent tester passed all 10 criteria and 13 extra edge cases, and its before-and-after source hashes matched. The lead reviewed all four files, found no defects, and recorded a proportional security note with no findings. An external replay passes: 21 team tests and 8 independent CLI checks. [Replay](../tests/medium/README.md)
- **Record and handoff.** The planner kept decisions, events, task evidence and a model table in the trial's project record. The handoff listed results per criterion, left everything uncommitted, and named the out-of-scope `.gitignore` gap. [Team record](../tests/medium/team-record.md)

Interruptions and how the team handled them:

- Dev B's shell commands were denied twice because they used forms outside the session's allowlist, such as an environment-variable prefix. The lead stopped rather than working around the denial and asked the developer how to proceed, as the policy requires.
- The tester's first run was refused because its command text contained literal non-ASCII whitespace. That session then ended when the driving session's usage limit was reached. Resuming the same Claude session from the record completed the run with ASCII-only commands using Python escapes.

Model evidence:

- The host's stream output tagged every worker message with its model and the delegating tool call. All workers ran `claude-sonnet-5-5`, as requested, and the lead ran `claude-opus-5-5`. This attribution was visible to the external harness. The lead inside the session only had the workers' self-reports, so it correctly recorded worker models as unverified and counted the tester under the developer's prior allowance.
- No model fallback, cross-host judging or same-host reviewer recovery occurred in the live run. Those paths remain covered only by simulation.

Remaining gaps: Small, Large and Full have structural review only. Codex has not run a live Medium trial.
