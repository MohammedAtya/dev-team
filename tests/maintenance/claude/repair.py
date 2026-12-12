import json
import sys


def total(units, price):
    return units * price


if __name__ == "__main__":
    args = sys.argv[1:]
    as_json = "--json" in args
    args = [a for a in args if a != "--json"]
    n = total(int(args[0]), int(args[1]))
    print(json.dumps({"total": n}) if as_json else n)
