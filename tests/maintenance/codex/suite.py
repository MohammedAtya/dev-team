import json
from pathlib import Path
import subprocess
import sys
import unittest


class TotalCliTest(unittest.TestCase):
    def run_total(self, *args):
        script = Path(__file__).with_name("total.py")
        return subprocess.check_output([sys.executable, str(script), *args], text=True)

    def assert_json_total(self, units, expected):
        output = json.loads(self.run_total(units, "7", "--json"))
        self.assertEqual(output, {"total": expected})
        self.assertIs(type(output["total"]), int)

    def test_plain_total(self):
        self.assertEqual(self.run_total("3", "7"), "21\n")

    def test_plain_zero_units(self):
        self.assertEqual(self.run_total("0", "7"), "0\n")

    def test_json_total(self):
        self.assert_json_total("3", 21)

    def test_json_zero_units(self):
        self.assert_json_total("0", 0)
