"""End-to-end tests: real HTTP server + real Store/SessionStore on temp files."""

import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
from datetime import datetime, timezone

import app
from booking_core import SessionStore, Store

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# In-process servers use a fixed clock so tests cannot break at midnight.
FIXED_NOW = datetime(2030, 1, 15, 12, 0, 0, tzinfo=timezone.utc)


def write_tokens(path, users):
    """users: list of (token, name, role)."""
    data = {"_comment": "test", "tokens": {t: {"name": n, "role": r} for t, n, r in users}}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh)


class Client:
    """Minimal cookie-aware HTTP client; never follows redirects."""

    def __init__(self, port):
        self.port = port
        self.sid = None
        self.csrf = None
        self.date = "2030-01-15"
        self.extra_headers = {}

    def request(self, method, path, fields=None, cookie=True, raw_body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            headers = dict(self.extra_headers, **(headers or {}))
            body = None
            if raw_body is not None:
                body = raw_body
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            elif fields is not None:
                body = urllib.parse.urlencode(fields).encode("ascii")
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            if cookie and self.sid:
                headers["Cookie"] = "session=" + self.sid
            conn.request(method, path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read().decode("utf-8", "replace")
            return resp.status, resp, data
        finally:
            conn.close()

    def login(self, token):
        status, resp, _ = self.request("POST", "/login", {"token": token}, cookie=False)
        if status == 303:
            m = re.match(r"session=([^;]+);", resp.getheader("Set-Cookie") or "")
            self.sid = m.group(1)
            self.refresh_csrf()
        return status, resp

    def page(self):
        status, _, data = self.request("GET", "/")
        assert status == 200, status
        return data

    def refresh_csrf(self):
        page = self.page()
        self.csrf = re.search(r'name="csrf" value="([^"]+)"', page).group(1)
        # The hidden date field of the book forms (the Store's today()).
        self.date = re.search(r'name="date" value="([^"]+)"', page).group(1)

    def book(self, room, hour, csrf=True, date=None):
        fields = {"room": room, "hour": str(hour), "date": date or self.date}
        if csrf:
            fields["csrf"] = self.csrf
        return self.request("POST", "/book", fields)[0]

    def cancel(self, booking_id):
        return self.request("POST", "/cancel",
                            {"booking_id": booking_id, "csrf": self.csrf})[0]


class ServerCase(unittest.TestCase):
    """Builds a temp dir with files and can (re)start the stack on it."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="e2e_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.tokens_path = os.path.join(self.tmp, "tokens.json")
        self.bookings_path = os.path.join(self.tmp, "bookings.json")
        self.audit_path = os.path.join(self.tmp, "audit.log")
        self.servers = []

    def tearDown(self):
        for srv in self.servers:
            srv.shutdown()
            srv.server_close()

    def start(self):
        store = Store(self.tokens_path, self.bookings_path, self.audit_path,
                      clock=lambda: FIXED_NOW)
        srv = app.make_server(store, SessionStore(), "127.0.0.1", 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.servers.append(srv)
        return srv, srv.server_address[1]

    def stop(self, srv):
        srv.shutdown()
        srv.server_close()
        self.servers.remove(srv)

    def disk_bookings(self):
        with open(self.bookings_path, encoding="utf-8") as fh:
            return json.load(fh)["bookings"]

    def audit_lines(self):
        if not os.path.isfile(self.audit_path):
            return []
        with open(self.audit_path, encoding="utf-8") as fh:
            return [json.loads(line) for line in fh.read().splitlines() if line.strip()]


class RaceTest(ServerCase):
    def test_concurrent_booking_one_winner(self):
        users = [("tok-cust-%02d-padpadpadpadpadpadpadpad" % i, "Cust%02d" % i, "customer")
                 for i in range(20)]
        write_tokens(self.tokens_path, users)
        _, port = self.start()
        clients = []
        for token, _, _ in users:
            c = Client(port)
            self.assertEqual(c.login(token)[0], 303)
            clients.append(c)
        for rnd, (room, hour) in enumerate((("A", 9), ("A", 10), ("B", 16))):
            barrier = threading.Barrier(len(clients))
            results = [None] * len(clients)

            def work(i):
                try:
                    barrier.wait(timeout=20)
                    results[i] = clients[i].book(room, hour)
                except Exception as exc:  # recorded and asserted below
                    results[i] = repr(exc)

            threads = [threading.Thread(target=work, args=(i,)) for i in range(len(clients))]
            for t in threads:
                t.start()
            for t in threads:
                t.join(60)
            self.assertEqual(results.count(303), 1, results)
            self.assertEqual(results.count(409), len(clients) - 1, results)
            matching = [b for b in self.disk_bookings()
                        if b["room"] == room and b["hour"] == hour]
            self.assertEqual(len(matching), 1)
            self.assertEqual(len(self.disk_bookings()), rnd + 1)


class PersistenceTest(ServerCase):
    def test_booking_survives_restart_and_old_session_rejected(self):
        write_tokens(self.tokens_path, [("alice-token-aaaaaaaaaaaaaaaaaaaaaaaaaaaa", "Alice", "customer")])
        srv, port = self.start()
        c = Client(port)
        c.login("alice-token-aaaaaaaaaaaaaaaaaaaaaaaaaaaa")
        self.assertEqual(c.book("A", 11), 303)
        old_sid, old_csrf = c.sid, c.csrf
        self.stop(srv)

        _, port2 = self.start()
        stale = Client(port2)
        stale.sid, stale.csrf, stale.date = old_sid, old_csrf, c.date
        self.assertEqual(stale.book("B", 12), 401)
        self.assertEqual(len(self.disk_bookings()), 1)
        # Unauthenticated page shows only the sign-in form
        self.assertIn('action="/login"', stale.request("GET", "/")[2])

        fresh = Client(port2)
        self.assertEqual(fresh.login("alice-token-aaaaaaaaaaaaaaaaaaaaaaaaaaaa")[0], 303)
        page = fresh.page()
        self.assertIn('class="yours"', page)
        self.assertEqual(page.count('class="yours"'), 1)


class RoleFlowTest(ServerCase):
    A, B, S = "alice-tok-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bob-tok-bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", "sam-tok-sssssssssssssssssssssssssssssss"

    def setUp(self):
        super().setUp()
        write_tokens(self.tokens_path, [(self.A, "Alice", "customer"),
                                        (self.B, "Bob", "customer"),
                                        (self.S, "Sam (staff)", "staff")])
        _, self.port = self.start()

    def signed_in(self, token):
        c = Client(self.port)
        self.assertEqual(c.login(token)[0], 303)
        return c

    def test_full_journey(self):
        alice, bob, sam = (self.signed_in(t) for t in (self.A, self.B, self.S))
        self.assertEqual(alice.book("A", 9), 303)
        bid = self.disk_bookings()[0]["id"]

        bob_page = bob.page()
        self.assertIn("Booked", bob_page)
        self.assertNotIn("Alice", bob_page)
        self.assertNotIn(bid, bob_page)

        self.assertEqual(bob.cancel(bid), 403)
        self.assertEqual(len(self.disk_bookings()), 1)
        self.assertEqual(self.audit_lines(), [])

        sam_page = sam.page()
        self.assertIn("Booked by Alice", sam_page)
        self.assertEqual(sam.cancel(bid), 303)
        self.assertEqual(self.disk_bookings(), [])
        lines = self.audit_lines()
        self.assertEqual(len(lines), 1)
        line = lines[0]
        for key in ("timestamp", "actor", "booking_id", "room", "date", "hour", "slot", "booked_by"):
            self.assertIn(key, line)
        self.assertEqual(line["actor"], {"name": "Sam (staff)", "role": "staff"})
        self.assertEqual(line["booked_by"], "Alice")
        self.assertEqual(line["booking_id"], bid)
        self.assertEqual((line["room"], line["hour"], line["slot"]), ("A", 9, "09:00-10:00"))
        self.assertIsNotNone(datetime.fromisoformat(line["timestamp"]).tzinfo)
        self.assertEqual(line["date"], "2030-01-15")
        if os.name == "posix":
            self.assertEqual(os.stat(self.audit_path).st_mode & 0o777, 0o600)

        self.assertEqual(alice.book("A", 9), 303)
        bid2 = self.disk_bookings()[0]["id"]
        self.assertNotEqual(bid, bid2)
        self.assertEqual(alice.cancel(bid2), 303)
        lines = self.audit_lines()
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[1]["actor"], {"name": "Alice", "role": "customer"})
        self.assertEqual(lines[1]["booked_by"], "Alice")
        self.assertEqual(self.disk_bookings(), [])
        self.assertNotIn('class="yours"', alice.page())
        self.assertEqual(bob.page().count("Free"), 16)

    def test_csrf_and_unauthenticated(self):
        alice = self.signed_in(self.A)
        self.assertEqual(alice.book("A", 9, csrf=False), 403)
        anon = Client(self.port)
        for path in ("/book", "/cancel", "/logout"):
            self.assertEqual(anon.request("POST", path, {"csrf": "x"})[0], 401)
        self.assertEqual(self.disk_bookings() if os.path.exists(self.bookings_path) else [], [])
        big = b"token=" + b"x" * 20000
        self.assertEqual(anon.request("POST", "/login", raw_body=big)[0], 413)

    def test_stale_date_is_409(self):
        alice = self.signed_in(self.A)
        self.assertEqual(alice.date, "2030-01-15")
        self.assertEqual(alice.book("A", 9, date="2030-01-14"), 409)
        self.assertEqual(self.disk_bookings() if os.path.exists(self.bookings_path) else [], [])

    def test_foreign_host_rejected(self):
        status, _, _ = Client(self.port).request(
            "GET", "/", headers={"Host": "evil.example"})
        self.assertEqual(status, 400)
        status, _, _ = Client(self.port).request(
            "GET", "/", headers={"Host": "evil.example:%d" % self.port})
        self.assertEqual(status, 400)
        # localhost is accepted
        status, _, _ = Client(self.port).request(
            "GET", "/", headers={"Host": "localhost:%d" % self.port})
        self.assertEqual(status, 200)

    def test_cross_site_origin_login_rejected(self):
        anon = Client(self.port)
        for headers in ({"Origin": "http://evil.example"},
                        {"Sec-Fetch-Site": "cross-site"}):
            status, resp, _ = anon.request(
                "POST", "/login", {"token": self.A}, cookie=False, headers=headers)
            self.assertEqual(status, 403)
            self.assertIsNone(resp.getheader("Set-Cookie"))
        # same-origin Origin is fine
        status, resp, _ = anon.request(
            "POST", "/login", {"token": self.A}, cookie=False,
            headers={"Origin": "http://127.0.0.1:%d" % self.port})
        self.assertEqual(status, 303)
        self.assertIsNotNone(resp.getheader("Set-Cookie"))

    def test_browser_model_journey(self):
        """Every POST carries the headers a browser sends under our Referrer-Policy."""
        browser = Client(self.port)
        browser.extra_headers = {"Origin": "http://127.0.0.1:%d" % self.port,
                                 "Sec-Fetch-Site": "same-origin"}
        status, resp, _ = browser.request("GET", "/")
        self.assertEqual(status, 200)
        policy = resp.getheader("Referrer-Policy")
        self.assertIsNotNone(policy)
        self.assertNotEqual(policy.strip().lower(), "no-referrer")

        self.assertEqual(browser.login(self.A)[0], 303)
        self.assertEqual(browser.book("A", 13), 303)
        bid = self.disk_bookings()[0]["id"]
        self.assertEqual(browser.cancel(bid), 303)
        self.assertEqual(self.disk_bookings(), [])
        self.assertEqual(len(self.audit_lines()), 1)
        status, resp, _ = browser.request("POST", "/logout", {"csrf": browser.csrf})
        self.assertEqual(status, 303)
        self.assertEqual(browser.book("A", 13), 401)

    def test_duplicate_and_malformed_inputs(self):
        alice = self.signed_in(self.A)
        self.assertEqual(alice.book("A", 9, date="not-a-date"), 400)
        self.assertEqual(self.disk_bookings() if os.path.exists(self.bookings_path) else [], [])
        # Duplicate Host header
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        try:
            conn.putrequest("GET", "/", skip_host=True)
            conn.putheader("Host", "127.0.0.1:%d" % self.port)
            conn.putheader("Host", "127.0.0.1:%d" % self.port)
            conn.endheaders()
            self.assertEqual(conn.getresponse().status, 400)
        finally:
            conn.close()

    def test_head_index(self):
        status, _, data = Client(self.port).request("HEAD", "/")
        self.assertEqual(status, 200)
        self.assertEqual(data, "")

    def test_logout(self):
        alice = self.signed_in(self.A)
        status, resp, _ = alice.request("POST", "/logout", {"csrf": alice.csrf})
        self.assertEqual(status, 303)
        self.assertEqual(alice.book("A", 9), 401)


class AuditFailureTest(ServerCase):
    def test_unwritable_audit_aborts_cancel(self):
        write_tokens(self.tokens_path, [("alice-tok-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "Alice", "customer")])
        os.mkdir(self.audit_path)  # a directory cannot be opened for append
        _, port = self.start()
        c = Client(port)
        c.login("alice-tok-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
        self.assertEqual(c.book("A", 9), 303)
        bid = self.disk_bookings()[0]["id"]
        self.assertEqual(c.cancel(bid), 500)
        self.assertEqual([b["id"] for b in self.disk_bookings()], [bid])
        self.assertIn('class="yours"', c.page())


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class SubprocessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="e2e_proc_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for name in ("app.py", "booking_core.py"):
            shutil.copy(os.path.join(REPO, name), self.tmp)
        self.tokens_path = os.path.join(self.tmp, "tokens.json")

    def launch(self, port):
        return subprocess.Popen(
            [sys.executable, os.path.join(self.tmp, "app.py"), "--port", str(port)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.tmp)

    def test_entry_point_serves_sign_in(self):
        write_tokens(self.tokens_path, [("alice-tok-aaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "Alice", "customer")])
        port = free_port()
        proc = self.launch(port)
        try:
            deadline = time.time() + 20
            while True:
                try:
                    socket.create_connection(("127.0.0.1", port), timeout=1).close()
                    break
                except OSError:
                    self.assertIsNone(proc.poll(), "server exited early")
                    self.assertLess(time.time(), deadline, "server did not start")
                    time.sleep(0.1)
            status, _, data = Client(port).request("GET", "/")
            self.assertEqual(status, 200)
            self.assertIn('action="/login"', data)
            self.assertIn('name="token"', data)
        finally:
            proc.terminate()
            try:
                proc.communicate(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()

    def test_corrupt_tokens_fails_cleanly(self):
        bad = b"{ this is not json"
        with open(self.tokens_path, "wb") as fh:
            fh.write(bad)
        proc = self.launch(free_port())
        try:
            _, err = proc.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            self.fail("process did not exit")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Error:", err.decode("utf-8", "replace"))
        with open(self.tokens_path, "rb") as fh:
            self.assertEqual(fh.read(), bad)

    def test_short_token_fails_cleanly(self):
        write_tokens(self.tokens_path, [("short", "Alice", "customer")])
        with open(self.tokens_path, "rb") as fh:
            before = fh.read()
        proc = self.launch(free_port())
        try:
            _, err = proc.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            self.fail("process did not exit")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Error:", err.decode("utf-8", "replace"))
        with open(self.tokens_path, "rb") as fh:
            self.assertEqual(fh.read(), before)

    def test_missing_tokens_fails_cleanly(self):
        proc = self.launch(free_port())
        try:
            _, err = proc.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            self.fail("process did not exit")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("Error:", err.decode("utf-8", "replace"))
        self.assertFalse(os.path.exists(self.tokens_path))


if __name__ == "__main__":
    unittest.main()
