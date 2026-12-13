# Optional run limits

Use these rules when the developer supplies limits or resumes a limited run. An omitted limit is unrestricted. Zero is binding. Only the developer may approve increases, removal, or a change of roster or models. A config file or an agent's recommendation cannot grant approval.

## Before the first launch

Read the request and any existing record before delegating, including to the planner. Confirm ambiguous units. For a new run set `launches` and `retries` to zero. Add the requested nonnegative integer ceilings `max_launches` and `max_retries`, and any estimated dollar threshold `max_usd` as a decimal string. A new limit on an existing run requires reconstructing prior usage. Pause on uncertain totals.

Estimate minimum new worker launches from the proposed roster and outstanding tasks, counting the planner. Show usage, remaining capacity, and planned assignments with the roster. If work would exceed a limit, pause and suggest a cheaper viable team or narrower scope with the tradeoff. For example, combine two development tracks under one developer or propose a cheaper eligible model. Preserve required independent checks and model minimums. Wait for approval before applying changes. If nothing fits, state the shortfall and what remains.

## Count attempts

- A launch is one attempted new worker, including planning, failed starts, fresh replacements, and other-host reviewers. The current lead and messages to an existing worker consume no new launch. A planner newly launched after resume counts again.
- A retry is a new attempt to replace a failed, unavailable or below-minimum worker on the same assignment. It consumes one launch **and** one retry, even across hosts. A first independent review or a retest after code changes is a new task. A new worker for that task consumes one launch. The [model policy](model-policy.md) also applies, including its stricter stop and retry rules.
- The lead alone schedules workers. Reserve the entire proposed parallel batch once before sending work. Never let two dispatchers spend the same remaining slots. Log task IDs and pending reservations with the checkpoint. Count a dispatched attempt even if it fails. Release a reserved slot only with evidence that dispatch never occurred. Wait and reconcile if its status is unknown.

## Use the calculator

Resolve [scripts/limits.py](../scripts/limits.py) relative to this skill. Run with Python 3.9+ in the installed skill directory or use the absolute script path. Feed only the checkpoint object on stdin. For example, after the planner has used one launch, reserve two more:

```sh
python3 -B scripts/limits.py --launches 2 <<'JSON'
{"launches":1,"retries":0,"max_launches":4,"max_retries":1}
JSON
```

The returned `checkpoint` includes the reservation. Here it records three launches, with one launch and one retry remaining. For one replacement use `--launches 1 --retries 1`. For a handoff check, omit both flags. Exit 0 allows the batch within these limits, subject to the approved plan. Exit 1 pauses without spending launch capacity. Exit 2 signals invalid input. Pause on errors. The calculator reads no external state and launches no workers.

## Estimated USD

Before dispatch, after handoffs and on resume, pass a fresh whole-run estimate via `--spent-usd 3.75` whenever `max_usd` is set. Use host-reported costs covering the lead and all workers or calculate from attributable usage and verified rates. Include prior sessions, failed work and other hosts. Add only disjoint usage. For example, a cumulative host total already including workers must be counted once. Record the evidence source and last total, excluding sensitive details. Never count an unknown amount as zero.

Pause at or above the threshold, when costs are missing or stale, or when cumulative usage decreases. Report `remaining.usd` only for a verified current estimate. When absent, report remaining spend as unknown and distinguish the historical total. In-flight work may overshoot. These checkpoints cannot guarantee a billing ceiling. If a hard cap is required, pause unless the host can enforce it for the entire requested scope. Offer count limits or an estimated threshold for approval when appropriate.

## Pause and resume

Retain the returned checkpoint and pending task IDs before dispatch. Have the existing planner persist these and the dated approval or limit changes in the project record. Until a planner is available, or if capacity prevents another launch, give the same checkpoint in chat. A pause reports the reason, usage, remaining capacity, current work and unmet checks. Do not launch a worker just to save progress beyond a limit.

On resume, use the approved roster snapshot and scope. Reconcile any chat checkpoint and pending assignments against actual attempts and the record. A completed reservation is already counted. Never reset counters on a host change or start work from stale totals. After an approved increase, change only the authorized ceilings, retain usage, and check again before delegating.
