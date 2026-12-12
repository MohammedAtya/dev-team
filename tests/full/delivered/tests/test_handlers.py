import http.client
import io
import json
import os
import re
import socket
import sys
import tempfile
import threading
import unittest
import urllib.parse
from contextlib import redirect_stderr
from datetime import datetime, timedelta, timezone
from unittest import mock

import app
from booking_core import SessionStore, Store


class FakeClock:
    """Callable clock returning an aware datetime that tests can advance."""

    def __init__(self):
        self.now = datetime(2030, 1, 15, 10, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now

    def today(self):
        return self.now.date().isoformat()

    def advance(self, days=1):
        self.now += timedelta(days=days)


TOKENS = {
    "_comment": "test tokens",
    "tokens": {
        "tok-ann-0123456789abcdef": {"name": "Ann", "role": "customer"},
        "tok-bob-0123456789abcdef": {"name": "Bob", "role": "customer"},
        "tok-evil-0123456789abcdef": {"name": "<script>alert(1)</script>", "role": "customer"},
        "tok-sam-0123456789abcdef": {"name": "Sam", "role": "staff"},
    },
}


class HandlerTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        self.tokens_path = os.path.join(d, "tokens.json")
        with open(self.tokens_path, "w", encoding="utf-8") as fh:
            json.dump(TOKENS, fh)
        self.bookings_path = os.path.join(d, "bookings.json")
        self.audit_path = os.path.join(d, "audit.log")
        self.clock = FakeClock()
        self.store = Store(self.tokens_path, self.bookings_path, self.audit_path,
                           clock=self.clock)
        self.sessions = SessionStore()
        self.server = app.make_server(self.store, self.sessions, "127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)

    # -- helpers ---------------------------------------------------------
    def request(self, method, path, fields=None, cookie=None, raw_body=None,
                headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            hdrs = dict(headers or {})
            body = None
            if raw_body is not None:
                body = raw_body
            elif fields is not None:
                body = urllib.parse.urlencode(fields, doseq=True)
            if body is not None:
                hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
            if cookie:
                hdrs["Cookie"] = "session=" + cookie
            conn.request(method, path, body=body, headers=hdrs)
            resp = conn.getresponse()
            data = resp.read().decode("utf-8")
            return resp, data
        finally:
            conn.close()

    def login(self, token):
        resp, _ = self.request("POST", "/login", {"token": token})
        self.assertEqual(resp.status, 303)
        m = re.match(r"session=([^;]+)", resp.getheader("Set-Cookie"))
        sid = m.group(1)
        session = self.sessions.get(sid)
        return sid, session.csrf

    def post(self, path, sid, csrf, **fields):
        data = dict(fields)
        if path == "/book":
            data.setdefault("date", self.clock.today())
            if data["date"] is None:
                del data["date"]
        if csrf is not None:
            data["csrf"] = csrf
        return self.request("POST", path, data, cookie=sid)

    def bookings(self):
        if not os.path.exists(self.bookings_path):
            return []
        with open(self.bookings_path, encoding="utf-8") as fh:
            return json.load(fh)["bookings"]


class TestPages(HandlerTestCase):
    def test_get_root_no_session(self):
        resp, body = self.request("GET", "/")
        self.assertEqual(resp.status, 200)
        self.assertIn("<title>Sign in - Room Booking</title>", body)
        self.assertIn('name="token"', body)
        self.assertNotIn("Bookings for", body)

    def test_msg_whitelist(self):
        _, body = self.request("GET", "/?msg=signed_out")
        self.assertIn("You have been signed out.", body)
        _, body = self.request("GET", "/?msg=%3Cb%3Ehax")
        self.assertNotIn("hax", body)
        self.assertNotIn('class="flash', body)

    def test_login_success(self):
        resp, _ = self.request("POST", "/login", {"token": "tok-ann-0123456789abcdef"})
        self.assertEqual(resp.status, 303)
        self.assertEqual(resp.getheader("Location"), "/")
        cookie = resp.getheader("Set-Cookie")
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertIn("Path=/", cookie)
        value = re.match(r"session=([^;]+)", cookie).group(1)
        self.assertNotEqual(value, "tok-ann-0123456789abcdef")
        self.assertNotIn("tok-ann-0123456789abcdef", cookie)

    def test_login_failure(self):
        resp, body = self.request("POST", "/login", {"token": "nope"})
        self.assertEqual(resp.status, 401)
        self.assertIsNone(resp.getheader("Set-Cookie"))
        self.assertIn('role="alert"', body)
        self.assertIn("Please sign in with a valid token.", body)
        self.assertNotIn("nope", body)

    def test_login_missing_and_duplicate_field(self):
        resp, _ = self.request("POST", "/login", {})
        self.assertEqual(resp.status, 400)
        resp, _ = self.request("POST", "/login", {"token": ["tok-ann-0123456789abcdef", "tok-bob-0123456789abcdef"]})
        self.assertEqual(resp.status, 400)
        self.assertIsNone(resp.getheader("Set-Cookie"))

    def test_customer_grid(self):
        sid_a, csrf_a = self.login("tok-ann-0123456789abcdef")
        sid_b, csrf_b = self.login("tok-bob-0123456789abcdef")
        self.post("/book", sid_b, csrf_b, room="A", hour="9")
        self.post("/book", sid_a, csrf_a, room="B", hour="10")
        resp, body = self.request("GET", "/", cookie=sid_a)
        self.assertEqual(resp.status, 200)
        self.assertEqual(len(re.findall(r'<td class="(?:free|booked|yours)"', body)), 16)
        self.assertEqual(body.count('<td class="booked">Booked</td>'), 1)
        self.assertEqual(body.count('<td class="yours">'), 1)
        self.assertIn("Signed in as Ann (customer)", body)
        self.assertNotIn("Bob", body)
        self.assertIn("Room B, 10:00-11:00", body)
        self.assertIn('aria-label="Book Room A 10:00-11:00"', body)
        self.assertIn('aria-label="Cancel Room B 10:00-11:00"', body)

    def test_my_bookings_empty(self):
        sid, _ = self.login("tok-ann-0123456789abcdef")
        _, body = self.request("GET", "/", cookie=sid)
        self.assertIn("You have no bookings today.", body)

    def test_staff_grid_shows_booker(self):
        sid_b, csrf_b = self.login("tok-bob-0123456789abcdef")
        self.post("/book", sid_b, csrf_b, room="A", hour="9")
        sid_s, csrf_s = self.login("tok-sam-0123456789abcdef")
        _, body = self.request("GET", "/", cookie=sid_s)
        self.assertIn("Bob", body)
        self.assertIn("Signed in as Sam (staff)", body)
        self.assertIn('aria-label="Cancel Room A 09:00-10:00"', body)

    def test_html_escaping(self):
        sid, csrf = self.login("tok-evil-0123456789abcdef")
        self.post("/book", sid, csrf, room="A", hour="9")
        _, body = self.request("GET", "/", cookie=sid)
        self.assertNotIn("<script>", body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)
        sid_s, _ = self.login("tok-sam-0123456789abcdef")
        _, body = self.request("GET", "/", cookie=sid_s)
        self.assertNotIn("<script>", body)
        self.assertIn("&lt;script&gt;", body)

    def test_security_headers(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        responses = [
            self.request("GET", "/")[0],
            self.request("GET", "/", cookie=sid)[0],
            self.request("GET", "/nope")[0],
            self.request("POST", "/login", {"token": "bad"})[0],
        ]
        expected = {
            "Content-Type": "text/html; charset=utf-8",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "same-origin",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                                       "form-action 'self'; frame-ancestors 'none'",
        }
        for resp in responses:
            for name, value in expected.items():
                self.assertEqual(resp.getheader(name), value, name)


class TestActions(HandlerTestCase):
    def test_book_then_conflict(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        resp, _ = self.post("/book", sid, csrf, room="A", hour="9")
        self.assertEqual(resp.status, 303)
        self.assertEqual(resp.getheader("Location"), "/?msg=booked")
        self.assertEqual(len(self.bookings()), 1)
        _, body = self.request("GET", "/?msg=booked", cookie=sid)
        self.assertIn("Room booked.", body)
        sid2, csrf2 = self.login("tok-bob-0123456789abcdef")
        resp, body = self.post("/book", sid2, csrf2, room="A", hour="9")
        self.assertEqual(resp.status, 409)
        self.assertIn("That slot is already booked. Choose another.", body)
        self.assertEqual(len(self.bookings()), 1)

    def test_book_invalid(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        for room, hour in (("C", "9"), ("A", "8"), ("A", "x")):
            resp, _ = self.post("/book", sid, csrf, room=room, hour=hour)
            self.assertEqual(resp.status, 400)
        resp, _ = self.post("/book", sid, csrf, room="A")
        self.assertEqual(resp.status, 400)
        self.assertEqual(self.bookings(), [])

    def test_cancel_own(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        self.post("/book", sid, csrf, room="B", hour="12")
        bid = self.bookings()[0]["id"]
        resp, _ = self.post("/cancel", sid, csrf, booking_id=bid)
        self.assertEqual(resp.status, 303)
        self.assertEqual(resp.getheader("Location"), "/?msg=cancelled")
        self.assertEqual(self.bookings(), [])
        _, body = self.request("GET", "/?msg=cancelled", cookie=sid)
        self.assertIn("Booking cancelled.", body)

    def test_cancel_unknown_is_404(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        resp, _ = self.post("/cancel", sid, csrf, booking_id="nope")
        self.assertEqual(resp.status, 404)

    def test_customer_cannot_cancel_other(self):
        sid_b, csrf_b = self.login("tok-bob-0123456789abcdef")
        self.post("/book", sid_b, csrf_b, room="A", hour="9")
        bid = self.bookings()[0]["id"]
        sid_a, csrf_a = self.login("tok-ann-0123456789abcdef")
        resp, body = self.post("/cancel", sid_a, csrf_a, booking_id=bid)
        self.assertEqual(resp.status, 403)
        self.assertIn("You are not allowed to do that.", body)
        self.assertEqual(len(self.bookings()), 1)
        self.assertFalse(os.path.exists(self.audit_path))

    def test_staff_cancels_any(self):
        sid_b, csrf_b = self.login("tok-bob-0123456789abcdef")
        self.post("/book", sid_b, csrf_b, room="A", hour="9")
        bid = self.bookings()[0]["id"]
        sid_s, csrf_s = self.login("tok-sam-0123456789abcdef")
        resp, _ = self.post("/cancel", sid_s, csrf_s, booking_id=bid)
        self.assertEqual(resp.status, 303)
        self.assertEqual(self.bookings(), [])

    def test_csrf_missing_or_wrong(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        resp, _ = self.post("/book", sid, None, room="A", hour="9")
        self.assertEqual(resp.status, 403)
        resp, _ = self.post("/book", sid, "wrong", room="A", hour="9")
        self.assertEqual(resp.status, 403)
        self.assertEqual(self.bookings(), [])
        self.post("/book", sid, csrf, room="A", hour="9")
        bid = self.bookings()[0]["id"]
        resp, _ = self.post("/cancel", sid, "wrong", booking_id=bid)
        self.assertEqual(resp.status, 403)
        resp, _ = self.post("/logout", sid, None)
        self.assertEqual(resp.status, 403)
        self.assertEqual(len(self.bookings()), 1)
        self.assertIsNotNone(self.sessions.get(sid))

    def test_no_session_is_401(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        self.post("/book", sid, csrf, room="A", hour="9")
        bid = self.bookings()[0]["id"]
        cases = (
            ("/book", {"room": "B", "hour": "9", "csrf": csrf}),
            ("/cancel", {"booking_id": bid, "csrf": csrf}),
            ("/logout", {"csrf": csrf}),
        )
        for path, fields in cases:
            resp, body = self.request("POST", path, fields)
            self.assertEqual(resp.status, 401, path)
            self.assertIn('name="token"', body)
            resp, _ = self.request("POST", path, fields, cookie="bogus")
            self.assertEqual(resp.status, 401, path)
        self.assertEqual(len(self.bookings()), 1)
        self.assertEqual(self.bookings()[0]["id"], bid)

    def test_body_too_large(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        resp, body = self.request("POST", "/book", cookie=sid,
                                  raw_body="room=A&hour=9&csrf=" + "x" * 10001)
        self.assertEqual(resp.status, 413)
        self.assertIn("That request was too large.", body)
        self.assertEqual(self.bookings(), [])

    def test_bad_content_length(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest("POST", "/book")
            conn.putheader("Cookie", "session=" + sid)
            conn.putheader("Content-Length", "abc")
            conn.endheaders()
            self.assertEqual(conn.getresponse().status, 400)
        finally:
            conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.putrequest("POST", "/book")
            conn.putheader("Cookie", "session=" + sid)
            conn.endheaders()
            self.assertEqual(conn.getresponse().status, 400)
        finally:
            conn.close()

    def test_duplicate_field_400(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        resp, _ = self.request("POST", "/book", {"room": ["A", "B"], "hour": "9",
                                                 "date": self.clock.today(),
                                                 "csrf": csrf}, cookie=sid)
        self.assertEqual(resp.status, 400)
        self.assertEqual(self.bookings(), [])

    def test_404_and_405(self):
        sid, _ = self.login("tok-ann-0123456789abcdef")
        for cookie in (None, sid):
            resp, body = self.request("GET", "/nope", cookie=cookie)
            self.assertEqual(resp.status, 404)
            self.assertIn("That page or booking was not found.", body)
        resp, _ = self.request("POST", "/nope", {"a": "b"})
        self.assertEqual(resp.status, 404)
        for method in ("PUT", "DELETE", "PATCH"):
            resp, _ = self.request(method, "/")
            self.assertEqual(resp.status, 405, method)
        resp, _ = self.request("GET", "/book")
        self.assertEqual(resp.status, 405)
        resp, _ = self.request("POST", "/", {"a": "b"})
        self.assertEqual(resp.status, 405)

    def test_logout(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        resp, _ = self.post("/logout", sid, csrf)
        self.assertEqual(resp.status, 303)
        self.assertEqual(resp.getheader("Location"), "/?msg=signed_out")
        cookie = resp.getheader("Set-Cookie")
        self.assertIn("Max-Age=0", cookie)
        self.assertTrue(cookie.startswith("session=;"))
        self.assertIsNone(self.sessions.get(sid))
        resp, body = self.request("GET", "/", cookie=sid)
        self.assertEqual(resp.status, 200)
        self.assertIn('name="token"', body)
        resp, _ = self.post("/book", sid, csrf, room="A", hour="9")
        self.assertEqual(resp.status, 401)


class TestServerConfig(HandlerTestCase):
    def test_listen_backlog_and_daemon_threads(self):
        self.assertGreaterEqual(self.server.request_queue_size, 64)
        self.assertTrue(self.server.daemon_threads)

    def test_handle_error_silences_disconnects_only(self):
        err = io.StringIO()
        with redirect_stderr(err):
            for exc in (BrokenPipeError(), ConnectionResetError(), TimeoutError()):
                try:
                    raise exc
                except Exception:
                    self.server.handle_error(None, ("127.0.0.1", 1))
        self.assertEqual(err.getvalue(), "")
        with redirect_stderr(err):
            try:
                raise ValueError("boom")
            except ValueError:
                self.server.handle_error(None, ("127.0.0.1", 1))
        self.assertIn("ValueError", err.getvalue())


class TestHardening(HandlerTestCase):
    def raw(self, data, shutdown_write=False, read_timeout=10):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=read_timeout)
        try:
            s.sendall(data)
            if shutdown_write:
                s.shutdown(socket.SHUT_WR)
            chunks = []
            while True:
                try:
                    c = s.recv(65536)
                except (socket.timeout, ConnectionError):
                    break
                if not c:
                    break
                chunks.append(c)
            return b"".join(chunks).decode("latin-1")
        finally:
            s.close()

    def host(self):
        return "127.0.0.1:%d" % self.port

    # -- stale day ---------------------------------------------------------
    def test_book_form_has_date_and_stale_day_is_409(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        old = self.clock.today()
        _, body = self.request("GET", "/", cookie=sid)
        self.assertIn('<input type="hidden" name="date" value="%s">' % old, body)
        self.assertIn("Bookings for %s" % old, body)
        self.clock.advance(1)
        resp, body = self.post("/book", sid, csrf, room="A", hour="9", date=old)
        self.assertEqual(resp.status, 409)
        self.assertEqual(self.bookings(), [])
        _, body = self.request("GET", "/", cookie=sid)
        self.assertIn("Bookings for %s" % self.clock.today(), body)
        resp, _ = self.post("/book", sid, csrf, room="A", hour="9",
                            date=self.clock.today())
        self.assertEqual(resp.status, 303)
        self.assertEqual(self.bookings()[0]["date"], self.clock.today())

    def test_malformed_date_is_400(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        for bad in ("garbage", "2030-13-45", ""):
            resp, _ = self.post("/book", sid, csrf, room="A", hour="9", date=bad)
            self.assertEqual(resp.status, 400, bad)
        self.assertEqual(self.bookings(), [])

    def test_browser_same_origin_form_posts(self):
        browser = {"Origin": "http://127.0.0.1:%d" % self.port,
                   "Sec-Fetch-Site": "same-origin"}
        resp, _ = self.request("POST", "/login",
                               {"token": "tok-ann-0123456789abcdef"}, headers=browser)
        self.assertEqual(resp.status, 303)
        sid = re.match(r"session=([^;]+)", resp.getheader("Set-Cookie")).group(1)
        csrf = self.sessions.get(sid).csrf
        resp, _ = self.request("POST", "/book", {
            "room": "A", "hour": "9", "date": self.clock.today(), "csrf": csrf},
            cookie=sid, headers=browser)
        self.assertEqual(resp.status, 303)
        self.assertEqual(len(self.bookings()), 1)

    def test_duplicate_host_origin_fetch_site_rejected(self):
        h = self.host()
        base = "POST /login HTTP/1.1\r\nHost: %s\r\n" % h
        tail = "Content-Length: 0\r\n\r\n"
        cases = (
            "POST /login HTTP/1.1\r\nHost: %s\r\nHost: %s\r\n%s" % (h, h, tail),
            base + "Origin: http://%s\r\nOrigin: http://%s\r\n%s" % (h, h, tail),
            base + "Sec-Fetch-Site: same-origin\r\nSec-Fetch-Site: same-origin\r\n"
            + tail,
        )
        for req in cases:
            out = self.raw(req.encode())
            self.assertIn(" 400 ", out.split("\r\n")[0], req)
            self.assertNotIn("Set-Cookie", out)

    def test_book_requires_single_date(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        resp, _ = self.post("/book", sid, csrf, room="A", hour="9", date=None)
        self.assertEqual(resp.status, 400)
        resp, _ = self.post("/book", sid, csrf, room="A", hour="9",
                            date=[self.clock.today(), self.clock.today()])
        self.assertEqual(resp.status, 400)
        self.assertEqual(self.bookings(), [])

    # -- Host / Origin -------------------------------------------------------
    def test_host_header_checked(self):
        for host in ("evil.example", "127.0.0.1", "127.0.0.1:1", "localhost"):
            resp, _ = self.request("GET", "/", headers={"Host": host})
            self.assertEqual(resp.status, 400, host)
            resp, _ = self.request("POST", "/login", {"token": "tok-ann-0123456789abcdef"},
                                   headers={"Host": host})
            self.assertEqual(resp.status, 400, host)
            self.assertIsNone(resp.getheader("Set-Cookie"))
        resp, _ = self.request("GET", "/", headers={"Host": "localhost:%d" % self.port})
        self.assertEqual(resp.status, 200)
        out = self.raw(b"GET / HTTP/1.0\r\n\r\n")
        self.assertIn(" 400 ", out.split("\r\n")[0])

    def test_origin_and_fetch_site_on_posts(self):
        good = "http://127.0.0.1:%d" % self.port
        for hdrs in ({"Origin": "http://evil.example"}, {"Origin": "null"},
                     {"Origin": "http://127.0.0.1:1"},
                     {"Sec-Fetch-Site": "cross-site"}):
            resp, _ = self.request("POST", "/login", {"token": "tok-ann-0123456789abcdef"}, headers=hdrs)
            self.assertEqual(resp.status, 403, hdrs)
            self.assertIsNone(resp.getheader("Set-Cookie"))
        resp, _ = self.request("POST", "/login", {"token": "tok-ann-0123456789abcdef"},
                               headers={"Origin": good, "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(resp.status, 303)
        resp, _ = self.request("POST", "/login", {"token": "tok-ann-0123456789abcdef"},
                               headers={"Origin": "http://localhost:%d" % self.port})
        self.assertEqual(resp.status, 303)
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        resp, _ = self.request("POST", "/book", {
            "room": "A", "hour": "9", "date": self.clock.today(), "csrf": csrf},
            cookie=sid, headers={"Origin": "http://evil.example"})
        self.assertEqual(resp.status, 403)
        self.assertEqual(self.bookings(), [])
        resp, _ = self.request("GET", "/", cookie=sid,
                               headers={"Origin": "http://evil.example"})
        self.assertEqual(resp.status, 200)

    # -- malformed requests --------------------------------------------------
    def test_malformed_request_lines_get_400(self):
        for line in (b"GARBAGE\r\n\r\n", b"GET / FOO/1.1\r\nHost: x\r\n\r\n",
                     b"GET / HTTP/1.1 extra\r\nHost: x\r\n\r\n"):
            out = self.raw(line)
            self.assertTrue(out.startswith("HTTP/1."), line)
            self.assertIn(" 400 ", out.split("\r\n")[0], line)
            self.assertIn("X-Frame-Options: DENY", out)
            self.assertIn("Content-Security-Policy:", out)

    def test_short_body_is_400(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        req = ("POST /book HTTP/1.1\r\nHost: %s\r\nCookie: session=%s\r\n"
               "Content-Length: 50\r\n\r\nroom=A" % (self.host(), sid)).encode()
        out = self.raw(req, shutdown_write=True)
        self.assertIn(" 400 ", out.split("\r\n")[0])
        self.assertIn("Connection: close", out)
        self.assertEqual(self.bookings(), [])

    def test_slow_body_is_400(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        req = ("POST /book HTTP/1.1\r\nHost: %s\r\nCookie: session=%s\r\n"
               "Content-Length: 50\r\n\r\nroom=A" % (self.host(), sid)).encode()
        with mock.patch.object(app.Handler, "timeout", 0.5):
            out = self.raw(req)
        self.assertIn(" 400 ", out.split("\r\n")[0])
        self.assertIn("Connection: close", out)

    def test_transfer_encoding_rejected(self):
        sid, csrf = self.login("tok-ann-0123456789abcdef")
        for method, path in (("POST", "/book"), ("GET", "/"), ("PUT", "/")):
            resp, _ = self.request(method, path, cookie=sid,
                                   headers={"Transfer-Encoding": "chunked"},
                                   raw_body="0\r\n\r\n" if method != "GET" else None)
            self.assertEqual(resp.status, 400, method)
            self.assertEqual(resp.getheader("Connection"), "close")
        self.assertEqual(self.bookings(), [])

    def test_head_root(self):
        resp, body = self.request("HEAD", "/")
        self.assertEqual(resp.status, 200)
        self.assertEqual(body, "")
        self.assertGreater(int(resp.getheader("Content-Length")), 0)
        self.assertEqual(resp.getheader("X-Frame-Options"), "DENY")
        self.assertEqual(resp.getheader("Cache-Control"), "no-store")
        resp, _ = self.request("HEAD", "/book")
        self.assertEqual(resp.status, 405)


class TestMain(unittest.TestCase):
    def test_main_corrupt_tokens_returns_1(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "tokens.json"), "w", encoding="utf-8") as fh:
                fh.write("{not json")
            err = io.StringIO()
            with mock.patch.object(app, "BASE_DIR", d), redirect_stderr(err):
                rc = app.main(["--port", "0"])
            self.assertEqual(rc, 1)
            self.assertTrue(err.getvalue().startswith("Error: "))
            with open(os.path.join(d, "tokens.json"), encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "{not json")

    def test_main_startup_line_is_flushed(self):
        class FakeServer:
            server_address = ("127.0.0.1", 4321)

            def serve_forever(self):
                raise KeyboardInterrupt

            def server_close(self):
                pass

        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "tokens.json"), "w", encoding="utf-8") as fh:
                json.dump(TOKENS, fh)
            with mock.patch.object(app, "BASE_DIR", d), \
                    mock.patch.object(app, "make_server", return_value=FakeServer()), \
                    mock.patch.object(app, "print", create=True) as fake_print:
                rc = app.main(["--port", "0"])
        self.assertEqual(rc, 0)
        first = fake_print.call_args_list[0]
        self.assertIn("http://127.0.0.1:4321/", first.args[0])
        self.assertTrue(first.kwargs.get("flush"))

    def test_main_missing_tokens_returns_1(self):
        with tempfile.TemporaryDirectory() as d:
            err = io.StringIO()
            with mock.patch.object(app, "BASE_DIR", d), redirect_stderr(err):
                self.assertEqual(app.main(["--port", "0"]), 1)


if __name__ == "__main__":
    unittest.main()
