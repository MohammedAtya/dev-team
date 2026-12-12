import json
import os
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone

import booking_core as bc
from booking_core import (
    CorruptData, Forbidden, InvalidSlot, NotFound, SessionStore, SlotTaken,
    StaleDay, Store, StorageError, User,
)

TA = "tok-alice-" + "a" * 22
TB = "tok-bob-" + "b" * 24
TS = "tok-staff-" + "s" * 22
K = "k" * 24
TOKENS = {
    "_comment": "test",
    "tokens": {
        TA: {"name": "Alice", "role": "customer"},
        TB: {"name": "Bob <b>", "role": "customer"},
        TS: {"name": "Sam", "role": "staff"},
    },
}
ALICE = User("Alice", "customer")
BOB = User("Bob <b>", "customer")
STAFF = User("Sam", "staff")
TZ = timezone(timedelta(hours=2))


class FakeClock:
    def __init__(self, dt=None):
        self.now = dt or datetime(2030, 5, 17, 10, 30, tzinfo=TZ)

    def __call__(self):
        return self.now


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.tokens = os.path.join(self.dir, "tokens.json")
        self.bookings = os.path.join(self.dir, "bookings.json")
        self.audit = os.path.join(self.dir, "audit.log")
        self.write_tokens(TOKENS)
        self.clock = FakeClock()

    def write_tokens(self, data):
        with open(self.tokens, "w", encoding="utf-8") as fh:
            if isinstance(data, str):
                fh.write(data)
            else:
                json.dump(data, fh)

    def store(self):
        return Store(self.tokens, self.bookings, self.audit, clock=self.clock)

    def raw(self, path):
        with open(path, "rb") as fh:
            return fh.read()

    def read_bookings(self):
        with open(self.bookings, encoding="utf-8") as fh:
            return json.load(fh)["bookings"]

    def audit_lines(self):
        if not os.path.exists(self.audit):
            return []
        with open(self.audit, encoding="utf-8") as fh:
            return fh.read().splitlines()


class TokenTests(Base):
    def assertCorrupt(self, data):
        self.write_tokens(data)
        with self.assertRaises(CorruptData) as cm:
            self.store()
        self.assertIn("tokens", str(cm.exception))

    def test_valid(self):
        s = self.store()
        self.assertEqual(s.authenticate(TA), ALICE)

    def test_comment_optional(self):
        self.write_tokens({"tokens": {K: {"name": "A", "role": "staff"}}})
        self.assertEqual(self.store().authenticate(K), User("A", "staff"))

    def test_weak_tokens_rejected(self):
        ok = {"name": "A", "role": "customer"}
        self.write_tokens({"tokens": {"x" * 20: ok}})
        self.store()  # exactly 20 is fine
        for bad in ("x" * 19, " " + "x" * 24, "x" * 24 + " ", "x" * 24 + "\n"):
            with self.subTest(token=bad):
                self.assertCorrupt({"tokens": {bad: ok}})

    def test_deeply_nested_json(self):
        self.write_tokens("[" * 200000)
        with self.assertRaises(CorruptData):
            self.store()
        self.write_tokens(TOKENS)
        with open(self.bookings, "w", encoding="utf-8") as fh:
            fh.write("[" * 200000)
        with self.assertRaises(CorruptData):
            self.store()

    def test_missing_file(self):
        os.remove(self.tokens)
        with self.assertRaises(CorruptData) as cm:
            self.store()
        self.assertIn("tokens.json", str(cm.exception))

    def test_invalid_cases(self):
        good = {"name": "A", "role": "customer"}
        cases = [
            "not json {",
            "[]",
            {"tokens": []},
            {},
            {"tokens": {K: {"name": "A", "role": "admin"}}},
            {"tokens": {K: {"name": "A", "role": 1}}},
            {"tokens": {K: {"name": "", "role": "customer"}}},
            {"tokens": {K: {"name": "  ", "role": "customer"}}},
            {"tokens": {K: {"name": 5, "role": "customer"}}},
            {"tokens": {"": good}},
            {"tokens": {K: "x"}},
            {"tokens": {K: {"name": "A"}}},
            {"tokens": {K + "1": good, K + "2": good}},
            {"tokens": {K: good}, "extra": 1},
            {"_comment": 5, "tokens": {K: good}},
        ]
        for case in cases:
            with self.subTest(case=case):
                self.assertCorrupt(case)

    def test_bad_utf8(self):
        with open(self.tokens, "wb") as fh:
            fh.write(b"\xff\xfe")
        with self.assertRaises(CorruptData):
            self.store()

    def test_authenticate(self):
        s = self.store()
        self.assertEqual(s.authenticate(TS), STAFF)
        for bad in ("", "wrong", TA + " ", TA.upper(), None, 5, "tök"):
            self.assertIsNone(s.authenticate(bad))


