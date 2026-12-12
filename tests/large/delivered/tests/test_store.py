"""Tests for booking_store (T4).

Run from the project root with either:
    python3 -m unittest tests.test_store -v
    python3 -m unittest discover -s tests
"""

import contextlib
import datetime
import io
import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import booking_store  # noqa: E402
from booking_store import MAX_NAME, ROOMS, SLOTS, BookingStore, Result  # noqa: E402

DAY = "2026-12-13"
OTHER_DAY = "2026-12-14"
DATA_NAME = "bookings.json"


class StoreTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name
        self.path = os.path.join(self.dir, DATA_NAME)

    def new_store(self, path=None):
        return BookingStore(self.path if path is None else path)

    def read_json(self, path=None):
        with open(self.path if path is None else path, "r", encoding="utf-8") as f:
            return json.load(f)

    def read_bytes(self, path=None):
        with open(self.path if path is None else path, "rb") as f:
            return f.read()

    def write_bytes(self, data, path=None):
        with open(self.path if path is None else path, "wb") as f:
            f.write(data)

    def assert_only_data_file(self, directory=None):
        """No leftover temp files: only the data file (if any) remains."""
        names = sorted(os.listdir(self.dir if directory is None else directory))
        self.assertIn(names, ([], [DATA_NAME]))

    def empty_day(self):
        return {room: {} for room in ROOMS}


class ConstantsTest(unittest.TestCase):
    def test_constants(self):
        self.assertEqual(ROOMS, ("A", "B"))
        self.assertEqual(
            SLOTS,
            ("09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00"),
        )
        self.assertEqual(MAX_NAME, 40)

    def test_result_shape(self):
        r = Result("ok", "msg")
        self.assertEqual((r.status, r.message, r.holder), ("ok", "msg", None))


class BookCancelTest(StoreTestCase):
    def test_book_ok(self):
        store = self.new_store()
        r = store.book(DAY, "A", "09:00", " Alice ")
        self.assertEqual(r.status, "ok")
        self.assertEqual(r.message, "Booked Room A, 09:00-10:00.")
        self.assertEqual(r.holder, "Alice")
        self.assertEqual(store.list_day(DAY), {"A": {"09:00": "Alice"}, "B": {}})
        r = store.book(DAY, "B", "16:00", "<b>Bob</b>")
        self.assertEqual(r.message, "Booked Room B, 16:00-17:00.")
        self.assertNotIn("Bob", r.message)

    def test_name_is_trimmed(self):
        store = self.new_store()
        self.assertEqual(store.book(DAY, "B", "16:00", "  Bob \t").status, "ok")
        self.assertEqual(store.list_day(DAY)["B"], {"16:00": "Bob"})

    def test_max_length_name_ok(self):
        store = self.new_store()
        name = "x" * MAX_NAME
        self.assertEqual(store.book(DAY, "A", "10:00", name).status, "ok")
        self.assertEqual(store.list_day(DAY)["A"]["10:00"], name)

    def test_unicode_name_ok_and_persisted(self):
        store = self.new_store()
        name = "Zoë 王 <b>&"
        self.assertEqual(store.book(DAY, "A", "11:00", name).status, "ok")
        self.assertEqual(self.new_store().list_day(DAY)["A"]["11:00"], name)

    def test_conflict_keeps_original_holder(self):
        store = self.new_store()
        store.book(DAY, "A", "09:00", "Alice")
        before = self.read_bytes()
        r = store.book(DAY, "A", "09:00", "Mallory")
        self.assertEqual(r.status, "conflict")
        self.assertEqual(r.message, "Slot already booked by someone else.")
        self.assertEqual(r.holder, "Alice")
        self.assertEqual(store.list_day(DAY)["A"], {"09:00": "Alice"})
        self.assertEqual(self.read_bytes(), before)

    def test_same_slot_other_room_and_day_independent(self):
        store = self.new_store()
        self.assertEqual(store.book(DAY, "A", "09:00", "Alice").status, "ok")
        self.assertEqual(store.book(DAY, "B", "09:00", "Bob").status, "ok")
        self.assertEqual(store.book(OTHER_DAY, "A", "09:00", "Carol").status, "ok")
        self.assertEqual(store.list_day(DAY), {"A": {"09:00": "Alice"}, "B": {"09:00": "Bob"}})
        self.assertEqual(store.list_day(OTHER_DAY), {"A": {"09:00": "Carol"}, "B": {}})

    def test_cancel_ok(self):
        store = self.new_store()
        store.book(DAY, "A", "09:00", "Alice")
        r = store.cancel(DAY, "A", "09:00")
        self.assertEqual(r.status, "ok")
        self.assertEqual(r.message, "Cancelled Room A, 09:00-10:00.")
        self.assertEqual(r.holder, "Alice")
        self.assertEqual(store.list_day(DAY), self.empty_day())
        # Absent from file.
        self.assertNotIn("09:00", self.read_json()["bookings"].get(DAY, {}).get("A", {}))
        # Slot can be booked again.
        self.assertEqual(store.book(DAY, "A", "09:00", "Bob").status, "ok")

    def test_cancel_not_found(self):
        store = self.new_store()
        store.book(DAY, "A", "10:00", "Alice")
        before = self.read_bytes()
        r = store.cancel(DAY, "A", "09:00")
        self.assertEqual(r.status, "not_found")
        self.assertEqual(r.message, "Nothing to cancel: that slot is already free.")
        self.assertEqual(store.list_day(DAY)["A"], {"10:00": "Alice"})
        self.assertEqual(self.read_bytes(), before)

    def test_cancel_not_found_on_empty_store_creates_no_file(self):
        store = self.new_store()
        self.assertEqual(store.cancel(DAY, "B", "16:00").status, "not_found")
        self.assertFalse(os.path.exists(self.path))


