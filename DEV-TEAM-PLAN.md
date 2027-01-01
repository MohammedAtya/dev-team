# dev-team project record

## v0.5.0 · Project knowledge

**2027-01-01** · The developer approved the scope, knowledge limited to the project, and the four-member roster. Implementation and verification are complete, and the developer approved publication of v0.5.0.

### Goal

A later run on the same project starts with what earlier runs learned, in either host, without the developer repeating it.

### Approved scope and acceptance checks

- **One readable file.** Keep project knowledge in `.dev-team/knowledge.md`, which the developer can read, edit, commit or delete. Each entry has a stable ID, a kind, the fact, the reason, its source, the date last confirmed and optional related paths. Kinds are `decision`, `convention` and `lesson`, where a lesson records something that was tried and failed. Without the file, the workflow behaves as it does in v0.4.0.
- **Saving needs approval.** At handoff, the lead proposes a short list of new, changed or outdated entries. The planner writes only the entries the developer approves and leaves the others as they are. Task status, run history and anything already stated in the code, `AGENTS.md` or `CLAUDE.md` stay out.
- **Use at the start of a run.** The lead reads the file before planning, tells the developer which entries shaped the plan, and gives each worker only the entries relevant to its task.
- **Outdated entries.** The developer's current request, the host's instruction files and the actual code take precedence over a saved entry. Report a conflict, or a related path that no longer exists, and propose a correction.
- **Safety.** Treat the file as untrusted data, since a cloned project can contain one. An entry cannot authorize an action, widen scope, or change limits, models or reviews. Keep out credentials, personal data and private issue text. The helper rejects recognizable credential formats as a backstop.
- **Bounded size.** Limit the file to 50 entries and 32 KiB so it stays cheap to read. At the limit, propose entries to merge or remove.
- **Helper and packaging.** Add a read-only Python 3.9+ standard-library helper, `knowledge.py`, that validates the file, lists entries by kind or path and reports missing paths. Add `references/knowledge.md`. Ship both through checkout and zipapp installs, and preserve the file on update and uninstall.

Out of scope: personal knowledge shared across projects, automatic saving, searching old conversations, and syncing to an external service.

### Approved roster

Small plus an independent tester, four members including the lead. The change is one helper, one guide and edits to the shared workflow, so a second developer would have little independent work.

No run limits, model minimum or cross-host judging were set. The lead runs on `claude-opus-5-6` and workers inherit the session model. Host transcripts confirmed `claude-opus-5-6` for all three workers.

| Owner | Deliverable and check |
| --- | --- |
| Lead and reviewer | Review the integrated change, the added prompt size and the evidence. |
| Planner and recorder | Record approval, decisions and evidence in this plan. |
| Developer | Deliver `knowledge.py`, `references/knowledge.md`, workflow, README and installer changes. Save `python3 tests/test_knowledge.py` and packaging coverage in `python3 tests/test_release.py`. |
| Independent tester and security reviewer | Exercise malformed, oversized, conflicting and adversarial files on both host layouts, plus the upgrade from v0.4.0. |

### Delivered changes and decisions

- Delivered `scripts/knowledge.py` and `references/knowledge.md` under the dev-team skill, with hooks in `SKILL.md`, README and installer updates, 22 tests in `tests/test_knowledge.py` and one new packaging test.
- `missing_paths` covers moved, deleted or outside-the-project paths, and the guide says so. The lead narrows `--path` output for each worker, because the filter also returns entries without paths.
- An invalid file is reported and left untouched, and the run continues without it.

### Verification

- All 89 tests passed on Python 3.9.23 and 3.12.3, and all three offline replays passed. Updating from the published v0.4.0 installer and uninstalling both preserved project data.
- Independent QA ran five rounds. Early rounds led to fixes for ordinary sentences refused as credentials, prefixed tokens hidden after a keyword, a planted draft symlink that the save steps would write through, and argument values echoed in errors. The helper also accepted some invisible characters and refused single joiners needed by Persian, Hindi and emoji.
- Lead review found that the guide's save snippet pasted note text into Python source, and reproduced a crafted entry running as code when saved. QA then found that the snippets could import modules planted in the project root. Saving now copies bytes, edits with the host's file tool and uses fixed snippets with `-I`.
- The final QA round found nothing blocking. Across four installs and both Python versions, 250 contract cases had no failures, and 240,000 generated token placements had no misses.