class ViewTests(Base):
    def test_today(self):
        self.assertEqual(self.store().today(), "2030-05-17")

    def test_empty_grid_shape(self):
        cells = self.store().day_view(ALICE)
        self.assertEqual(len(cells), 16)
        self.assertEqual([(c["room"], c["hour"]) for c in cells],
                         [(r, h) for r in "AB" for h in range(9, 17)])
        self.assertEqual(cells[0]["label"], "09:00-10:00")
        self.assertEqual(cells[7]["label"], "16:00-17:00")
        self.assertEqual(bc.slot_label(9), "09:00-10:00")
        for c in cells:
            self.assertEqual(c["state"], "free")
            self.assertIsNone(c["booking_id"])
            self.assertIsNone(c["booker"])
            self.assertEqual(set(c), {"room", "hour", "label", "state",
                                      "booking_id", "booker"})

    def test_customer_redaction(self):
        s = self.store()
        mine = s.book(ALICE, "A", 9)
        s.book(BOB, "B", 10)
        cells = s.day_view(ALICE)
        by = {(c["room"], c["hour"]): c for c in cells}
        self.assertEqual(by[("A", 9)]["state"], "yours")
        self.assertEqual(by[("A", 9)]["booking_id"], mine["id"])
        self.assertIsNone(by[("A", 9)]["booker"])
        other = by[("B", 10)]
        self.assertEqual(other["state"], "booked")
        self.assertIsNone(other["booking_id"])
        self.assertIsNone(other["booker"])
        self.assertNotIn("Bob", json.dumps(cells))

    def test_staff_sees_everything(self):
        s = self.store()
        a = s.book(ALICE, "A", 9)
        b = s.book(BOB, "B", 10)
        by = {(c["room"], c["hour"]): c for c in s.day_view(STAFF)}
        self.assertEqual(by[("A", 9)]["state"], "booked")
        self.assertEqual(by[("A", 9)]["booker"], "Alice")
        self.assertEqual(by[("A", 9)]["booking_id"], a["id"])
        self.assertEqual(by[("B", 10)]["booker"], BOB.name)
        self.assertEqual(by[("B", 10)]["booking_id"], b["id"])

    def test_staff_own_booking_is_yours(self):
        s = self.store()
        m = s.book(STAFF, "A", 12)
        c = [c for c in s.day_view(STAFF) if c["hour"] == 12 and c["room"] == "A"][0]
        self.assertEqual(c["state"], "yours")
        self.assertEqual(c["booking_id"], m["id"])
        self.assertEqual(c["booker"], "Sam")

    def test_my_bookings_order(self):
        s = self.store()
        s.book(ALICE, "B", 10)
        s.book(ALICE, "A", 10)
        s.book(ALICE, "A", 9)
        s.book(BOB, "A", 11)
        got = [(b["hour"], b["room"]) for b in s.my_bookings(ALICE)]
        self.assertEqual(got, [(9, "A"), (10, "A"), (10, "B")])