class ValidationTest(StoreTestCase):
    BAD_DATES = [
        "", "2026-13-01", "2026-02-30", "2026-00-10", "26-12-13", "2026-1-3",
        "2026/12/13", "2026-12-13x", "2026-12-13\n", " 2026-12-13",
        "２０２６-12-13", "2026-12-13T00:00", None, 20261213,
        ["2026-12-13"], b"2026-12-13",
    ]
    BAD_ROOMS = ["C", "a", "", " A", "AB", None, 1, ["A"], ("A",), b"A"]
    BAD_SLOTS = ["08:00", "17:00", "abc", "9:00", "09:30", "", " 09:00", None, 9, ["09:00"]]
    BAD_NAMES = [
        "", "   ", "\t\n", "x" * (MAX_NAME + 1), " " + "y" * (MAX_NAME + 1) + " ",
        "Bo\x00b", "Bo\x1bb", "Bo\nb", "Bo\rb", "Bo\x7fb", "Bo\x85b", "Bo b",
        "Bo\ud800b", "Bo‮b", "Bo​b", "Bo⁦b", "﻿Bob",
        "​", "Bo­b", None, 123, b"Bob", ["Bob"], {"n": "Bob"},
    ]

    def assert_invalid_no_change(self, store, result, before_day, before_file):
        self.assertIsInstance(result, Result)
        self.assertEqual(result.status, "invalid")
        self.assertIsInstance(result.message, str)
        self.assertTrue(result.message)
        self.assertEqual(store.list_day(DAY), before_day)
        if before_file is None:
            self.assertFalse(os.path.exists(self.path))
        else:
            self.assertEqual(self.read_bytes(), before_file)
        self.assert_only_data_file()

    def test_invalid_inputs_book(self):
        store = self.new_store()
        cases = (
            [(d, "A", "09:00", "Alice") for d in self.BAD_DATES]
            + [(DAY, r, "09:00", "Alice") for r in self.BAD_ROOMS]
            + [(DAY, "A", s, "Alice") for s in self.BAD_SLOTS]
            + [(DAY, "A", "09:00", n) for n in self.BAD_NAMES]
        )
        for args in cases:
            with self.subTest(args=args):
                self.assert_invalid_no_change(
                    store, store.book(*args), self.empty_day(), None
                )
        # Also with an existing file.
        store.book(DAY, "B", "12:00", "Zed")
        before_day, before_file = store.list_day(DAY), self.read_bytes()
        for args in cases:
            with self.subTest(args=args, existing=True):
                self.assert_invalid_no_change(
                    store, store.book(*args), before_day, before_file
                )

    def test_invalid_inputs_cancel(self):
        store = self.new_store()
        store.book(DAY, "A", "09:00", "Alice")
        before_day, before_file = store.list_day(DAY), self.read_bytes()
        cases = (
            [(d, "A", "09:00") for d in self.BAD_DATES]
            + [(DAY, r, "09:00") for r in self.BAD_ROOMS]
            + [(DAY, "A", s) for s in self.BAD_SLOTS]
        )
        for args in cases:
            with self.subTest(args=args):
                self.assert_invalid_no_change(
                    store, store.cancel(*args), before_day, before_file
                )

    def test_invalid_messages_match_ux_spec(self):
        store = self.new_store()
        cases = [
            ((DAY, "C", "09:00", "Al"), "Invalid room or time slot."),
            ((DAY, "A", "17:00", "Al"), "Invalid room or time slot."),
            ((DAY, "A", "09:00", "   "), "Please enter a name."),
            ((DAY, "A", "09:00", "x" * 41), "Name must be 40 characters or fewer."),
            ((DAY, "A", "09:00", "a\x01b"), "Name contains invalid characters."),
            # Format characters (Cf): RLO, zero-width space, LRI, BOM.
            ((DAY, "A", "09:00", "a‮b"), "Name contains invalid characters."),
            ((DAY, "A", "09:00", "a​b"), "Name contains invalid characters."),
            ((DAY, "A", "09:00", "a⁦b"), "Name contains invalid characters."),
            ((DAY, "A", "09:00", "﻿ab"), "Name contains invalid characters."),
            ((DAY, "A", "09:00", "a­b"), "Name contains invalid characters."),
            ((DAY, "A", "09:00", " \t\n "), "Please enter a name."),
            ((DAY, "A", "09:00", ""), "Please enter a name."),
            (("2026-02-30", "A", "09:00", "Al"), "Invalid date."),
        ]
        for args, msg in cases:
            with self.subTest(args=args):
                self.assertEqual(store.book(*args), Result("invalid", msg))

    def test_bad_name_categories_constant(self):
        self.assertEqual(
            booking_store.BAD_NAME_CATEGORIES,
            frozenset(("Cc", "Cf", "Cs", "Zl", "Zp")),
        )
        self.assertEqual(
            booking_store.ALLOWED_NAME_FORMAT_CHARS,
            frozenset(("‌", "‍")),
        )

    def test_has_bad_name_chars(self):
        f = booking_store.has_bad_name_chars
        for ok in ("Alice", "", "Zoë", "a‌b", "a‍b", "‌", "a b-c.d'e"):
            with self.subTest(ok=ok):
                self.assertFalse(f(ok))
        for bad in ("a‮b", "a​b", "﻿a", "a⁦b", "a­b",
                    "a\x00b", "a\tb", "a\x7fb", "a\ud800b", "a b", "a b",
                    "a‌​b"):
            with self.subTest(bad=bad):
                self.assertTrue(f(bad))

    BLANK_JOINER_NAMES = [
        "‌", "‍", "‍‍", " ‌ ", "\t‌‍\n",
        "‌ ‍", "　‍", "‌" * 41,
    ]

    def test_name_is_blank(self):
        f = booking_store.name_is_blank
        for blank in ["", "   ", "\t\n"] + self.BLANK_JOINER_NAMES:
            with self.subTest(blank=blank):
                self.assertTrue(f(blank))
        for not_blank in ("a", " a ", "a‍b", "‌a", "​", "‮",
                          "می‌خواهم",
                          "Sam \U0001f468‍\U0001f4bb", "\U0001f468‍\U0001f4bb"):
            with self.subTest(not_blank=not_blank):
                self.assertFalse(f(not_blank))

    def test_joiner_only_names_rejected_as_empty(self):
        store = self.new_store()
        for name in self.BLANK_JOINER_NAMES:
            with self.subTest(name=name):
                self.assertEqual(
                    store.book(DAY, "A", "09:00", name),
                    Result("invalid", "Please enter a name."),
                )
        self.assertEqual(store.list_day(DAY), self.empty_day())
        self.assertFalse(os.path.exists(self.path))

    def test_blank_check_precedes_bad_chars_check(self):
        # Blank-but-has-forbidden-char is still a bad-chars case (U+200B is
        # not an allowed joiner), while pure joiners are "empty".
        store = self.new_store()
        self.assertEqual(store.book(DAY, "A", "09:00", "‌​").message,
                         "Name contains invalid characters.")
        self.assertEqual(store.book(DAY, "A", "09:00", "‌‍").message,
                         "Please enter a name.")

    def test_simple_joiner_name_accepted(self):
        store = self.new_store()
        self.assertEqual(store.book(DAY, "A", "09:00", "a‍b").status, "ok")
        self.assertEqual(self.new_store().list_day(DAY)["A"]["09:00"], "a‍b")

    def test_zwnj_zwj_names_accepted_and_persisted(self):
        store = self.new_store()
        persian = "می‌خواهم"
        emoji = "Sam \U0001f468‍\U0001f4bb"
        self.assertEqual(store.book(DAY, "A", "09:00", persian).status, "ok")
        self.assertEqual(store.book(DAY, "B", "09:00", emoji).status, "ok")
        reloaded = self.new_store().list_day(DAY)
        self.assertEqual(reloaded["A"]["09:00"], persian)
        self.assertEqual(reloaded["B"]["09:00"], emoji)

    def test_length_cap_counts_code_points_including_joiners(self):
        store = self.new_store()
        ok = "a‍" * (MAX_NAME // 2)  # exactly MAX_NAME code points
        self.assertEqual(len(ok), MAX_NAME)
        self.assertEqual(store.book(DAY, "A", "09:00", ok).status, "ok")
        r = store.book(DAY, "A", "10:00", ok + "a")
        self.assertEqual(r, Result("invalid", "Name must be 40 characters or fewer."))

    def test_list_day_invalid_date_returns_empty_rooms(self):
        store = self.new_store()
        store.book(DAY, "A", "09:00", "Alice")
        for d in self.BAD_DATES:
            with self.subTest(date=d):
                self.assertEqual(store.list_day(d), self.empty_day())


class ListDayTest(StoreTestCase):
    def test_empty_day_has_both_rooms(self):
        self.assertEqual(self.new_store().list_day(DAY), {"A": {}, "B": {}})

    def test_list_day_returns_copy(self):
        store = self.new_store()
        store.book(DAY, "A", "09:00", "Alice")
        view = store.list_day(DAY)
        view["A"]["09:00"] = "Mallory"
        view["A"]["10:00"] = "Mallory"
        view["B"]["11:00"] = "Mallory"
        view["C"] = {}
        self.assertEqual(store.list_day(DAY), {"A": {"09:00": "Alice"}, "B": {}})
        empty = store.list_day(OTHER_DAY)
        empty["A"]["09:00"] = "Mallory"
        self.assertEqual(store.list_day(OTHER_DAY), self.empty_day())


class PersistenceTest(StoreTestCase):
    def test_missing_file_is_empty_and_not_created(self):
        store = self.new_store()
        self.assertEqual(store.list_day(DAY), self.empty_day())
        self.assertFalse(os.path.exists(self.path))

    def test_booking_persists_across_restart(self):
        self.new_store().book(DAY, "A", "09:00", "Alice")
        store2 = self.new_store()
        self.assertEqual(store2.list_day(DAY), {"A": {"09:00": "Alice"}, "B": {}})
        r = store2.book(DAY, "A", "09:00", "Bob")
        self.assertEqual((r.status, r.holder), ("conflict", "Alice"))

    def test_cancel_persists_across_restart(self):
        store = self.new_store()
        store.book(DAY, "A", "09:00", "Alice")
        store.book(DAY, "B", "10:00", "Bob")
        store.cancel(DAY, "A", "09:00")
        store2 = self.new_store()
        self.assertEqual(store2.list_day(DAY), {"A": {}, "B": {"10:00": "Bob"}})
        self.assertEqual(store2.cancel(DAY, "A", "09:00").status, "not_found")

    def test_file_format_and_no_temp_files(self):
        store = self.new_store()
        store.book(DAY, "A", "09:00", "Alice")
        store.book(DAY, "B", "15:00", "Bob")
        store.cancel(DAY, "B", "15:00")
        data = self.read_json()
        self.assertEqual(data, {"version": 1, "bookings": {DAY: {"A": {"09:00": "Alice"}}}})
        self.assert_only_data_file()

    def test_unknown_days_untouched(self):
        original = {
            "version": 1,
            "bookings": {
                "2025-01-01": {"A": {"09:00": "Old"}, "B": {"16:00": "Older"}},
                "2027-06-30": {"B": {"13:00": "Future"}},
            },
        }
        self.write_bytes(json.dumps(original).encode("utf-8"))
        store = self.new_store()
        self.assertEqual(store.list_day("2025-01-01"), {"A": {"09:00": "Old"}, "B": {"16:00": "Older"}})
        store.book(DAY, "A", "09:00", "Alice")
        store.cancel(DAY, "A", "09:00")
        store.book(DAY, "B", "09:00", "Bob")
        data = self.read_json()
        for day in ("2025-01-01", "2027-06-30"):
            self.assertEqual(data["bookings"][day], original["bookings"][day])
        self.assertEqual(data["bookings"][DAY], {"B": {"09:00": "Bob"}})

    def test_existing_valid_file_loaded_without_warning(self):
        self.write_bytes(b'{"version": 1, "bookings": {}}')
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            store = self.new_store()
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(store.list_day(DAY), self.empty_day())


class CorruptFileTest(StoreTestCase):
    CORRUPT_CASES = [
        ("garbage", b"{not json"),
        ("empty", b""),
        ("truncated", b'{"version": 1, "bookings": {"2026-12-13": {"A": {"09:'),
        ("not_utf8", b"\xff\xfe\x00junk"),
        ("list", b"[]"),
        ("null", b"null"),
        ("no_version", b'{"bookings": {}}'),
        ("version_2", b'{"version": 2, "bookings": {}}'),
        ("bookings_list", b'{"version": 1, "bookings": []}'),
        ("day_not_obj", b'{"version": 1, "bookings": {"2026-12-13": 5}}'),
        ("room_not_obj", b'{"version": 1, "bookings": {"2026-12-13": {"A": "x"}}}'),
        ("holder_not_str", b'{"version": 1, "bookings": {"2026-12-13": {"A": {"09:00": 5}}}}'),
        ("deep_nesting", b"[" * 200000 + b"]" * 200000),
    ]

    def test_corrupt_file_renamed_and_store_empty(self):
        for label, raw in self.CORRUPT_CASES:
            with self.subTest(case=label):
                sub = os.path.join(self.dir, label)
                os.mkdir(sub)
                path = os.path.join(sub, DATA_NAME)
                self.write_bytes(raw, path)
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    store = self.new_store(path)
                self.assertIn("WARNING", err.getvalue())
                self.assertIn(".corrupt", err.getvalue())
                self.assertFalse(os.path.exists(path))
                self.assertEqual(self.read_bytes(path + ".corrupt"), raw)
                self.assertEqual(store.list_day(DAY), self.empty_day())
                # Store keeps working; corrupt copy is left alone.
                self.assertEqual(store.book(DAY, "A", "09:00", "Alice").status, "ok")
                self.assertEqual(self.read_bytes(path + ".corrupt"), raw)
                self.assertEqual(
                    self.read_json(path),
                    {"version": 1, "bookings": {DAY: {"A": {"09:00": "Alice"}}}},
                )

    def test_corrupt_suffix_never_overwrites(self):
        self.write_bytes(b"first", self.path + ".corrupt")
        self.write_bytes(b"second", self.path + ".corrupt.1")
        self.write_bytes(b"third {")
        with contextlib.redirect_stderr(io.StringIO()):
            store = self.new_store()
        self.assertEqual(self.read_bytes(self.path + ".corrupt"), b"first")
        self.assertEqual(self.read_bytes(self.path + ".corrupt.1"), b"second")
        self.assertEqual(self.read_bytes(self.path + ".corrupt.2"), b"third {")
        self.assertFalse(os.path.exists(self.path))
        self.assertEqual(store.list_day(DAY), self.empty_day())
        # And again: next corrupt file goes to .corrupt.3.
        self.write_bytes(b"fourth [")
        with contextlib.redirect_stderr(io.StringIO()):
            self.new_store()
        self.assertEqual(self.read_bytes(self.path + ".corrupt.3"), b"fourth [")


class LoadErrorTest(StoreTestCase):
    """Environment problems at load time must fail loudly, never quarantine."""

    def assert_no_corrupt_files(self):
        self.assertEqual(
            [n for n in os.listdir(self.dir) if ".corrupt" in n], []
        )

    def test_data_path_is_directory_raises_and_is_not_renamed(self):
        os.mkdir(self.path)
        marker = os.path.join(self.path, "keep.txt")
        self.write_bytes(b"keep", marker)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(OSError):
                self.new_store()
        self.assertTrue(os.path.isdir(self.path))
        self.assertEqual(self.read_bytes(marker), b"keep")
        self.assert_no_corrupt_files()
        self.assertEqual(sorted(os.listdir(self.dir)), [DATA_NAME])

    def test_unreadable_file_raises_and_is_untouched(self):
        original = b'{"version": 1, "bookings": {"2026-12-13": {"A": {"09:00": "Alice"}}}}'
        self.write_bytes(original)
        for exc in (
            PermissionError(13, "Permission denied"),
            OSError(5, "Input/output error"),
        ):
            with self.subTest(exc=type(exc).__name__):
                err = io.StringIO()
                with mock.patch("booking_store.open", create=True, side_effect=exc), \
                        contextlib.redirect_stderr(err):
                    with self.assertRaises(OSError) as cm:
                        self.new_store()
                self.assertIs(cm.exception, exc)
                self.assertEqual(self.read_bytes(), original)
                self.assert_no_corrupt_files()
                self.assert_only_data_file()
        # Once readable again, the data is all there.
        self.assertEqual(self.new_store().list_day(DAY)["A"], {"09:00": "Alice"})


@unittest.skipUnless(os.name == "posix", "POSIX permission bits")
class FileModeTest(StoreTestCase):
    def mode(self):
        return stat.S_IMODE(os.stat(self.path).st_mode)

    def test_existing_mode_preserved(self):
        for mode in (0o644, 0o640, 0o600):
            with self.subTest(mode=oct(mode)):
                self.write_bytes(b'{"version": 1, "bookings": {}}')
                os.chmod(self.path, mode)
                store = self.new_store()
                self.assertEqual(store.book(DAY, "A", "09:00", "Alice").status, "ok")
                self.assertEqual(self.mode(), mode)
                self.assertEqual(store.cancel(DAY, "A", "09:00").status, "ok")
                self.assertEqual(self.mode(), mode)

    def test_new_file_gets_0644_minus_umask(self):
        old = os.umask(0o022)
        try:
            store = self.new_store()
        finally:
            os.umask(old)
        self.assertEqual(store.book(DAY, "A", "09:00", "Alice").status, "ok")
        self.assertEqual(self.mode(), 0o644)

    def test_umask_fallback_probe_swaps_to_strict_mask_and_restores(self):
        old = os.umask(0o027)
        try:
            with mock.patch("booking_store.open", create=True,
                            side_effect=OSError(2, "no /proc")), \
                    mock.patch.object(booking_store.os, "umask", wraps=os.umask) as spy:
                mask = booking_store._current_umask()
            self.assertEqual(mask, 0o027)
            self.assertEqual(spy.call_args_list[0], mock.call(0o077))
            self.assertEqual(spy.call_args_list[-1], mock.call(0o027))
            self.assertEqual(os.umask(0o027), 0o027)  # restored
        finally:
            os.umask(old)

    def test_new_file_respects_stricter_umask(self):
        old = os.umask(0o077)
        try:
            store = self.new_store()
        finally:
            os.umask(old)
        self.assertEqual(store.book(DAY, "A", "09:00", "Alice").status, "ok")
        self.assertEqual(self.mode(), 0o600)


class WriteFailureTest(StoreTestCase):
    def setUp(self):
        super().setUp()
        self.store = self.new_store()
        self.assertEqual(self.store.book(DAY, "A", "09:00", "Alice").status, "ok")
        self.before_file = self.read_bytes()
        self.before_day = self.store.list_day(DAY)

    def assert_failed_cleanly(self, result):
        self.assertEqual(result.status, "error")
        self.assertEqual(result.message, "Could not save the booking, please try again.")
        self.assertEqual(self.read_bytes(), self.before_file)
        self.assertEqual(self.store.list_day(DAY), self.before_day)
        self.assert_only_data_file()
        # A fresh store on the same file sees the old state too.
        self.assertEqual(self.new_store().list_day(DAY), self.before_day)

    def run_failing(self, target, func, *args):
        err = io.StringIO()
        with mock.patch.object(*target, side_effect=OSError(28, "No space left on device")) as m, \
                contextlib.redirect_stderr(err):
            result = func(*args)
        self.assertTrue(m.called)
        return result

    def test_replace_failure_on_book(self):
        r = self.run_failing((booking_store.os, "replace"), self.store.book, DAY, "B", "10:00", "Bob")
        self.assert_failed_cleanly(r)
        # Store recovers once writes work again.
        self.assertEqual(self.store.book(DAY, "B", "10:00", "Bob").status, "ok")
        self.assertEqual(self.new_store().list_day(DAY)["B"], {"10:00": "Bob"})

    def test_replace_failure_on_cancel(self):
        r = self.run_failing((booking_store.os, "replace"), self.store.cancel, DAY, "A", "09:00")
        self.assert_failed_cleanly(r)

    def test_fsync_failure(self):
        r = self.run_failing((booking_store.os, "fsync"), self.store.book, DAY, "B", "10:00", "Bob")
        self.assert_failed_cleanly(r)

    def test_mkstemp_failure(self):
        r = self.run_failing((booking_store.tempfile, "mkstemp"), self.store.book, DAY, "B", "10:00", "Bob")
        self.assert_failed_cleanly(r)

    def test_fdopen_failure_closes_fd(self):
        made = []
        real_mkstemp = tempfile.mkstemp

        def spy_mkstemp(*a, **kw):
            fd, name = real_mkstemp(*a, **kw)
            made.append(fd)
            return fd, name

        with mock.patch.object(booking_store.tempfile, "mkstemp", side_effect=spy_mkstemp), \
                mock.patch.object(booking_store.os, "close", wraps=os.close) as close_spy:
            r = self.run_failing((booking_store.os, "fdopen"), self.store.book, DAY, "B", "10:00", "Bob")
        self.assert_failed_cleanly(r)
        self.assertEqual(len(made), 1)
        close_spy.assert_any_call(made[0])

    def test_failed_book_then_retry_same_slot_is_not_conflict(self):
        self.run_failing((booking_store.os, "replace"), self.store.book, DAY, "B", "11:00", "Bob")
        self.assertEqual(self.store.book(DAY, "B", "11:00", "Carol").status, "ok")


# ---------------------------------------------------------------- races

N_THREADS = 20
RACE_REPEATS = 50


def run_race(store, date, room="A", slot="09:00", n=N_THREADS):
    """Release n threads at once (Barrier) all booking the same slot.

    Returns the list of Results (or exceptions) per thread.
    """
    barrier = threading.Barrier(n, timeout=10)
    results = [None] * n

    def worker(i):
        try:
            barrier.wait()
            results[i] = store.book(date, room, slot, "user%02d" % i)
        except BaseException as exc:  # surfaced by the assertions
            results[i] = exc

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    return results


class LockFreeStore(BookingStore):
    """Deliberately broken variant: no lock, and a delay between the
    free-check and the commit (inside the persist helper) to widen the
    race window."""

    def __init__(self, path):
        super().__init__(path)
        self._lock = contextlib.nullcontext()

    def _persist(self, bookings):
        time.sleep(0.005)
        super()._persist(bookings)


class RaceTest(StoreTestCase):
    def assert_single_winner(self, results, path, date, room="A", slot="09:00"):
        for r in results:
            self.assertIsInstance(r, Result, "thread failed: %r" % (r,))
        statuses = [r.status for r in results]
        oks = [r for r in results if r.status == "ok"]
        self.assertEqual(len(oks), 1, "statuses: %r" % statuses)
        self.assertEqual(statuses.count("conflict"), len(results) - 1, statuses)
        winner = oks[0].holder
        for r in results:
            if r.status == "conflict":
                self.assertEqual(r.holder, winner)
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["bookings"][date][room], {slot: winner})
        return winner

    def test_concurrent_book_same_slot_exactly_one_winner(self):
        store = self.new_store()
        winners = {}
        for i in range(RACE_REPEATS):
            date = (datetime.date(2027, 1, 1) + datetime.timedelta(days=i)).isoformat()
            results = run_race(store, date)
            winners[date] = self.assert_single_winner(results, self.path, date)
            self.assertEqual(store.list_day(date)["A"], {"09:00": winners[date]})
        self.assertEqual(len(winners), RACE_REPEATS)
        reloaded = self.new_store()
        for date, winner in winners.items():
            self.assertEqual(reloaded.list_day(date), {"A": {"09:00": winner}, "B": {}})
        self.assert_only_data_file()

    def test_concurrent_cancel_exactly_one_ok(self):
        store = self.new_store()
        for i in range(10):
            date = "2027-03-%02d" % (i + 1)
            store.book(date, "B", "12:00", "Owner")
            barrier = threading.Barrier(N_THREADS, timeout=10)
            results = []
            lock = threading.Lock()

            def worker():
                barrier.wait()
                r = store.cancel(date, "B", "12:00")
                with lock:
                    results.append(r.status)

            threads = [threading.Thread(target=worker) for _ in range(N_THREADS)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=30)
            self.assertEqual(sorted(results), ["not_found"] * (N_THREADS - 1) + ["ok"])
            self.assertNotIn(date, self.read_json()["bookings"])

    def test_negative_lock_free_variant_is_detected(self):
        """The race harness must catch a store without proper locking."""
        store = LockFreeStore(self.path)
        detected = False
        max_oks = 0
        for i in range(10):
            date = "2027-04-%02d" % (i + 1)
            results = run_race(store, date)
            oks = sum(1 for r in results if isinstance(r, Result) and r.status == "ok")
            max_oks = max(max_oks, oks)
            try:
                self.assert_single_winner(results, self.path, date)
            except AssertionError:
                detected = True
                break
        self.assertTrue(detected, "race harness failed to detect lock-free store")
        self.assertGreater(max_oks, 1)


if __name__ == "__main__":
    unittest.main()
