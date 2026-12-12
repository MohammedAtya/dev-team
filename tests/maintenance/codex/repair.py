import json
import sys


def total(units, price):
    return units * price


if __name__ == "__main__":
    amount = total(int(sys.argv[1]), int(sys.argv[2]))
    if "--json" in sys.argv[3:]:
        print(json.dumps({"total": amount}))
    else:
        print(amount)