class BookTests(Base):
    def test_success_and_record_shape(self):
        s = self.store()
        b = s.book(ALICE, "A", 9)
        self.assertEqual(set(b), {"id", "room", "date", "hour", "user_name",
                                  "created_at"})
        self.assertEqual((b["room"], b["date"], b["hour"], b["user_name"]),
                         ("A", "2030-05-17", 9, "Alice"))
        self.assertEqual(len(b["id"]), 16)
        ts = datetime.fromisoformat(b["created_at"])
        self.assertIsNotNone(ts.utcoffset())
        with open(self.bookings, encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["bookings"], [b])

    def test_hour_string_ok(self):
        self.assertEqual(self.store().book(ALICE, "B", "16")["hour"], 16)

    def test_slot_taken(self):
        s = self.store()
        s.book(ALICE, "A", 9)
        before = self.raw(self.bookings)
        with self.assertRaises(SlotTaken):
            s.book(BOB, "A", 9)
        self.assertEqual(self.raw(self.bookings), before)

    def test_invalid_slots(self):
        s = self.store()
        cases = [("C", 9), ("a", 9), ("", 9), (None, 9), ("AB", 9), ("A", 8),
                 ("A", 17), ("A", "9a"), ("A", True), ("A", False), ("A", " 9"),
                 ("A", "9 "), ("A", ""), ("A", None), ("A", 9.0), ("A", "-9"),
                 ("A", "+9"), ("A", "٩"), ("A", "09.0"), ("A", 0), ("A", "9\n")]
        for room, hour in cases:
            with self.subTest(room=room, hour=hour):
                with self.assertRaises(InvalidSlot):
                    s.book(ALICE, room, hour)
        self.assertFalse(os.path.exists(self.bookings))

    def test_leading_zero_hour_ok(self):
        self.assertEqual(self.store().book(ALICE, "A", "09")["hour"], 9)

    def test_other_date_does_not_block(self):
        s = self.store()
        s.book(ALICE, "A", 9)
        self.clock.now += timedelta(days=1)
        b = s.book(BOB, "A", 9)
        self.assertEqual(b["date"], "2030-05-18")
        self.assertEqual(s.day_view(ALICE)[0]["state"], "booked")
        self.clock.now -= timedelta(days=1)
        self.assertEqual(s.day_view(ALICE)[0]["state"], "yours")
        self.assertEqual(len(self.read_bookings()), 2)

    def test_persistence(self):
        b = self.store().book(ALICE, "B", 15)
        s2 = self.store()
        cell = [c for c in s2.day_view(ALICE) if c["room"] == "B" and c["hour"] == 15][0]
        self.assertEqual(cell["state"], "yours")
        self.assertEqual(cell["booking_id"], b["id"])
        with self.assertRaises(SlotTaken):
            s2.book(BOB, "B", 15)

    def test_no_temp_files_left(self):
        self.store().book(ALICE, "A", 9)
        self.assertEqual(sorted(os.listdir(self.dir)),
                         ["bookings.json", "tokens.json"])

    def test_write_failure_keeps_memory_consistent(self):
        s = self.store()
        # Make the bookings path a non-empty directory so os.replace fails.
        os.mkdir(self.bookings)
        open(os.path.join(self.bookings, "x"), "w").close()
        with self.assertRaises(StorageError):
            s.book(ALICE, "A", 9)
        self.assertEqual([c["state"] for c in s.day_view(ALICE)], ["free"] * 16)
        leftovers = [n for n in os.listdir(self.dir) if n.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_threaded_race(self):
        s = self.store()
        n = 32
        barrier = threading.Barrier(n)
        results = []
        lock = threading.Lock()

        def worker(i):
            user = User("user%d" % i, "customer")
            barrier.wait()
            try:
                s.book(user, "A", 12)
                r = "ok"
            except SlotTaken:
                r = "taken"
            except Exception as exc:  # pragma: no cover
                r = repr(exc)
            with lock:
                results.append(r)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertEqual(results.count("ok"), 1)
        self.assertEqual(results.count("taken"), n - 1)
        entries = self.read_bookings()
        self.assertEqual(len(entries), 1)
        self.assertEqual((entries[0]["room"], entries[0]["hour"]), ("A", 12))


class CorruptBookingTests(Base):
    def good(self, **over):
        b = {"id": "a1", "room": "A", "date": "2030-05-17", "hour": 9,
             "user_name": "Alice", "created_at": "2030-05-17T09:00:00+02:00"}
        b.update(over)
        return b

    def assertCorrupt(self, content):
        raw = content if isinstance(content, bytes) else (
            content.encode() if isinstance(content, str) else
            json.dumps(content).encode())
        with open(self.bookings, "wb") as fh:
            fh.write(raw)
        with self.assertRaises(CorruptData) as cm:
            self.store()
        self.assertIn("bookings", str(cm.exception))
        with open(self.bookings, "rb") as fh:
            self.assertEqual(fh.read(), raw)
        self.assertEqual(os.listdir(self.dir).count("bookings.json"), 1)
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".tmp")], [])

    def wrap(self, *items):
        return {"version": 1, "bookings": list(items)}

    def test_corrupt_variants(self):
        g = self.good
        cases = {
            "garbage": "{not json",
            "bytes": b"\xff\xfe\x00",
            "list": [],
            "no version": {"bookings": []},
            "bad version": {"version": 2, "bookings": []},
            "bool version": {"version": True, "bookings": []},
            "bookings not list": {"version": 1, "bookings": {}},
            "extra top key": {"version": 1, "bookings": [], "x": 1},
            "item not dict": self.wrap("x"),
            "missing field": self.wrap({k: v for k, v in g().items() if k != "id"}),
            "extra field": self.wrap(g(extra=1)),
            "bad room": self.wrap(g(room="C")),
            "hour 8": self.wrap(g(hour=8)),
            "hour 17": self.wrap(g(hour=17)),
            "hour str": self.wrap(g(hour="9")),
            "hour bool": self.wrap(g(hour=True)),
            "hour float": self.wrap(g(hour=9.0)),
            "bad date": self.wrap(g(date="2030-13-01")),
            "date format": self.wrap(g(date="20300517")),
            "bad created": self.wrap(g(created_at="yesterday")),
            "empty id": self.wrap(g(id="")),
            "id int": self.wrap(g(id=5)),
            "empty user": self.wrap(g(user_name="")),
            "dup id": self.wrap(g(), g(hour=10)),
            "dup slot": self.wrap(g(), g(id="b2")),
        }
        for name, content in cases.items():
            with self.subTest(name):
                self.assertCorrupt(content)

    def test_valid_file_loads(self):
        with open(self.bookings, "w") as fh:
            json.dump(self.wrap(self.good(), self.good(id="b2", room="B")), fh)
        s = self.store()
        self.assertEqual(len(s.my_bookings(ALICE)), 2)

    def test_missing_bookings_ok(self):
        self.assertEqual(self.store().my_bookings(ALICE), [])


