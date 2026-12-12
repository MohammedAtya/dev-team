"""Replay both Medium trials (Claude Code and Codex): run each team's suite and independent CLI checks."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRIALS = {"claude": HERE / "delivered", "codex": HERE / "codex" / "delivered"}

# Checked independently of the team's own tests. Escapes keep the source ASCII.
CASES = [
    ("", {}),
    (" \t\n\r  ", {}),
    ("One ONE one", {"one": 3}),
    ("red\tBLUE\nred\rblue", {"red": 2, "blue": 2}),
    ("Hi hi! HI!", {"hi": 1, "hi!": 2}),
    ("a,b A,B a b", {"a,b": 2, "a": 1, "b": 1}),
    ("123 123 001", {"123": 2, "001": 1}),
    ("café CAFÉ", {"café": 2}),
]


def replay(host, delivered):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for path in delivered.iterdir():
            if path.suffix == ".py":
                shutil.copy(path, work / path.name)
        suite = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-q"], cwd=work, capture_output=True, text=True
        )
        ran = next(line for line in suite.stderr.splitlines() if line.startswith("Ran "))
        print(f"{host}: team suite: {ran}, {'OK' if suite.returncode == 0 else 'FAILED'}")
        if suite.returncode:
            print(suite.stderr)
            return 1
        for value, expected in CASES:
            result = subprocess.run(
                [sys.executable, "-B", "wordcount.py"],
                cwd=work, input=value.encode("utf-8"), capture_output=True, timeout=5, check=True,
            )
            actual = json.loads(result.stdout.decode("utf-8"))
            if actual != expected or not all(type(v) is int for v in actual.values()):
                print(f"{host}: FAIL {value!r}: expected {expected}, got {actual}")
                return 1
        print(f"{host}: {len(CASES)} independent CLI checks passed")
    return 0


def main():
    return max(replay(host, path) for host, path in TRIALS.items())


if __name__ == "__main__":
    sys.exit(main())
