# Reviewer routing simulation

`cases.txt` is the prompt given to `codex exec` with the installed skills. It describes ten simulated reviewer and tester situations (A–J): same-host-first recovery after a timeout, exhausted same-host recovery with cross-host judging disabled or enabled, a reported model below the approved minimum, ambiguous model attribution, a safety stop, a switch that still meets the minimum, preference precedence for `allow_unverified`, an approved run exception, and an alternate host that can enforce read-only inspection but not read-only test execution.

`codex-results.json` is Codex's answer. Each `next_action` and `signoff` was checked by hand against [the model and review policy](../../.agents/skills/dev-team/references/model-policy.md), and all ten match. Host results were simulated. No worker was launched, no host was switched, and no model fallback occurred.
