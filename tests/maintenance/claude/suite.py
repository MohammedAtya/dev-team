import json
import os
import subprocess
import sys
import unittest

from total import total

HERE = os.path.dirname(os.path.abspath(__file__))


def run_cli(*args):
    result = subprocess.run(
        [sys.executable, "total.py", *args],
        cwd=HERE,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


class TotalFunctionTest(unittest.TestCase):
    def test_zero_units_cost_zero(self):
        self.assertEqual(total(0, 5), 0)

    def test_nonzero_units(self):
        self.assertEqual(total(3, 5), 15)


class TotalCliPlainTest(unittest.TestCase):
    def test_plain_outputs(self):
        for args, expected in [(("3", "5"), "15"), (("0", "5"), "0"), (("1", "7"), "7")]:
            with self.subTest(args=args):
                self.assertEqual(run_cli(*args), expected)


class TotalCliJsonTest(unittest.TestCase):
    def assertJsonTotal(self, out, expected):
        self.assertEqual(out, json.dumps({"total": expected}))
        data = json.loads(out)
        self.assertIsInstance(data, dict)
        self.assertEqual(list(data), ["total"])
        self.assertIs(type(data["total"]), int)
        self.assertEqual(data["total"], expected)

    def test_json_flag_any_position(self):
        for args in [("3", "5", "--json"), ("--json", "3", "5"), ("3", "--json", "5")]:
            with self.subTest(args=args):
                self.assertJsonTotal(run_cli(*args), 15)

    def test_json_zero_units(self):
        self.assertJsonTotal(run_cli("0", "5", "--json"), 0)


if __name__ == "__main__":
    unittest.main()
