"""Word-count CLI: read stdin, write a JSON object of word counts to stdout."""
import json
import sys

from wordcount_core import count_words


def main():
    data = sys.stdin.buffer.read()
    text = data.decode("utf-8", errors="replace")
    counts = count_words(text)
    out = json.dumps(counts, ensure_ascii=False) + "\n"
    sys.stdout.buffer.write(out.encode("utf-8"))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
