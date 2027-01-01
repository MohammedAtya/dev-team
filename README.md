<img src="assets/icon.svg" width="64" height="64" alt="">

# dev-team

Plan, build, test, and review a change with a team of agents in **Codex or Claude Code**. Pick a team or let the lead recommend one. You approve a single plan that names the roles, models, and acceptance criteria. The team hands back local changes and the evidence behind its review.

## Quick start

1. Download [dev-team.pyz](https://github.com/MohammedAtya/dev-team/releases/download/v0.5.0/dev-team.pyz) from the [v0.5.0 release](https://github.com/MohammedAtya/dev-team/releases/tag/v0.5.0). You need Python 3.9+ for installation and a host session with agent delegation enabled.
2. From the download directory, install the six skills for both hosts. Replace `both` with `codex` or `claude` for just one.

   ```sh
   python3 dev-team.pyz both
   ```

3. Open a fresh session in your project and send one of these prompts.

   **Codex**
   ```text
   $dev-team Add search to my notes CLI. Search should ignore case and preserve note IDs.
   ```

   **Claude Code**
   ```text
   /maintenance-team Fix the crash when I try to delete a note with a very long ID.
   ```

To upgrade an existing managed installation, download the new installer and add `--update`. If you cloned the repository, run `python3 install.py both` from the checkout. You can also open this checkout directly to try the skills. The Claude Code entries here use relative symlinks to the Codex skills.

## See a team at work

A sample session based on the [Small team trial](tests/small/team-record.md) shows what you decide and what the team handles.

> **You** — `/small-dev-team Add search and delete to my notes app.`
>
> **Lead** — Search will ignore case. If someone deletes a note, should the remaining IDs stay the same?
>
> **You** — Yes. Keep the IDs stable.
>
> **Lead** — The planner will track the decisions. One developer will add both commands and save regression tests. I'll check the CLI and review the changes. Do you approve the plan?
>
> **You** — Approved.
>
> **Lead** — I found a crash when deleting a 5,000-digit ID. The developer fixed it and saved a regression test. All 14 tests passed. The changes are ready for your review.

## Choose a team

Every count includes the lead. Size commands select a starting roster. The lead asks before changing it.

| Team | Default agents | Roles | Codex | Claude Code |
| --- | ---: | --- | --- | --- |
| Recommend | — | The lead proposes a roster during planning | `$dev-team` | `/dev-team` |
| Small | 3 | Lead who tests and reviews, planner, developer | `$small-dev-team` | `/small-dev-team` |
| Medium | 5 | Lead who reviews, planner, two developers, tester | `$medium-dev-team` | `/medium-dev-team` |
| Large | 7 | Medium team plus a designer and a code reviewer | `$large-dev-team` | `/large-dev-team` |
| Full | 9 | Large team plus a security reviewer and an integration engineer | `$full-dev-team` | `/full-dev-team` |
| Maintenance | 3 | Lead who tests and reviews, planner, developer | `$maintenance-team` | `/maintenance-team` |

### Save a team and set limits

Save a JSON object in `~/.dev-team/teams` for personal use or `.dev-team/teams` in a project. A project team replaces a personal team of the same name. Each entry maps specialist names to roles. The lead and planner join automatically.

```json
{"docs": {"writer": "developer"}}
```

```text
$dev-team Use my docs team for the CLI guide. Add a tester this run. Allow 4 worker launches and no retries.
```

In Claude Code, start with `/dev-team`. This request plans three worker launches for the planner, writer and tester. The fourth slot remains available for a new assignment. A failed start still counts. A retry needs both a launch slot and a retry slot. The temporary tester leaves your saved team unchanged.

Limits are optional. When work exceeds one, the lead pauses and proposes a cheaper team or smaller scope for your approval. Resume keeps the approved roster and cumulative usage. You can also request an estimated USD threshold. The lead pauses if the host lacks sufficient cost evidence or the estimate reaches the threshold. Work already in progress can overshoot. A guaranteed cap requires host enforcement. See [named teams](.agents/skills/dev-team/references/teams.md) and [run limits](.agents/skills/dev-team/references/limits.md) for the Python 3.9+ helpers and counting rules.

### Time and usage

Each worker uses your host account. Larger teams can spend more tokens on coordination and review, and dependent tasks may wait for other agents. Pick Small or Maintenance if one developer can deliver the change. Medium adds independent testing and a second developer. Choose Large or Full when design, integration, or security needs a dedicated owner. The [trial record](docs/release-record.md) includes examples of measured usage. Actual cost varies by model, host, and task.

A permission change, payment flow, migration, authentication change, personal data, or a large diff calls for independent review. For example, a three-person Maintenance team will propose a fourth reviewer for a change to who can cancel a booking. You can adjust the roster and model choices before approving it.

### Reviewer models and evidence

The team suggests reviewer models using the highest contributing author's model tier. You can choose a different minimum when you approve the plan. The handoff shows technical results and whether the host identified the model used by that reviewer. If the identity is unverified, the checks still describe what passed. Counting that review toward an approved model requirement needs your recorded acceptance or a scoped preference you already set. If the host switches models and the reported model still meets your approved minimum, the team records the switch and can accept the review. A result below the minimum needs an explicit exception to count.

For standing preferences, use a JSON object in `~/.dev-team/models` or the project’s `.dev-team/models`. Set a role preference in `roles`, or narrow it to a run type such as `presets.medium.roles.tester`. Project settings override personal settings, and the approved plan has the final say. [Model policy and configuration example](.agents/skills/dev-team/references/model-policy.md)

When a reviewer is unavailable, the lead first tries a fresh reviewer meeting your minimum on the same host. You can opt into a read-only reviewer on the other host. A safety stop or refusal with an unclear cause ends the attempt.

To resume the whole project in another session or host, open the same checkout and invoke `dev-team` with “resume the approved plan.” The planner keeps decisions, task status and evidence in the project record, normally `DEV-TEAM-PLAN.md`. See the [release record](docs/release-record.md) for the workflows exercised in this repository.

### Work from a GitHub issue

To opt in, give the team a GitHub.com issue URL or a reference such as `owner/repo#123`. The lead verifies the repository and signed-in account before using the issue, then plans from your approved task summaries. If you request a draft pull request, the lead verifies the feature branch, commit and base in the same repository. You authorize the draft and any needed branch push. On resume, the lead reconciles the saved PR and reports checks and reviews for its current head. The local handoff is always available. [Issue intake](.agents/skills/dev-team/references/github-intake.md) · [Draft handoff and resume](.agents/skills/dev-team/references/github-handoff.md)

### View project progress

Ask your team to enable the dashboard for a project, or record the current approved tasks in `.dev-team/progress.json` with the [snapshot guide](.agents/skills/dev-team/references/progress.md). The planner updates the snapshot after handoffs, pauses, resume checks and test results. Approvals, detailed evidence and run-limit accounting stay in `DEV-TEAM-PLAN.md`. A project can keep using its Markdown record without enabling the dashboard.

Run from the checkout with Python 3.9+. Omit `--project` when the working directory is the project.

```sh
python3 -B .agents/skills/dev-team/scripts/progress.py --project /path/to/project
python3 -B .agents/skills/dev-team/scripts/progress.py --project /path/to/project --html dashboard.html
```

With a personal installation, use the same commands with `~/.agents/skills/dev-team/scripts/progress.py` for Codex or `~/.claude/skills/dev-team/scripts/progress.py` for Claude Code. For a project installation, use the corresponding path under the project root.

Open the generated file in a browser. A relative output path uses your working directory. Use a new file path or rerun with a previous dashboard path to refresh it. The dashboard runs offline and shows the recorded update time and next actions. If some unfinished tasks lack effort estimates, any hours shown are a partial subtotal. The report shows the missing estimates and the blocked share.

### Remember project decisions

Your team can keep lasting decisions, conventions and failed approaches in `.dev-team/knowledge.md`, so the next run in Codex or Claude Code starts with them. At handoff the lead may propose a few entries, and only the ones you approve are saved. You can also ask for one.

```text
$dev-team Add CSV export to my notes CLI. Remember for later runs that note IDs must stay stable because other tools link to them.
```

In Claude Code, start with `/dev-team`. On the next run, the lead tells you which entries shaped the plan. Your current request, instruction files and the code always take precedence over a saved entry, and the lead points out entries that look outdated. Saved entries never approve an action or change your limits, models or reviews.

The file is plain Markdown that you can edit or delete. If your repository tracks it, others can read it, so keep credentials and private details out. Updating or uninstalling dev-team leaves it in place. See the [project knowledge guide](.agents/skills/dev-team/references/knowledge.md) for the format and the command that checks it.

## Install, update, or remove

The installer uses the bundled files and Python’s standard library. Run it from the directory containing your download. On Windows, use `py -3` in place of `python3`.

| Goal | Command |
| --- | --- |
| Install for your Codex account | `python3 dev-team.pyz codex` |
| Install for your Claude Code account | `python3 dev-team.pyz claude` |
| Install in one existing project | `python3 dev-team.pyz both --project /path/to/project` |
| Update from a newly downloaded release | `python3 dev-team.pyz both --update` |
| Uninstall | `python3 dev-team.pyz both --uninstall` |

Use the same host selection and project path for updates and removal. Keep the installer or download it again. It checks for conflicting skills and local edits before replacing files. If you previously copied skills by hand, move those copies aside before installing. Keep personal model preferences in the configuration file so updates can replace the skill instructions.

| Host | Personal skills | Project skills |
| --- | --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) | `~/.agents/skills/` | `.agents/skills/` |
| [Claude Code](https://code.claude.com/docs/en/skills#choose-where-skills-load) | `~/.claude/skills/` | `.claude/skills/` |

## Verification and feedback

GitHub Actions checks all six entries, local links, installation, rollback, and saved trial projects. Run the same checks locally with Python 3.12 and Git. The replays use local fixtures and loopback HTTP. They consume no model credits.

```sh
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 tests/maintenance/replay.py
python3 tests/medium/replay.py
python3 tests/replay_builds.py
```

[Report a bug](https://github.com/MohammedAtya/dev-team/issues) · [Report a security concern privately](SECURITY.md) · [MIT license](LICENSE)
