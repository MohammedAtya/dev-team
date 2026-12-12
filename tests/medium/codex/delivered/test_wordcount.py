"""Exercise the word-count command with standard input."""

import json
from pathlib import Path
import subprocess
import sys
import unittest


class WordCountCliTest(unittest.TestCase):
    def test_stdin_to_json(self):
        script = Path(__file__).with_name("wordcount.py")
        cases = [
            ("Hello\theLLo\nHELLO, hello,\tworld!", {"hello": 2, "hello,": 2, "world!": 1}),
            ("", {}),
            (" \t\n ", {}),
        ]
        for input_text, expected in cases:
            with self.subTest(input_text=input_text):
                result = subprocess.run(
                    [sys.executable, "-B", str(script)],
                    input=input_text,
                    text=True,
                    capture_output=True,
                    check=True,
                )
                self.assertEqual(result.stderr, "")
                self.assertEqual(result.stdout.count("\n"), 1)
                self.assertTrue(result.stdout.endswith("\n"))
                self.assertEqual(json.loads(result.stdout), expected)


if __name__ == "__main__":
    unittest.main()
