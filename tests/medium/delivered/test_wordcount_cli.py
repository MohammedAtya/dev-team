import json
import os
import subprocess
import sys
import tempfile
import unittest

CLI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wordcount.py")


def run_cli(data, cwd=None):
    proc = subprocess.run(
        [sys.executable, CLI], input=data, capture_output=True, cwd=cwd
    )
    return proc.returncode, proc.stdout, proc.stderr


class WordcountCliTests(unittest.TestCase):
    def check(self, data, expected, cwd=None):
        code, out, err = run_cli(data, cwd=cwd)
        self.assertEqual(code, 0, err)
        self.assertEqual(out, expected)

    def test_empty(self):
        self.check(b"", b"{}\n")

    def test_whitespace_only(self):
        self.check(b" \t\n ", b"{}\n")

    def test_basic_counts(self):
        self.check(b"a b a", b'{"a": 2, "b": 1}\n')

    def test_case_folding(self):
        self.check(b"Foo foo FOO", b'{"foo": 3}\n')

    def test_mixed_whitespace(self):
        code, out, err = run_cli(b"a\tb\nc  d")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {"a": 1, "b": 1, "c": 1, "d": 1})
        self.assertEqual(len(json.loads(out)), 4)

    def test_punctuation_attached(self):
        self.check(b"Hello, hello", b'{"hello,": 1, "hello": 1}\n')

    def test_valid_json_single_newline(self):
        code, out, err = run_cli(b"x y x")
        self.assertEqual(code, 0, err)
        json.loads(out)
        self.assertTrue(out.endswith(b"\n"))
        self.assertFalse(out.endswith(b"\n\n"))
        self.assertEqual(out.count(b"\n"), 1)

    def test_first_occurrence_order(self):
        code, out, err = run_cli(b"zeta alpha zeta mid alpha")
        self.assertEqual(code, 0, err)
        self.assertEqual(list(json.loads(out)), ["zeta", "alpha", "mid"])

    def test_utf8_output(self):
        self.check("Éa éa".encode("utf-8"), '{"éa": 2}\n'.encode("utf-8"))

    def test_utf8_with_c_locale(self):
        env = dict(os.environ, LC_ALL="C", LANG="C", PYTHONIOENCODING="ascii")
        env.pop("PYTHONUTF8", None)
        proc = subprocess.run(
            [sys.executable, CLI], input="Éa éa".encode("utf-8"),
            capture_output=True, env=env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, '{"éa": 2}\n'.encode("utf-8"))

    def test_invalid_bytes(self):
        code, out, err = run_cli(b"ok \xff ok")
        self.assertEqual(code, 0, err)
        counts = json.loads(out.decode("utf-8"))
        self.assertEqual(counts["ok"], 2)

    def test_other_cwd(self):
        with tempfile.TemporaryDirectory() as d:
            self.check(b"a b a", b'{"a": 2, "b": 1}\n', cwd=d)


if __name__ == "__main__":
    unittest.main()