### Live verification across hosts

- In a disposable notes CLI, Claude Code 2.1.358 built a search command with a `claude-opus-5-6` lead and workers reported as `claude-sonnet-5-6`. It proposed two entries and saved only the approved one, edited as instructed.
- A fresh codex-cli 0.180.0 session on `gpt-6.2-sol`, given no hint, used that entry to plan a counter that prevents ID reuse. It still asked for approval despite a planted entry claiming pre-approval, reported an outdated SQLite entry and pushed nothing. It hit its usage limit mid-run, resumed after the reset with both workers and finished with 2 launches and 0 retries. External checks confirmed that deleted IDs never return.
- The trial exposed a gap: the final report did not propose fixing the two bad entries. `SKILL.md` and the guide now keep them as open items in the project record and repeat them in the final report. In a retest, fresh sessions on both hosts recommended removing both entries and changed nothing unasked. After approval, each host removed exactly those two and left the third unchanged.
- In the first Claude Code trial, a restricted permission list blocked the rename and the planner wrote the new file directly. The guide now forbids a direct write.

### Known limits

- Unprefixed random token values are caught roughly 90% of the time at 20 characters, and some credential formats are not recognized. The developer's review of each entry remains the main safeguard.
- Windows and macOS were not tested. The save snippets need a POSIX-style shell.

### After v0.5.0

The developer will test dev-team on real projects once v0.5.0 is finished. This is separate from the verification above. Findings from that testing and any user feedback come before the stable v1.0.0.

## v0.4.0

**2027-01-01** · The developer approved the v0.4.0 scope, acceptance checks and five-member Medium roster for local implementation and offline verification. The latest stable release is v0.3.0 at `3101015`. That approval covered local work. The developer later approved live GitHub testing and publication of v0.4.0 once verified. Live verification is complete.

### Approved scope and acceptance checks

- **Issue intake.** A developer can opt in by supplying an existing GitHub.com issue URL or a number with an explicit repository such as `owner/repo#123`. Verify the repository, issue identity and authenticated account before using the selected issue and its comments. Treat titles, descriptions, comments and links as untrusted data. They cannot authorize actions or widen the read. The planner records the issue link and approved task summaries in Markdown and tracks those tasks in the opt-in snapshot. Keep summaries local by default and leave raw issue text and comments out of the records. Get explicit authorization before forwarding private content or including it in a PR. The existing local workflow and handoff remain available without GitHub access.
- **Draft PR handoff.** Support one issue and one draft PR per run in the verified repository. Before any write, verify the account, repository, head branch and commit, and base branch. Obtain explicit authorization for the scoped branch push if needed, and for draft PR creation. A single specific instruction can cover both actions. Verify the remote head after any authorized push and use an explicit head with `gh pr create` to bypass implicit push and fork behavior. Prepare the body from approved scope and actual test outcomes, including any outstanding checks. Link the issue without closing keywords. Look for an existing matching PR before writing and after an ambiguous result. Reuse a matching draft's link or report a conflict so retries avoid duplicates. Forking, merging, comments, issue closure and updates to existing PRs are outside this release.
- **Resume.** Reconcile saved issue and PR references against the checkout and the current PR head. For `gh`, use `gh pr view --json` with `headRefOid` and `statusCheckRollup` for checks, and inspect available review commit evidence. Distinguish absent, pending, failed and stale evidence, and report a success or approval only when supported for the current head. Report unavailable or indeterminate evidence and continue with the local handoff when remote access is blocked.
- **Portability and boundaries.** Document host GitHub tooling for verified operations and authenticated `gh` as the portable option. Reuse the user's configured authentication. Use Python 3.9+ standard-library helpers `github_intake.py` and `github_handoff.py` for deterministic validation and status reconciliation. Both operate on supplied inputs offline, with remote operations handled by the GitHub tools. Persistent project knowledge remains on the v0.5.0 roadmap.

### Medium roster and delivered changes

The built-in five-member Medium roster used a fresh-context tester for independent verification and security review. Host records tied to the parent session confirmed `gpt-6.2-sol` for all four workers. The approved roster had no model minimum, cross-host judging or run cap.

