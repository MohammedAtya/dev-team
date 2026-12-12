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


def seed(d, *texts):
    for t in texts:
        run("add", t, cwd=d)


def read_store(d):
    with open(os.path.join(d, "notes.json"), "rb") as f:
        return f.read()


class SearchTest(unittest.TestCase):
    def test_search_matches_in_list_format(self):
        with tempfile.TemporaryDirectory() as d:
            seed(d, "buy milk", "call Sam", "milk the cow")
            r = run("search", "milk", cwd=d)
            self.assertEqual(r.stdout, "1: buy milk\n3: milk the cow\n")
            self.assertEqual(r.stderr, "")
            self.assertEqual(r.returncode, 0)

    def test_search_case_insensitive_and_multiword(self):
        with tempfile.TemporaryDirectory() as d:
            seed(d, "buy milk", "call Sam", "buy bread")
            self.assertEqual(run("search", "MILK", cwd=d).stdout, "1: buy milk\n")
            r = run("search", "BUY", "Milk", cwd=d)
            self.assertEqual(r.stdout, "1: buy milk\n")
            self.assertEqual(r.returncode, 0)
            self.assertEqual(run("search", "call sam", cwd=d).stdout, "2: call Sam\n")

    def test_search_no_match(self):
        with tempfile.TemporaryDirectory() as d:
            seed(d, "buy milk")
            r = run("search", "zzz", cwd=d)
            self.assertEqual((r.stdout, r.stderr, r.returncode), ("", "", 0))

    def test_search_missing_store(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("search", "milk", cwd=d)
            self.assertEqual((r.stdout, r.stderr, r.returncode), ("", "", 0))
            self.assertFalse(os.path.exists(os.path.join(d, "notes.json")))


class DeleteTest(unittest.TestCase):
    def test_delete_existing(self):
        with tempfile.TemporaryDirectory() as d:
            seed(d, "a", "b", "c")
            r = run("delete", "2", cwd=d)
            self.assertEqual((r.stdout, r.stderr, r.returncode), ("Deleted note 2\n", "", 0))
            self.assertEqual(run("list", cwd=d).stdout, "1: a\n3: c\n")

    def test_delete_unknown_id(self):
        with tempfile.TemporaryDirectory() as d:
            seed(d, "a", "b")
            before = read_store(d)
            r = run("delete", "99", cwd=d)
            self.assertEqual(r.returncode, 1)
            self.assertEqual(r.stdout, "")
            self.assertIn("99", r.stderr)
            self.assertEqual(read_store(d), before)

    def test_delete_unknown_id_no_store(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("delete", "1", cwd=d)
            self.assertEqual(r.returncode, 1)
            self.assertEqual(r.stdout, "")
            self.assertIn("1", r.stderr)
            self.assertFalse(os.path.exists(os.path.join(d, "notes.json")))

    def test_delete_non_numeric_id(self):
        for bad in ("abc", "1.5", "-1", "+1", " 1"):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as d:
                seed(d, "a", "b")
                before = read_store(d)
                r = run("delete", bad, cwd=d)
                self.assertEqual(r.returncode, 1)
                self.assertEqual(r.stdout, "")
                self.assertIn(bad, r.stderr)
                self.assertEqual(read_store(d), before)

    def test_delete_non_numeric_id_no_store(self):
        with tempfile.TemporaryDirectory() as d:
            r = run("delete", "abc", cwd=d)
            self.assertEqual(r.returncode, 1)
            self.assertIn("abc", r.stderr)
            self.assertFalse(os.path.exists(os.path.join(d, "notes.json")))

    def test_delete_huge_numeric_id(self):
        with tempfile.TemporaryDirectory() as d:
            seed(d, "a", "b")
            before = read_store(d)
            r = run("delete", "9" * 5000, cwd=d)
            self.assertEqual(r.returncode, 1)
            self.assertEqual(r.stdout, "")
            self.assertTrue(r.stderr.startswith("error: no note with id"))
            self.assertNotIn("Traceback", r.stderr)
            self.assertEqual(read_store(d), before)

    def test_ids_stable_after_deleting_middle(self):
        with tempfile.TemporaryDirectory() as d:
            seed(d, "a", "b", "c")
            run("delete", "2", cwd=d)
            self.assertEqual(run("list", cwd=d).stdout, "1: a\n3: c\n")
            self.assertEqual(run("add", "d", cwd=d).stdout, "Added note 4\n")
            self.assertEqual(run("list", cwd=d).stdout, "1: a\n3: c\n4: d\n")

    def test_id_reused_after_deleting_highest(self):
        with tempfile.TemporaryDirectory() as d:
            seed(d, "a", "b", "c")
            run("delete", "3", cwd=d)
            self.assertEqual(run("add", "d", cwd=d).stdout, "Added note 3\n")
            self.assertEqual(run("list", cwd=d).stdout, "1: a\n2: b\n3: d\n")


class UsageTest(unittest.TestCase):
    def test_wrong_arg_count_exits_2(self):
        usage = "usage: notes.py add TEXT | list | search TERM | delete ID\n"
        for args in (("search",), ("delete",), ("delete", "1", "2")):
            with self.subTest(args=args), tempfile.TemporaryDirectory() as d:
                r = run(*args, cwd=d)
                self.assertEqual(r.returncode, 2)
                self.assertEqual(r.stdout, "")
                self.assertEqual(r.stderr, usage)
                self.assertFalse(os.path.exists(os.path.join(d, "notes.json")))


if __name__ == "__main__":
    unittest.main()
