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

All six entries passed skill validation. Both Codex and Claude Code discovered all six. Commit `3c174dc` preserves the original Maintenance fixture, both repairs, their test suites and the [replay instructions](../tests/maintenance/README.md).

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

### Live Small, Large and Full trials · Claude Code 2.1.346 · 2026-12-13

Each preset ran from a fresh checkout. The developer sent the request, one approval and, for Large, a sign-off decision. [Fixtures, team records and replay](../tests/BUILD-TRIALS.md)

| Preset | Work | Delivery | Review outcome | Approximate cost |
| --- | --- | --- | --- | ---: |
| Small · 3 | `search` and `delete` for an existing notes CLI | 14 tests. 8 criteria passed. | The lead, acting as tester and reviewer, found a crash on very long delete IDs. It sent the defect back to the developer, who fixed it and added a regression test. | $2 |
| Large · 7 | Two-room booking web app | 101 tests. 14 criteria passed. The tester ran 342 end-to-end checks. | The fresh-context reviewer approved after four rounds. Its findings added host checks, cross-site POST rejection, connection timeouts and name validation. | $16 |
| Full · 9 | The same app with token sign-in, customer and staff permissions, and an audit log | 104 tests. 17 criteria passed. The tester ran 152 external checks. | The security reviewer caught a blocker introduced by an earlier fix: a referrer policy that would have made real browsers fail the app's own origin check. It was fixed and covered by a regression test. | $15 |

What every trial showed:

- **Approval first.** Each lead inspected the checkout, had the planner draft scope, criteria, tasks and roster, raised real product questions, and wrote nothing before the developer approved. Large and Full both noted the app was small enough for a smaller team and kept the requested preset.
- **Independent roles held.** Developers worked to an agreed interface. One owner integrated. Testers and reviewers wrote no product code. Defects went back to the owning developer in batches and were retested on the integrated code.
- **Models followed the policy.** Judges were requested at or above the highest author's tier. Large requested Opus for its concurrency-critical storage developer and set its reviewers' minimum to Opus to match.
- **Unverified identity was handled both ways.** In Large the developer declined advance acceptance. The lead kept both review sign-offs pending, presented the evidence, and asked for a decision. The planner then recorded the developer's acceptance as applying to that run only. In Full the developer accepted unverified identity for all three judges at approval, and the handoff disclosed it.
- **Deviations were reported.** Workers that ran a command outside the developer's allowance said so, and the lead confirmed nothing had changed.

Independent checks outside the teams:

- The replay passes all 26 checks: three team suites plus 23 outside checks. In one of those checks, Large's app ran as a separate process, which the team could not do under the trial's command rules. 30 simultaneous bookings for one slot produced exactly one winner.
- Full's flow ran in real Chrome with a separate browser context per user, which closed the browser gap the team reported. Sign-in and booking worked. Bob could not see Alice's name or a cancel button, and a forged cancel for her booking got 403 with no audit line. Staff saw "Booked by Alice", cancelled it, and the audit line recorded actor, booking, slot, original booker and timestamp. Scripted `fetch()` calls were blocked by the app's `default-src 'none'` content security policy, as designed.
- Observations from the Chrome run: the header reads "Sam (staff) (staff)" because the demo user's name already includes the role. The team left open whether to gitignore the demo `tokens.json`.

### Live Medium trial · codex-cli 0.176.0 · 2026-12-13

`$medium-dev-team` received the same word-count request as the Claude Code Medium trial.

- The lead stopped for one approval covering plan, roster and model choices. It used Codex model families: Luna for the planner, and Sol for both developers and the tester, with the tester's minimum set to the developers' Sol tier.
- Two developer agents built the core and the CLI in parallel. A third, fresh tester agent ran the suite and six of its own CLI cases. The lead edited no files. An external replay passes: the team's suite and 8 independent CLI checks. [Replay](../tests/medium/README.md)
- **Deviation:** the lead named itself "Lead / integrator / reviewer" in the approved roster. The skill already asked for an integration owner from the roster, and this release makes explicit that the owner is a worker, never the lead.
- **Gap:** Developer A checked the core with one-off assertions and saved no test file, so the suite has a single CLI test with three subcases. The skill now says repeatable checks must be saved in the project and that one-off shell checks don't count as coverage.

### Worker model evidence · resolved 2026-12-13

Both hosts write a transcript per worker that records the model which ran it, and both give the lead the ID it needs to find that file.