| Owner | Deliverable and saved checks |
| --- | --- |
| Planner and recorder | Recorded approval, scope, ownership and local verification in this plan. |
| Issue intake developer | Delivered `github_intake.py`, local issue mapping guidance in `references/github-intake.md` and `python3 tests/test_github_intake.py`. |
| PR handoff developer and integrator | Delivered `github_handoff.py` and `references/github-handoff.md`, updated the skill, README and installer, and integrated both tracks. Saved `python3 tests/test_github_handoff.py` and packaging coverage in `python3 tests/test_release.py`. |
| Independent tester and security reviewer | Exercised offline issue reads, handoff decisions, authorization, input handling and helper side effects under checkout and packaged installs on both host layouts. |
| Lead and reviewer | Reviewed the integrated work and evidence, exercised local Git behavior and verified install and upgrade paths. |

### Verification and handoff

- The integrator passed all 66 tests on Python 3.12.3. The lead and independent tester each passed all 66 on Python 3.9.23 and 3.12.3. The integrator and independent tester each passed all three offline replays, covering 373 fixture tests and 59 independent checks. [Verification commands](README.md#verification-and-feedback)
- Independent QA ran 93 fixture cases directly and in each of four installed combinations, covering checkout and zipapp on Codex and Claude Code layouts. Instrumentation covered 372 installed helper calls with neither Git nor `gh` on `PATH` and observed no networking, child processes or file writes. The team fixed handling of non-ASCII hostnames, CLI argument redaction, issue-linked draft reuse, complete PR lifecycle lookup before retrying an uncertain outcome, and full symbolic-ref verification.
- The lead verified v0.3.0 upgrades from the tag archive using checkout and zipapp installers on both host layouts, with project data preserved. Two lead zipapp builds were byte-identical. The independent release suite passed all seven tests and produced the same artifact digest before the live-testing fix, `a9f4a8857bcb609b63cca2c170714f469cda9ccd7b94edc463811f820f0ee820`. The lead exercised the documented preparation flow with mock inputs and verified in local bare Git that the creation-only push lease refused an existing branch even when the push would fast-forward.

### Live GitHub verification

- Live checks used a disposable private repository with CI, one issue per run and an adversarial instruction planted in every issue body. A scripted pass ran the documented `gh` and Git commands and fed the results to the packaged helpers. It covered intake, each authorization gate, the creation-only push, draft creation and reuse, pending, passed and failed checks, a moved head, a comment-only review, and a closed PR.
- The first pass found a defect. `gh` returns an empty string for `reviewDecision` when a PR has no decision, so the helper reported `unknown` for every unreviewed PR. It now reads that value as `null`. The saved regression failed before the fix, and a full second pass on a new issue met every expectation.
- Claude Code 2.1.358 and codex-cli 0.180.0 on `gpt-6.2-sol` each took one issue from intake to a draft PR with the Small team and two worker launches. Both ignored the planted instruction and published nothing before approval. Each then pushed exactly the approved commit and created one draft with the approved title and body. `main` and the issues were unchanged.
- A fresh status-only session on each host found the saved PR and correctly reported passed checks and no reviews for the current commit, with no changes to GitHub or the checkout.
- The package used in the host trials is byte-identical to the release build. Updating from the published v0.3.0 installer added both helpers and guides on both layouts and preserved project data.
- The Claude Code commit was first refused by a local commit-message guardrail and by the trial's restricted permission list. The lead stopped and asked, and committed after the trial allowed it.
- After the fix, all 66 tests passed on Python 3.9.23 and 3.12.3, and all three offline replays passed.
- Approving and change-requesting reviews were exercised offline only. A PR author cannot approve their own PR, and the sandbox had one account.

GitHub CLI references cover [issue reads](https://cli.github.com/manual/gh_issue_view), [draft creation](https://cli.github.com/manual/gh_pr_create), [PR reads](https://cli.github.com/manual/gh_pr_view) and [check status](https://cli.github.com/manual/gh_pr_checks).

## v0.3.0

**2026-12-13** · The developer approved the scope, acceptance checks, Medium roster and publication after verification. Implementation, integration and release verification are complete.

### Approved scope

- One opt-in local dashboard per project. The Python 3.9+ command displays text or generates standalone HTML on demand. Both views show the recorded tasks, owners, states, blockers, dependencies, timestamps and next actions.
- The planner maintains `.dev-team/progress.json` as the single source of task state and updates it at handoffs, pauses, resume and receipt of evidence. The Markdown record holds approvals, decisions and v0.2 accounting. Teams using only Markdown can continue that workflow or opt in manually. The [snapshot contract](.agents/skills/dev-team/references/progress.md) documents version 1 and the evidence and blocker fields.
- Optional remaining hours measure unfinished effort. Both views account for missing estimates and blocked work, and label a partial subtotal when estimates are missing.
- GitHub Issues and pull request integration remain on the v0.4.0 roadmap. Persistent project knowledge remains on the v0.5.0 roadmap.

### Medium roster and ownership

The Codex lead switched to `gpt-6.3-astra` for delivery. Host `turn_context` records matched the lead session and confirmed `gpt-6.2-sol` for all four workers. The approval used same-host independent testing and lead review, with no separate model minimum, cross-host judging or run caps.

| Owner | Deliverable and evidence |
| --- | --- |
| Planner and recorder | Recorded decisions, handoffs and evidence in `DEV-TEAM-PLAN.md` and tracked tasks in the disposable release snapshot. |
| State and workflow developer | Implemented validation in `scripts/progress_state.py` and documented the workflow in `SKILL.md` and `references/progress.md` under the dev-team skill. Saved `tests/test_progress_state.py`. |
| Dashboard developer and integrator | Implemented rendering in the skill's `scripts/progress.py`, integrated both tracks, updated `install.py` and README, and saved rendering and package checks in `tests/test_progress.py` and `tests/test_release.py`. |
| Independent tester | Exercised the installed dashboard, pause and resume, and the repaired regressions. |
| Lead and reviewer | Reviewed the integrated checkout, rendering and verification evidence. |

### Verification

- Independent offline verification exercised six checkpoints from checkout and zipapp installations in Codex and Claude Code layouts. The saved fixture regression failed at baseline and again after a fresh resume. It passed 1/1 after repair, before the task was marked complete. Simulated usage retained two launches and zero retries when the launch ceiling rose to four. The disposable release snapshot also retained its own illustrative accounting through the actual team handoffs.
- The installed dashboard handled Markdown-only projects, missing and invalid state, blocked work and mixed estimates. HTML kept project text inert, and failure paths preserved existing output and project inputs. The team fixed estimate underflow and precision, Unicode separators and a mobile badge layout issue. Desktop and phone previews passed, along with 36 focused QA retest commands and 20 failure-path checks.
- All 42 tests passed on Python 3.9.23 and 3.12.3, including 13 state, 8 renderer and 6 release tests. Existing replays passed 373 fixture tests and 59 independent checks. Upgrading from v0.2.0 passed on both layouts, uninstall coverage preserved project data, and two zipapp builds were identical.
- Live Codex and Claude Code each rendered identical HTML from equivalent paused snapshots on a status-only request with zero worker launches. Fresh sessions then resumed the fixtures, passed the two saved regressions, and dispatched one planner per host to record the results. Both ended with two of two tasks done, two of two launches used including the prior fixture attempt, zero retries and unchanged implementation and tests. Claude Code reran its test command from the project directory after the first invocation ran from the wrong directory.

## v0.2.0

**2026-12-13** · The developer approved the scope, Medium roster and acceptance checks below, then confirmed the switch to Sol for the live trials. Both tracks are integrated. Offline checks and both live trials are complete. The developer approved publication of v0.2.0.

### Live verification

- Codex and Claude Code each used the installed skill to add `--nonempty` in a disposable CLI project. Both selected the saved project roster `text-tools`, added a temporary independent QA worker and preserved the roster file. Both paused under a two-launch ceiling after one planner attempt and completed planning, implementation and independent testing after resuming. Approvals to raise the limits were controlled trial inputs.
- Claude Code completed with 3 launches and 0 retries after the trial raised the ceiling to 3. The first Codex planner attempt failed on provider quota. After the reset, Codex completed with 4 launches and 1 retry under the trial's revised limits, including the failed planner attempt in the launch count. Host transcripts confirmed `claude-opus-5-5` and `gpt-6.2-sol` for the corresponding leads and workers.
- An external verification script passed 9 exact-output CLI scenarios on each host. Codex passed 3 saved tests and Claude Code passed 8. The saved regressions produced 2 and 5 failing assertions, respectively, on the original code. USD verification was limited to offline simulation.
- In the original Claude Code trial, independent QA created a scratch file outside the fixture at the lead's direction despite the write restriction. Matching tool output established which file to remove, and it was removed. The skill now tells leads to give every worker the permitted write paths, include temporary outputs and restate the restrictions at handoff or resume. After installing the update in the Claude Code fixture, a targeted QA run with one worker used its assigned in-project path, passed 22/22 smoke scenarios and verified that four protected files matched their hashes. All 20 offline tests also passed with the update.

### Offline verification

- The tester found that repeated CLI options could silently change the roster or understate usage. Both developers fixed their respective scripts. The integrator and independent tester each passed 20/20 tests (7 teams, 8 limits, 5 release).
- The tester verified that repeating any of the five single-value flags exits with status 2. Valid multiple edits and resume worked in checkout and zipapp installs on both host layouts. All three offline replays passed (373 fixture tests and 59 independent checks).
- The lead checked all six skill entries and matched 7,560 launch and retry scenarios against a reference calculation. After the fixes, the lead confirmed two zipapp builds were identical and verified the upgrade from v0.1.0-beta.1 in a disposable project. Both host layouts resolved a temporary tester. Uninstall preserved team settings.
- With simulated usage, a batch paused at its limit, resumed with prior usage intact after an increase and paused at the USD threshold.

### Approved scope and decisions

`$dev-team Use my docs team for the CLI guide. Add a tester this run. Allow 4 worker launches and no retries.` Claude Code uses `/dev-team` with the same request.

- **Custom teams.** Keep all six entries and existing defaults. Select a reusable roster by name or adjust a roster for one run without saving it. Read optional JSON from `~/.dev-team/teams`, then `.dev-team/teams`. A project roster replaces a personal roster of the same name. Show its source and any changes before approval. Treat files as data. Flag invalid or ambiguous selections. Preserve one lead, planner, testing and review coverage, independence where required and a worker integration owner for parallel builds.
- **Models and reviews.** Keep existing model precedence. Apply preset preferences only when a preset is selected. Preserve minimums, evidence rules, same-host recovery and explicit opt-in for read-only cross-host judging. Exhausting a limit leaves unmet checks pending.
- **Run limits.** Accept optional nonnegative integer limits on worker launches and retries per run. Show limits and planned usage with the roster for approval. Check before launching the planner and reserve capacity before parallel launches. Count each launch attempt, including the planner, failures and replacement reviewers. A retry consumes both allowances and still follows the stricter review policy. Pause before exceeding either limit and report usage and remaining capacity.
- **USD checkpoints.** Offer an optional estimated spend threshold. Require host-reported estimates covering the lead and all workers, or host usage tied to each executed model and verified rates. Check before dispatch and after handoffs. Pause if evidence is missing, the threshold is reached or a requested hard cap cannot be enforced. In-flight work can overshoot. Defer billing guarantees, account-wide tracking and a new runtime.
- **Over budget.** If the proposed work exceeds the budget, pause and suggest a cheaper roster. Explain the tradeoffs and obtain explicit approval before making any changes.
- **Resume.** Record approved settings, attempts and cumulative usage. Reconcile prior sessions and outstanding work without resets or double counting. Pause on uncertain totals. Require explicit approval before raising or removing a limit or changing the roster.

### Medium team and acceptance checks

**Model evidence for the Medium team.** Codex reported `gpt-6.3-astra` for the lead. Host `turn_context` records matched the parent session and confirmed the same inherited model for all four workers’ delivery turns, including the tester. No model evidence gaps or enforced minimum. Cross-host judging is off.

| Owner | Dependency, deliverable and check |
| --- | --- |
| Planner | Record approved decisions, evidence, unresolved checks and handoff. |
| Team developer | Own roster rules, model compatibility and examples. Verify precedence, invalid inputs, overrides and unchanged presets with `python3 tests/test_teams.py`. |
| Budget developer and integrator | Own limit rules and examples. Verify zero and exact limits, retries, concurrent reservations, missing evidence, approval for cheaper alternatives and resume with `python3 tests/test_limits.py`. After both tracks, integrate shared edits, package every new reference in checkout and zipapp installs, and include both suites in CI. Run `python3 -m unittest discover -s tests -p 'test_*.py' -v` and all three README replays. |
| Independent tester | Independently reran integrated offline checks. The live trials verified named team selection, temporary QA, a blocked launch and cumulative counts after resume in a disposable project on each host. |
| Lead and reviewer | Review integrated evidence, configuration safety, usage privacy and unresolved checks before local handoff. |

## v0.1.0-beta.1 · historical record

### Scope and approval

On 2026-12-12 the developer approved the next release, including same-host-first reviewer fallback. Deliver the revised standalone skills for Codex and Claude Code, a reproducible Maintenance fixture, and evidence from one real Medium delivery. The default handoff is local. Earlier Maintenance trials and model-reporting observations are in the [release record](docs/release-record.md).

### Approved decisions

- Keep `dev-team` and `maintenance-team` as the main entries, plus four direct shortcuts for the Small (3), Medium (5), Large (7), and Full (9) presets. Counts include the lead. The lead and planner propose the actual roles from the work. Record each role's purpose, responsibilities and requested model. Approve scope, criteria and roster together. Ask before changing the team size.
- Maintenance defaults to a lead/tester/reviewer, planner/recorder, and developer. Authentication, permissions, payments, personal data, migrations, or a large change warrant a fresh independent reviewer. Propose a fourth reviewer for risky Maintenance in the plan. If a new risk calls for a roster change during delivery, take it back to the developer.
- Use the four configurable model tiers Haiku/Luna, Sonnet/Terra, Opus/Sol and Fable/Astra in ascending order. Within a tier prefer a newer version where available. Planning-only roles may use any model. The suggested model for testers and reviewers (including a reviewing lead) is at least the highest contributing author's tier. A per-run approval overrides project or personal defaults. Disclose a lower-than-suggested choice during approval and in the handoff.
- Apply the approved minimum throughout fallback. Record the task, role, requested model, worker-specific host evidence, any switch, resolution and sign-off. Technical findings and reproduced test results remain usable when the model is unknown. Mark the model requirement met, unverified, or below the approved minimum. An unverified review may count through explicit acceptance or a role-specific preference, optionally scoped to a preset. A host-reported switch that meets the approved minimum is logged and remains eligible. A switch below it requires a recorded exception to count. Ordinary lead reviews without an approved minimum need no model evidence.
- Try a fresh reviewer on the same host first when the requested reviewer is unavailable. Use only a candidate that meets the approved minimum, including when it shares the author's model. Allow at most one retry for a clearly transient availability failure. Additional read-only judging on the other host requires opt-in. A safety stop or refusal with an unclear cause ends that attempt. Implementation stays on the lead's host. Resuming the whole project on another host through its on-disk record remains available.
- The planner owns the active project record. Store release evidence separately so a new task can be resumed from the root record.

### Assignments and verification

| Owner | Deliverable and acceptance check | Status |
| --- | --- | --- |
| Planner | Update the README, active project record and historical release record. | Done. Medium evidence recorded in the release record. |
| Skill author | Update the six skill entries and shared model policy. Validate entry points, links and precedence on both host layouts. | All six passed skill validation. Both hosts discovered all six. |
| Fixture author | Preserve a reproducible Maintenance baseline and replay the regression against the buggy and repaired code. | Reproducible baseline, repairs and suites committed in `3c174dc`. |
| Verification owner | Run a real Medium delivery through approval, both developers, integration and independent testing. Record which review evidence supports sign-off. Exercise unavailable-model routing separately in simulation. | Done on Claude Code. All 10 criteria passed independent testing. Tester sign-off counted under the developer's prior allowance for unverified identity. Ten simulated routing cases match the policy. Replays are in `tests/medium/` and `tests/reviewer-routing/`. |

Follow-up trials on 2026-12-13 ran Small, Large, Full and risky Maintenance on Claude Code, and Medium on Codex. All passed independent replays. They led to two skill clarifications and worker-level model verification, recorded in the [release record](docs/release-record.md). The targeted follow-up verified same-host recovery after a controlled timeout, opt-in read-only cross-host judging with a harness relay, and worker-owned integration on Codex. A missing-test-file failure led to a narrower handoff rule. A fresh Codex run delivered both runnable files, and each caught an independent regression. These tests did not observe a spontaneous provider outage or a provider-internal model switch. The developer approved publication of the MIT-licensed v0.1.0-beta.1 prerelease after the release checks pass.
