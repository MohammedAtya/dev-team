import unittest

from wordcount_core import count_words


class CountWordsTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(count_words(""), {})

    def test_whitespace_only(self):
        self.assertEqual(count_words(" \t\n\r\n  "), {})

    def test_basic_counts(self):
        self.assertEqual(count_words("a b a"), {"a": 2, "b": 1})

    def test_case_folding(self):
        self.assertEqual(count_words("Foo foo FOO"), {"foo": 3})

    def test_tabs_newlines_crlf_multiple_spaces(self):
        self.assertEqual(count_words("a\tb\nc\r\na   b"), {"a": 2, "b": 2, "c": 1})

    def test_attached_punctuation(self):
        self.assertEqual(count_words("Hello, hello"), {"hello,": 1, "hello": 1})

    def test_first_occurrence_order(self):
        self.assertEqual(list(count_words("b a c a b")), ["b", "a", "c"])

    def test_non_ascii(self):
        self.assertEqual(count_words("Éa éa"), {"éa": 2})

    def test_return_type_is_dict(self):
        self.assertIs(type(count_words("x")), dict)
        self.assertIs(type(count_words("")), dict)


if __name__ == "__main__":
    unittest.main()