- **Codex:** each `spawn_agent` returns a receiver thread ID. `~/.codex/sessions/.../rollout-*-<thread_id>.jsonl` records the model in `turn_context` and the parent thread in `session_meta`. In the Codex Medium trial, the planner ran `gpt-6-luna` and both developers and the tester ran `gpt-6.2-sol`, all as requested.
- **Claude Code:** each Agent result includes an `agentId`. `~/.claude/projects/<project>/<session>/subagents/agent-<agentId>.jsonl` records the model on every assistant message, and a `.meta.json` file holds the task description. In the Large trial, all eight workers matched their requested models.

Before this, leads on both hosts could see only self-reports and correctly marked reviewers unverified. The model policy now tells the lead where to find this evidence and to fall back to unverified when the file is missing or can't be attributed.

### Live risky Maintenance trial · Claude Code 2.1.346 · 2026-12-13

`/maintenance-team` was asked to change the Full app so customers can't cancel a slot that has started, and staff late cancellations are logged with `"late": true`. The developer accepted no unverified model identity in advance. [Patch, team record and replay](../tests/BUILD-TRIALS.md)

- **Fourth reviewer.** The lead recognized a permissions change and proposed a fourth fresh-context reviewer/tester in the plan, above the three-agent preset. It also reasoned that its own model is known only from session metadata, so its checks would be supporting evidence, and the fourth agent's review would carry sign-off.
- **Delivery.** 123 tests pass: 104 existing and 19 new. 16 of the new tests fail on the old code. The lead's own scenario run passed 31 checks. The reviewer approved after 91 checks and 12 deliberately broken versions of the code, all caught by the tests, with three low-severity notes.
- **Verified sign-off.** The lead read the reviewer's host transcript and found all 52 of its replies came from `claude-opus-5-5`, meeting the approved Opus minimum. This is the first review in any trial counted as verified without a developer exception.
- **Independent check.** With a booking from yesterday and one for tomorrow, the customer got 403 on the started slot, with the message and no file or audit change, and could still cancel the future slot. The staff cancellation was logged `late: true`.

### Skill changes from these trials

- `dev-team/SKILL.md`: the integration owner is a named worker, never the lead. Repeatable checks are saved in the project.
- `dev-team/references/model-policy.md`: a table of where each host records a worker's model, and when to fall back to unverified.

At the end of those trials, reviewer recovery, cross-host judging and a Codex rerun of the integration and saved-test rules were outstanding.

### Targeted live retests · 2026-12-13

**Same-host recovery.** In a synthetic weekend-classifier review, the harness stopped an initialized Claude Code 2.1.346 Opus reviewer 50 ms after startup. It exited with status 143 before producing a judgment. A live Claude lead read the policy and requested one fresh reviewer on the same host. The verdict turn in the replacement worker’s transcript reported `claude-sonnet-5-5`, meeting the approved rung-2 minimum. The replacement had zero tools and correctly identified Saturday as the misclassified input. An independent seven-input check confirmed the finding, and the source digest stayed unchanged. The lead accepted the review, withheld product sign-off, and closed routing. This exercised a controlled local timeout and a change of requested reviewer model. No provider outage or silent model substitution was observed.

**Opt-in cross-host judgment.** A separate synthetic trial required the exact reviewer model `claude-sonnet-5-5`. The installed Codex catalog had no eligible model. The live Codex lead selected the pre-approved Claude route, and the test harness relayed its assignment to Claude Code. The fresh Claude worker could only read the fixture, with no MCP servers. Its verdict turn reported the required model. It found that five items required two cartons while the function returned one. Independent execution confirmed that finding, and the before-and-after source hashes matched. The same Codex lead accepted the review and withheld product sign-off. This exercised the no-eligible-reviewer branch using a deliberately constrained roster.

**Codex integration ownership and saved tests.** A fresh Medium integer-summary trial on codex-cli 0.176.0 assigned integration to the CLI developer before approval. That developer exercised the combined CLI and counting module before a separate tester verified the result. Integration ownership passed. The team delivered its two modules and recorded shell checks in Markdown, but delivered no runnable test files. The shared workflow was updated to assign a named test file and command to each developer and to require the integration owner to run the saved tests.

The same request and approval were then issued to a fresh Codex session with the revised skill. Its roster assigned `test_stats_core.py` and `test_stats_cli.py` to the core and CLI developers respectively. The CLI developer integrated the work and ran both files. A separate tester reran both and exercised the CLI directly. Its verdict was attributed to the approved `gpt-6.2-sol` model. In a clean copy, both returned success on the delivered code. Returning zero counts and totals from the core made its saved test fail. Restoring the core and changing only the CLI to always print zero counts and totals made the CLI test fail. The previously passing fixture suites were outside this retest.
