import sys


def total(units, price):
    return (units or 1) * price


if __name__ == "__main__":
    print(total(int(sys.argv[1]), int(sys.argv[2])))
