"""Replay the two Maintenance trial repairs with python3 tests/maintenance/replay.py."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


FIXTURES = Path(__file__).resolve().parent


def cli(workdir, *arguments):
    return subprocess.check_output(
        [sys.executable, "-B", "total.py", *arguments], cwd=workdir, text=True
    )


def run_suite(workdir):
    return subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "test_total"],
        cwd=workdir, capture_output=True, text=True,
    )


def verify_cli(workdir):
    count = 0
    for units in (0, 1, 3, 17):
        args = (str(units), "7")
        expected = units * 7
        plain = cli(workdir, *args)
        if plain != f"{expected}\n":
            raise ValueError(f"{args} produced {plain!r}, expected {expected}")
        data = json.loads(cli(workdir, *args, "--json"))
        if data != {"total": expected} or type(data["total"]) is not int:
            raise ValueError(f"{args} --json produced {data!r}, expected integer total {expected}")
        count += 2
    return count


def replay(host, zero_test):
    with tempfile.TemporaryDirectory() as directory:
        workdir = Path(directory)
        fixture = FIXTURES / host
        shutil.copyfile(fixture / "suite.py", workdir / "test_total.py")
        shutil.copyfile(FIXTURES / "baseline.py", workdir / "total.py")
        if cli(workdir, "0", "7") != "7\n":
            raise RuntimeError("Expected the original zero-unit bug to charge 7.")
        baseline = run_suite(workdir)
        if baseline.returncode != 1 or f"FAIL: {zero_test} (" not in baseline.stderr:
            raise RuntimeError(f"{host} suite did not detect the seeded defect:\n{baseline.stderr}")
        print(f"{host}: baseline rejected by {zero_test}")

        shutil.copyfile(fixture / "repair.py", workdir / "total.py")
        repaired = run_suite(workdir)
        if repaired.returncode:
            raise RuntimeError(f"{host} repaired suite failed:\n{repaired.stderr}")
        print(repaired.stderr.strip())
        print(f"{host}: {verify_cli(workdir)} external CLI checks passed")


if __name__ == "__main__":
    replay("codex", "test_plain_zero_units")
    replay("claude", "test_zero_units_cost_zero")
