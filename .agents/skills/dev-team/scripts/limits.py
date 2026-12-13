"""Check one proposed batch against the planner's cumulative JSON checkpoint."""

import argparse
from decimal import Decimal, localcontext
import json
import re
import sys


def amount(value):
    # Preserve small fractions of a dollar without binary rounding at the threshold.
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        raise ValueError("USD amounts must be nonnegative decimal strings")
    return Decimal(value)


def count(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")
    return value


def check(state, launches=0, retries=0, spent_usd=None):
    """Return a proposed checkpoint. Only the lead may authorize a dispatch."""
    fields = {"launches", "retries", "max_launches", "max_retries", "max_usd", "spent_usd"}
    if not isinstance(state, dict) or state.keys() - fields:
        raise ValueError("Expected a checkpoint object with only documented keys")
    if count(retries, "retries") > count(launches, "launches"):
        raise ValueError("Include retries in the proposed launch count")
    proposed = state.copy()
    reasons = []
    for key, additional in (("launches", launches), ("retries", retries)):
        used = count(state.get(key), key)
        ceiling = "max_" + key
        if ceiling in state and used + additional > count(state[ceiling], ceiling):
            reasons.append(f"{key} would exceed {state[ceiling]}")
        proposed[key] = used + additional
    if state["retries"] > state["launches"]:
        raise ValueError("Checkpoint retries cannot exceed launches")

    # A previous estimate is only a lower bound. Require a fresh total each time.
    prior = amount(state["spent_usd"]) if "spent_usd" in state else Decimal(0)
    current = None if spent_usd is None else amount(spent_usd)
    remaining = {}
    if current is not None:
        if current < prior:
            reasons.append("cumulative spend decreased, reconcile sessions")
        else:
            proposed["spent_usd"] = spent_usd
    if "max_usd" in state:
        threshold = amount(state["max_usd"])
        if current is None:
            reasons.append("current cumulative USD evidence missing")
        elif current >= prior:
            if current >= threshold:
                reasons.append("estimated USD threshold reached")
            with localcontext() as ctx:
                ctx.prec = len(state["max_usd"]) + len(spent_usd)
                remaining["usd"] = format(max(Decimal(0), threshold - current), "f")

    if reasons:
        # A denied batch consumes no slots. Preserve newly observed spend.
        proposed.update(launches=state["launches"], retries=state["retries"])

    for key in ("launches", "retries"):
        ceiling = "max_" + key
        if ceiling in state:
            remaining[key] = max(0, state[ceiling] - proposed[key])
    return {
        "decision": "pause" if reasons else "allow",
        "reasons": reasons,
        "checkpoint": proposed,
        "remaining": remaining,
    }


def unique_keys(pairs):
    state = dict(pairs)
    if len(state) != len(pairs):
        raise ValueError("Repeated checkpoint key")
    return state


class StoreOnce(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            parser.error(f"{option_string} may only be specified once")
        setattr(namespace, self.dest, values)


def main():
    parser = argparse.ArgumentParser(description=__doc__ + " Read the checkpoint from stdin.")
    parser.add_argument("--launches", type=int, action=StoreOnce, help="total new attempts including retries")
    parser.add_argument("--retries", type=int, action=StoreOnce, help="retry attempts within this batch")
    parser.add_argument("--spent-usd", action=StoreOnce, help="fresh cumulative estimate for the whole run")
    args = parser.parse_args()
    try:
        state = json.load(sys.stdin, object_pairs_hook=unique_keys)
        result = check(state, args.launches or 0, args.retries or 0, args.spent_usd)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result))
    return 1 if result["decision"] == "pause" else 0


if __name__ == "__main__":
    sys.exit(main())