class CancelTests(Base):
    def test_own_booking(self):
        s = self.store()
        b = s.book(ALICE, "A", 9)
        out = s.cancel(ALICE, b["id"])
        self.assertEqual(out["id"], b["id"])
        self.assertEqual(self.read_bookings(), [])
        self.assertEqual(s.day_view(ALICE)[0]["state"], "free")
        s.book(BOB, "A", 9)  # slot reusable
        self.assertEqual(len(self.audit_lines()), 1)

    def test_forbidden_no_audit(self):
        s = self.store()
        b = s.book(ALICE, "A", 9)
        with self.assertRaises(Forbidden):
            s.cancel(BOB, b["id"])
        self.assertEqual(len(self.read_bookings()), 1)
        self.assertEqual(self.audit_lines(), [])
        self.assertFalse(os.path.exists(self.audit))

    def test_customer_name_match_is_exact_and_case_sensitive(self):
        # Authorization is by exact user name; "alice" is not "Alice".
        s = self.store()
        b = s.book(ALICE, "A", 9)
        with self.assertRaises(Forbidden):
            s.cancel(User("alice", "customer"), b["id"])

    def test_staff_cancels_any(self):
        s = self.store()
        b = s.book(ALICE, "A", 9)
        s.cancel(STAFF, b["id"])
        self.assertEqual(self.read_bookings(), [])

    def test_not_found(self):
        s = self.store()
        for bid in ("nope", "", None, 5):
            with self.subTest(bid=bid):
                with self.assertRaises(NotFound):
                    s.cancel(STAFF, bid)
        self.assertEqual(self.audit_lines(), [])

    def test_audit_format(self):
        s = self.store()
        b = s.book(ALICE, "B", 14)
        self.clock.now = datetime(2030, 5, 17, 11, 0, 5, tzinfo=TZ)
        s.cancel(STAFF, b["id"])
        raw = self.raw(self.audit)
        self.assertTrue(raw.endswith(b"\n"))
        lines = raw.decode("utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        rec = json.loads(lines[0])
        self.assertEqual(set(rec), {"timestamp", "actor", "booking_id", "room",
                                    "date", "hour", "slot", "booked_by"})
        ts = datetime.fromisoformat(rec["timestamp"])
        self.assertIsNotNone(ts.tzinfo)
        self.assertEqual(ts.utcoffset(), timedelta(hours=2))
        self.assertEqual(ts, self.clock.now)
        self.assertEqual(rec["actor"], {"name": "Sam", "role": "staff"})
        self.assertEqual(rec["booking_id"], b["id"])
        self.assertEqual(rec["room"], "B")
        self.assertEqual(rec["date"], "2030-05-17")
        self.assertEqual(rec["hour"], 14)
        self.assertEqual(rec["slot"], "14:00-15:00")
        self.assertEqual(rec["booked_by"], "Alice")

    def test_audit_appends_one_line_per_cancel(self):
        s = self.store()
        for hour in (9, 10):
            s.cancel(ALICE, s.book(ALICE, "A", hour)["id"])
        self.assertEqual(len(self.audit_lines()), 2)

    def test_audit_failure_aborts_cancel(self):
        s = self.store()
        b = s.book(ALICE, "A", 9)
        os.mkdir(self.audit)  # open(..., "a") now fails
        before = self.raw(self.bookings)
        with self.assertRaises(StorageError):
            s.cancel(ALICE, b["id"])
        self.assertEqual(self.raw(self.bookings), before)
        self.assertEqual(s.day_view(ALICE)[0]["state"], "yours")
        self.assertEqual(self.store().day_view(ALICE)[0]["state"], "yours")

    def test_rollback_skipped_if_audit_changed_underneath(self):
        s = self.store()
        b = s.book(ALICE, "A", 9)
        real = os.replace

        def boom(*a, **k):
            with open(self.audit, "ab") as fh:
                fh.write(b"other writer\n")
            raise OSError(5, "disk on fire")

        os.replace = boom
        try:
            with self.assertRaises(StorageError):
                s.cancel(ALICE, b["id"])
        finally:
            os.replace = real
        self.assertEqual(len(self.read_bookings()), 1)
        self.assertTrue(self.raw(self.audit).endswith(b"other writer\n"))
        self.assertEqual(len(self.audit_lines()), 2)  # left alone, documented

    def test_audit_file_mode_is_0600(self):
        s = self.store()
        s.cancel(ALICE, s.book(ALICE, "A", 9)["id"])
        self.assertEqual(os.stat(self.audit).st_mode & 0o777, 0o600)

    def test_bookings_write_failure_after_audit_keeps_booking(self):
        s = self.store()
        first = s.book(BOB, "B", 10)
        s.cancel(BOB, first["id"])  # leaves one completed audit line
        before_audit = self.raw(self.audit)
        b = s.book(ALICE, "A", 9)
        real = os.replace

        def boom(*a, **k):
            raise OSError(5, "disk on fire")

        os.replace = boom
        try:
            with self.assertRaises(StorageError):
                s.cancel(ALICE, b["id"])
        finally:
            os.replace = real
        self.assertEqual(len(self.read_bookings()), 1)
        self.assertEqual(s.day_view(ALICE)[0]["state"], "yours")
        self.assertEqual(self.raw(self.audit), before_audit)  # rolled back
        self.assertEqual([n for n in os.listdir(self.dir) if n.endswith(".tmp")], [])
        s.cancel(ALICE, b["id"])  # works afterwards
        self.assertEqual(self.read_bookings(), [])
        self.assertEqual(len(self.audit_lines()), 2)


class StaleDayTests(Base):
    def test_day_param(self):
        s = self.store()
        b = s.book(ALICE, "A", 9, day="2030-05-17")
        self.assertEqual(b["date"], "2030-05-17")
        s.book(ALICE, "A", 10, day=None)
        self.clock.now += timedelta(days=1)
        with self.assertRaises(StaleDay) as cm:
            s.book(ALICE, "B", 9, day="2030-05-17")
        self.assertIn("date has changed", str(cm.exception))
        self.assertEqual(len(self.read_bookings()), 2)
        s.book(ALICE, "B", 9, day="2030-05-18")
        self.assertEqual(len(self.read_bookings()), 3)

    def test_malformed_day_is_invalid_slot(self):
        s = self.store()
        for bad in ("garbage", "2030-13-01", "2030-1-5", "20300517", "", 5):
            with self.subTest(day=bad):
                with self.assertRaises(InvalidSlot):
                    s.book(ALICE, "A", 9, day=bad)
        self.assertFalse(os.path.exists(self.bookings))
        with self.assertRaises(StaleDay):  # valid but not today
            s.book(ALICE, "A", 9, day="2030-05-16")

    def test_views_for_given_day(self):
        s = self.store()
        s.book(ALICE, "A", 9)
        self.clock.now += timedelta(days=1)
        self.assertEqual(s.day_view(ALICE)[0]["state"], "free")
        self.assertEqual(s.day_view(ALICE, "2030-05-17")[0]["state"], "yours")
        self.assertEqual(s.my_bookings(ALICE), [])
        self.assertEqual(len(s.my_bookings(ALICE, "2030-05-17")), 1)


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.t = [1000.0]
        self.ss = SessionStore(idle_timeout=100, clock=lambda: self.t[0])

    def test_create_get_destroy(self):
        s = self.ss.create(ALICE)
        self.assertEqual(s.user, ALICE)
        self.assertIs(self.ss.get(s.sid), s)
        self.ss.destroy(s.sid)
        self.assertIsNone(self.ss.get(s.sid))
        self.ss.destroy(s.sid)  # idempotent

    def test_create_purges_expired(self):
        old = [self.ss.create(ALICE) for _ in range(3)]
        self.t[0] += 101
        live = self.ss.create(BOB)
        self.assertEqual(list(self.ss._sessions), [live.sid])
        for s in old:
            self.assertIsNone(self.ss.get(s.sid))

    def test_per_user_cap(self):
        first = self.ss.create(ALICE)
        others = []
        for _ in range(19):
            self.t[0] += 1
            others.append(self.ss.create(ALICE))
        bob = self.ss.create(BOB)
        self.assertIsNotNone(self.ss.get(first.sid))  # refreshes: now newest
        self.t[0] += 1
        newest = self.ss.create(ALICE)  # 21st: evicts oldest = others[0]
        self.assertIsNone(self.ss.get(others[0].sid))
        for s in [first, others[1], others[-1], newest, bob]:
            self.assertIsNotNone(self.ss.get(s.sid))
        alice_count = sum(1 for v in self.ss._sessions.values() if v.user == ALICE)
        self.assertEqual(alice_count, 20)

    def test_unknown(self):
        self.assertIsNone(self.ss.get("nope"))
        self.assertIsNone(self.ss.get(None))

    def test_distinct_and_lengths(self):
        sessions = [self.ss.create(ALICE) for _ in range(50)]
        self.assertEqual(len({s.sid for s in sessions}), 50)
        self.assertEqual(len({s.csrf for s in sessions}), 50)
        for s in sessions:
            self.assertGreaterEqual(len(s.csrf), 32)
            self.assertGreaterEqual(len(s.sid), 32)
            self.assertNotEqual(s.sid, s.csrf)

    def test_expiry_and_refresh(self):
        s = self.ss.create(ALICE)
        self.t[0] += 90
        self.assertIsNotNone(self.ss.get(s.sid))  # refreshes
        self.t[0] += 90
        self.assertIsNotNone(self.ss.get(s.sid))
        self.t[0] += 101
        self.assertIsNone(self.ss.get(s.sid))
        self.t[0] -= 101
        self.assertIsNone(self.ss.get(s.sid))  # was dropped

    def test_default_timeout_is_eight_hours(self):
        t = [0.0]
        ss = SessionStore(clock=lambda: t[0])
        s = ss.create(ALICE)
        t[0] = 8 * 3600
        self.assertIsNotNone(ss.get(s.sid))
        t[0] += 8 * 3600 + 1
        self.assertIsNone(ss.get(s.sid))


if __name__ == "__main__":
    unittest.main()
