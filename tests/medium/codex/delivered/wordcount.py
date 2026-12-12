"""Read text from stdin and write word counts as JSON."""

import json
import sys

from wordcount_core import count_words


def main() -> None:
    print(json.dumps(count_words(sys.stdin.read())))


if __name__ == "__main__":
    main()
