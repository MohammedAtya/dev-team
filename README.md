<img src="assets/icon.svg" width="64" height="64" alt="">

# dev-team

Run a development team from Codex or Claude Code. Describe an idea, agree on a plan with the lead, and get working changes in your local checkout with a review and the results of the team's checks. Use it for a new project, a feature in an existing repository, or follow-up maintenance.

## Choose a team

Every count includes the lead. Use `dev-team` to get a recommendation, `maintenance-team` for a focused change, or a size shortcut to select a preset. The plan names each role, its model and what it contributes. You approve the roster and the work together.

| Team | Default agents | Roles | Codex | Claude Code |
| --- | ---: | --- | --- | --- |
| Recommend | — | The lead proposes a roster during planning | `$dev-team` | `/dev-team` |
| Small | 3 | Lead who tests and reviews, planner, developer | `$small-dev-team` | `/small-dev-team` |
| Medium | 5 | Lead who reviews, planner, two developers, tester | `$medium-dev-team` | `/medium-dev-team` |
| Large | 7 | Medium team plus a designer and a code reviewer | `$large-dev-team` | `/large-dev-team` |
| Full | 9 | Large team plus a security reviewer and an integration engineer | `$full-dev-team` | `/full-dev-team` |
| Maintenance | 3 | Lead who tests and reviews, planner, developer | `$maintenance-team` | `/maintenance-team` |

For example, type `$medium-dev-team Build a booking app for two meeting rooms` in Codex. For an existing app in Claude Code, try `/maintenance-team Fix cancelled bookings that still appear on the calendar`. Maintenance works with projects built by any team.

## From plan to handoff

The lead inspects the checkout and discusses the scope with you. The planner drafts acceptance criteria, the roster and any review requirements. After your approval the team builds, integrates, checks the user flow, and repairs findings. Small and Maintenance assign final testing to the lead. Medium and larger teams use a separate tester. The host needs to support agent delegation. Team members can take turns as slots become available.

Maintenance normally uses three agents. A display change to a booking can stay with the usual team. A change to who may cancel that booking needs independent review. For authentication, permissions, payments, personal data, migrations or a large change, the plan identifies a fresh reviewer. Risky Maintenance proposes a fourth agent for your approval. A newly discovered need to change the roster comes back to you.

### Reviewer models and evidence

The team suggests reviewer models using the highest contributing author's model tier. You can choose a different minimum when you approve the plan. The handoff shows technical results and whether the host identified the model used by that reviewer. If the identity is unverified, the checks still describe what passed. Counting that review toward an approved model requirement needs your recorded acceptance or a scoped preference you already set. If the host switches models and the reported model still meets your approved minimum, the team records the switch and can accept the review. A result below the minimum needs an explicit exception to count.

For standing preferences, use a JSON object in `~/.dev-team/models` or the project’s `.dev-team/models`. Set a role preference in `roles`, or narrow it to a run type such as `presets.medium.roles.tester`. Project settings override personal settings, and the approved plan has the final say. [Model policy and configuration example](.agents/skills/dev-team/references/model-policy.md)

When a reviewer is unavailable, the lead first tries a fresh reviewer meeting your minimum on the same host. You can opt into a read-only reviewer on the other host. A safety stop or refusal with an unclear cause ends the attempt.

To resume the whole project in another session or host, open the same checkout and invoke `dev-team` with “resume the approved plan.” The planner keeps decisions, task status and evidence in the project record, normally `DEV-TEAM-PLAN.md`. The default handoff is local. Include a pull request in your request if you want one. See the [release record](docs/release-record.md) for the workflows exercised in this repository.

## Installation

In this repository, Codex discovers the skill folders in `.agents/skills/`. Claude Code uses the matching entries in `.claude/skills/`, which link to the same files. Open the host in the repository and choose the command for your team. [Codex skill discovery](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills) · [Claude Code skill discovery](https://code.claude.com/docs/en/skills#choose-where-skills-load)

For another checkout or a personal install, copy the six directories from this repository's `.agents/skills/` into the skills directory for your host. Keep the directories together so the five team entries can load the shared workflow.

| Scope | Codex destination | Claude Code destination |
| --- | --- | --- |
| One project | `.agents/skills/` under the target project root | `.claude/skills/` under the target project root |
| All your projects | `~/.agents/skills/` | `~/.claude/skills/` |

For example, run this from the root of this repository to install for your personal Codex sessions. Set `destination` to the Claude Code directory for a Claude install. The check protects any skills you already have with the same names.

```sh
(
  set -eu
  destination="$HOME/.agents/skills"
  set -- dev-team small-dev-team medium-dev-team large-dev-team full-dev-team maintenance-team
  mkdir -p "$destination"
  for name do
    if [ -e "$destination/$name" ] || [ -L "$destination/$name" ]; then
      echo "Skill already exists at $destination/$name" >&2
      exit 1
    fi
  done
  for name do
    cp -R ".agents/skills/$name" "$destination/$name"
  done
)
```

Open a new session in your target project and select the team by name. Codex also provides a `/skills` picker. [Codex invocation](https://learn.chatgpt.com/docs/build-skills#how-chatgpt-and-codex-use-skills) · [Claude Code invocation](https://code.claude.com/docs/en/skills)
