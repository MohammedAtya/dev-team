import os
import subprocess
import sys
import tempfile
import unittest

CLI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notes.py")


def run(*args, cwd):
    return subprocess.run([sys.executable, CLI, *args], cwd=cwd, capture_output=True, text=True)


class NotesTest(unittest.TestCase):
    def test_add_and_list(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run("add", "buy", "milk", cwd=d).stdout, "Added note 1\n")
            run("add", "call Sam", cwd=d)
            self.assertEqual(run("list", cwd=d).stdout, "1: buy milk\n2: call Sam\n")


if __name__ == "__main__":
    unittest.main()
