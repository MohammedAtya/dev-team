"""HTTP-level tests: in-process ThreadingHTTPServer on port 0."""

import ast
import contextlib
import http.client
import io
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app  # noqa: E402
import booking_store  # noqa: E402
from booking_store import BookingStore  # noqa: E402

TODAY = "2026-12-13"
BOOKED_LOC = "/?msg=booked&room=A&slot=09%3A00"
LOC_CONFLICT = "/?msg=conflict"


class HttpTestCase(unittest.TestCase):
    def start(self, path=None, today=TODAY):
        """Start a store + server on a fresh/given file. Returns (store, port)."""
        if path is None:
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            path = os.path.join(tmp.name, "bookings.json")
        store = BookingStore(path)
        server = app.make_server("127.0.0.1", 0, store, today_func=lambda: today)
        thread = threading.Thread(
            target=lambda: server.serve_forever(poll_interval=0.01),
            daemon=True)
        thread.start()

        def stop():
            server.shutdown()
            server.server_close()
            thread.join(5)
        self.addCleanup(stop)
        self.path = path
        self.store = store
        self.port = server.server_address[1]
        return store, self.port

    def setUp(self):
        self.start()

    def req(self, method, path, body=None, headers=None, port=None):
        conn = http.client.HTTPConnection("127.0.0.1", port or self.port,
                                          timeout=10)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            data = resp.read().decode("utf-8", "replace")
            return resp.status, resp, data
        finally:
            conn.close()

    def post(self, path, fields, port=None):
        body = urllib.parse.urlencode(fields)
        return self.req("POST", path, body,
                        {"Content-Type": "application/x-www-form-urlencoded"},
                        port)

    def book(self, room="A", slot="09:00", name="Alice", date=TODAY):
        return self.post("/book", {"room": room, "slot": slot, "name": name,
                                   "date": date})

    def cancel(self, room="A", slot="09:00", date=TODAY):
        return self.post("/cancel", {"room": room, "slot": slot, "date": date})

    def follow(self, resp):
        loc = resp.getheader("Location")
        self.assertIsNotNone(loc)
        status, _, page = self.req("GET", loc)
        self.assertEqual(status, 200)
        return page

    def assert_no_state(self):
        self.assertEqual(self.store.list_day(TODAY), {"A": {}, "B": {}})

    def assert_alive(self):
        status, _, page = self.req("GET", "/")
        self.assertEqual(status, 200)
        return page


class PageTests(HttpTestCase):
    def test_ac1_get_root(self):
        status, resp, page = self.req("GET", "/")
        self.assertEqual(status, 200)
        self.assertEqual(resp.getheader("Content-Type"),
                         "text/html; charset=utf-8")
        self.assertEqual(resp.getheader("Cache-Control"), "no-store")
        self.assertEqual(resp.getheader("X-Content-Type-Options"), "nosniff")
        self.assertEqual(int(resp.getheader("Content-Length")),
                         len(page.encode("utf-8")))
        self.assertIn(TODAY, page)
        self.assertIn("Sunday 13 December 2026", page)
        self.assertIn('<html lang="en">', page)
        self.assertEqual(page.count("<h1>"), 1)
        self.assertNotIn('role="status"', page)
        self.assertNotIn('role="alert"', page)

    def test_ac2_sixteen_cells_and_words(self):
        _, _, page = self.req("GET", "/")
        cells = re.findall(r"<td\b.*?</td>", page, re.S)
        self.assertEqual(len(cells), 16)
        for c in cells:
            self.assertIn("Free", c)
            self.assertNotIn("Booked", c)
        self.book("B", "16:00", "Bob")
        _, _, page = self.req("GET", "/")
        cells = re.findall(r"<td\b.*?</td>", page, re.S)
        self.assertEqual(len(cells), 16)
        booked = [c for c in cells if "Booked" in c]
        self.assertEqual(len(booked), 1)
        self.assertIn("<strong>Bob</strong>", booked[0])
        self.assertEqual(len([c for c in cells if "Free" in c]), 15)

    def test_ac14_structure(self):
        self.book("A", "09:00", "Alice")
        _, _, page = self.req("GET", "/")
        self.assertEqual(page.count("<table>"), 1)
        self.assertIn("<caption>", page)
        self.assertEqual(page.count('scope="col"'), 3)
        self.assertEqual(page.count('scope="row"'), 8)
        self.assertIn("<th scope=\"row\">16:00-17:00</th>", page)
        ids = re.findall(r'<input id="([^"]+)"', page)
        self.assertEqual(len(ids), 15)
        self.assertEqual(len(set(ids)), 15)
        for i in ids:
            self.assertIn('<label class="vh" for="%s">' % i, page)
        self.assertIn('aria-label="Cancel Room A, 09:00-10:00"', page)
        self.assertEqual(page.count('maxlength="40"'), 15)

    def test_unknown_message_codes_render_nothing(self):
        for q in ("/?msg=evil", "/?msg=booked", "/?msg=booked&room=C&slot=09:00",
                  "/?msg=booked&room=A&slot=<script>", "/?room=A&slot=09:00",
                  "/?msg=%3Cscript%3E"):
            _, _, page = self.req("GET", q)
            self.assertNotIn("msg ", page.split("<table>")[0], q)
            self.assertNotIn("<script>", page, q)

    def test_message_text_not_echoed(self):
        _, _, page = self.req("GET", "/?msg=conflict&room=%22%3E%3Cb%3E")
        self.assertNotIn("<b>", page)
        self.assertIn("Slot already booked by someone else.", page)


class BookingTests(HttpTestCase):
    def test_ac3_book_redirect_message_once(self):
        status, resp, _ = self.book("A", "09:00", "Alice")
        self.assertEqual(status, 303)
        self.assertEqual(resp.getheader("Location"), BOOKED_LOC)
        page = self.follow(resp)
        self.assertIn("<strong>Alice</strong>", page)
        self.assertEqual(page.count("Booked Room A, 09:00-10:00."), 1)
        self.assertIn('role="status"', page)
        _, _, again = self.req("GET", "/")
        self.assertNotIn("Booked Room A", again)
        self.assertNotIn('role="status"', again)
        self.assertIn("<strong>Alice</strong>", again)
        self.assertEqual(self.store.list_day(TODAY)["A"], {"09:00": "Alice"})

    def test_ac3_name_trimmed(self):
        status, _, _ = self.book(name="  Carol  ")
        self.assertEqual(status, 303)
        self.assertEqual(self.store.list_day(TODAY)["A"]["09:00"], "Carol")

    def test_ac4_conflict_keeps_original(self):
        self.book("A", "10:00", "Alice")
        status, resp, _ = self.book("A", "10:00", "Mallory")
        self.assertEqual(status, 303)
        self.assertEqual(resp.getheader("Location"), LOC_CONFLICT)
        page = self.follow(resp)
        self.assertIn("Slot already booked by someone else.", page)
        self.assertIn('role="alert"', page)
        self.assertIn("<strong>Alice</strong>", page)
        self.assertNotIn("Mallory", page)
        self.assertEqual(self.store.list_day(TODAY)["A"], {"10:00": "Alice"})

    def test_ac6_cancel(self):
        self.book("B", "11:00", "Dave")
        status, resp, _ = self.cancel("B", "11:00")
        self.assertEqual(status, 303)
        self.assertEqual(resp.getheader("Location"),
                         "/?msg=cancelled&room=B&slot=11%3A00")
        page = self.follow(resp)
        self.assertIn("Cancelled Room B, 11:00-12:00.", page)
        self.assertNotIn("Dave", page)
        self.assert_no_state()
        with open(self.path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertNotIn("Dave", json.dumps(data))

    def test_ac6_cancel_free(self):
        status, resp, _ = self.cancel("A", "12:00")
        self.assertEqual(status, 303)
        self.assertEqual(resp.getheader("Location"), "/?msg=nothing")
        page = self.follow(resp)
        self.assertIn("Nothing to cancel: that slot is already free.", page)
        self.assert_no_state()

    def test_ac7_restart(self):
        self.book("A", "13:00", "Erin")
        self.book("B", "14:00", "Frank")
        self.cancel("B", "14:00")
        path = self.path
        store2, port2 = self.start(path=path)
        _, _, page = self.req("GET", "/", port=port2)
        self.assertIn("<strong>Erin</strong>", page)
        self.assertNotIn("Frank", page)
        self.assertEqual(store2.list_day(TODAY)["A"], {"13:00": "Erin"})

    def test_other_days_not_shown(self):
        self.store.book("2026-12-12", "A", "09:00", "Yesterday")
        _, _, page = self.req("GET", "/")
        self.assertNotIn("Yesterday", page)


class InvalidInputTests(HttpTestCase):
    def check_rejected(self, fields, location=None, text=None):
        status, resp, _ = self.post("/book", fields)
        self.assertEqual(status, 303, fields)
        if location:
            self.assertEqual(resp.getheader("Location"), location, fields)
        page = self.follow(resp)
        self.assertIn('role="alert"', page, fields)
        if text:
            self.assertIn(text, page, fields)
        self.assert_no_state()
        self.assert_alive()

    def good(self, **over):
        f = {"room": "A", "slot": "09:00", "name": "Alice", "date": TODAY}
        f.update(over)
        for k in [k for k, v in f.items() if v is None]:
            del f[k]
        return f

    def test_stale_date(self):
        self.check_rejected(self.good(date="2026-12-12"), "/?msg=stale",
                            "The page is out of date, please reload.")
        status, resp, _ = self.post("/cancel", {"room": "A", "slot": "09:00",
                                                "date": "2026-12-14"})
        self.assertEqual((status, resp.getheader("Location")),
                         (303, "/?msg=stale"))

    def test_stale_date_does_not_cancel(self):
        self.book("A", "09:00", "Alice")
        self.post("/cancel", {"room": "A", "slot": "09:00", "date": "1999-01-01"})
        self.assertEqual(self.store.list_day(TODAY)["A"], {"09:00": "Alice"})

    def test_missing_fields(self):
        for field in ("room", "slot", "date", "name"):
            self.check_rejected(self.good(**{field: None}), "/?msg=invalid",
                                "Invalid room or time slot.")
        status, resp, _ = self.post("/cancel", {"room": "A", "date": TODAY})
        self.assertEqual((status, resp.getheader("Location")),
                         (303, "/?msg=invalid"))

    def test_bad_room_and_slot(self):
        for room in ("C", "a", "", "AB"):
            self.check_rejected(self.good(room=room), "/?msg=invalid")
        for slot in ("08:00", "17:00", "abc", "", "9:00"):
            self.check_rejected(self.good(slot=slot), "/?msg=invalid")

    def test_name_cases(self):
        self.check_rejected(self.good(name=""), "/?msg=name_empty",
                            "Please enter a name.")
        self.check_rejected(self.good(name="   \t "), "/?msg=name_empty")
        self.check_rejected(self.good(name="x" * 41), "/?msg=name_long",
                            "Name must be 40 characters or fewer.")
        self.check_rejected(self.good(name="bad\x07name"), "/?msg=name_ctrl",
                            "Name contains invalid characters.")
        self.check_rejected(self.good(name="two\nlines"), "/?msg=name_ctrl")
        self.check_rejected(self.good(name="nul\x00"), "/?msg=name_ctrl")

    def test_name_40_ok(self):
        status, _, _ = self.book(name="x" * 40)
        self.assertEqual(status, 303)
        self.assertEqual(self.store.list_day(TODAY)["A"]["09:00"], "x" * 40)

    def test_invalid_cancel_inputs(self):
        self.book("A", "09:00", "Alice")
        for fields in ({"room": "C", "slot": "09:00", "date": TODAY},
                       {"room": "A", "slot": "08:00", "date": TODAY},
                       {"room": "A", "slot": "abc", "date": TODAY}):
            status, resp, _ = self.post("/cancel", fields)
            self.assertEqual((status, resp.getheader("Location")),
                             (303, "/?msg=invalid"))
        self.assertEqual(self.store.list_day(TODAY)["A"], {"09:00": "Alice"})

    def test_invalid_utf8(self):
        body = b"room=A&slot=09:00&date=" + TODAY.encode() + b"&name=\xff\xfe"
        status, _, page = self.req(
            "POST", "/book", body,
            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 400)
        self.assertIn("role=\"alert\"", page)
        self.assert_no_state()
        # percent-encoded invalid UTF-8 is rejected too
        status, _, _ = self.req(
            "POST", "/book",
            "room=A&slot=09:00&date=%s&name=%%FF" % TODAY,
            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 400)
        self.assert_no_state()
        self.assert_alive()

    def test_missing_or_bad_content_length(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("POST", "/book")
        conn.endheaders()
        resp = conn.getresponse()
        resp.read()
        self.assertIn(resp.status, (400, 411))
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("POST", "/book")
        conn.putheader("Content-Length", "abc")
        conn.endheaders()
        resp = conn.getresponse()
        resp.read()
        self.assertEqual(resp.status, 400)
        conn.close()
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("POST", "/book")
        conn.putheader("Content-Length", "-5")
        conn.endheaders()
        resp = conn.getresponse()
        resp.read()
        self.assertEqual(resp.status, 400)
        conn.close()
        self.assert_no_state()
        self.assert_alive()

    def test_duplicate_fields_first_wins(self):
        body = "room=A&room=B&slot=09:00&date=%s&name=First&name=Second" % TODAY
        status, _, _ = self.req(
            "POST", "/book", body,
            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 303)
        self.assertEqual(self.store.list_day(TODAY)["A"], {"09:00": "First"})

    def test_save_error_message(self):
        original = self.store.book
        self.store.book = lambda *a: booking_store.Result(
            "error", "disk", None)
        try:
            status, resp, _ = self.book()
        finally:
            self.store.book = original
        self.assertEqual((status, resp.getheader("Location")),
                         (303, "/?msg=error"))
        page = self.follow(resp)
        self.assertIn("Could not save the booking, please try again.", page)
        self.assert_no_state()


class EscapingTests(HttpTestCase):
    def test_ac11_script_name(self):
        name = "<script>alert(1)</script>"
        self.book("A", "09:00", name)
        _, _, page = self.req("GET", "/")
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)

    def test_ac11_attribute_breakout(self):
        self.book("B", "10:00", '"><b>x</b>')
        _, _, page = self.req("GET", "/")
        self.assertNotIn("<b>x</b>", page)
        self.assertIn("&quot;&gt;&lt;b&gt;x&lt;/b&gt;", page)
        self.book("A", "11:00", "O'Brien & <i>")
        _, _, page = self.req("GET", "/")
        self.assertIn("O&#x27;Brien &amp; &lt;i&gt;", page)

    def test_booked_message_has_no_name(self):
        status, resp, _ = self.book(name="<img src=x>")
        page = self.follow(resp)
        self.assertNotIn("<img", page)


class ProtocolTests(HttpTestCase):
    def test_ac12_body_too_large(self):
        body = "name=" + "a" * 5000
        status, resp, page = self.req(
            "POST", "/book", body,
            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 413)
        self.assertIn("Request too large.", page)
        self.assertEqual(resp.getheader("Connection"), "close")
        self.assert_no_state()
        self.assert_alive()

    def test_body_exactly_at_cap_is_processed(self):
        pad = "x=" + "a" * (4096 - len("&room=A&slot=09:00&date=" + TODAY
                                     + "&name=Zed") - 2)
        body = pad + "&room=A&slot=09:00&date=" + TODAY + "&name=Zed"
        self.assertEqual(len(body), 4096)
        status, _, _ = self.req(
            "POST", "/book", body,
            {"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(status, 303)

    def test_unknown_paths_404(self):
        for path in ("/nope", "/book/", "/../etc/passwd", "/static/x",
                     "/bookings.json", "/app.py"):
            status, _, _ = self.req("GET", path)
            self.assertEqual(status, 404, path)
        status, _, _ = self.req("POST", "/nope", "a=b")
        self.assertEqual(status, 404)
        self.assert_alive()

    def test_wrong_method_405(self):
        for method in ("PUT", "DELETE", "PATCH"):
            status, resp, _ = self.req(method, "/")
            self.assertEqual(status, 405, method)
            self.assertEqual(resp.getheader("Allow"), "GET, HEAD")
        status, resp, _ = self.req("POST", "/", "a=b")
        self.assertEqual(status, 405)
        self.assertEqual(resp.getheader("Allow"), "GET, HEAD")
        for p in ("/book", "/cancel"):
            status, resp, _ = self.req("GET", p)
            self.assertEqual(status, 405, p)
            self.assertEqual(resp.getheader("Allow"), "POST")
        status, resp, _ = self.req("HEAD", "/book")
        self.assertEqual(status, 405)
        self.assert_no_state()
        self.assert_alive()

    def test_no_file_created_from_request(self):
        self.req("GET", "/..%2f..%2fetc%2fpasswd")
        self.book(name="../../evil")
        files = os.listdir(os.path.dirname(self.path))
        self.assertEqual(files, ["bookings.json"])


FORM = {"Content-Type": "application/x-www-form-urlencoded"}


class HardeningTests(HttpTestCase):
    def test_host_allowlist(self):
        self.book("A", "09:00", "SecretName")
        p = self.port
        for host in ("attacker.example:%d" % p, "attacker.example",
                     "127.0.0.1", "localhost", "127.0.0.1:%d" % (p + 1),
                     "evil.localhost:%d" % p, ""):
            status, resp, page = self.req("GET", "/", headers={"Host": host})
            self.assertEqual(status, 400, host)
            self.assertEqual(page, "Bad Host header.")
            self.assertNotIn("SecretName", page)
        for host in ("localhost:%d" % p, "127.0.0.1:%d" % p,
                     "LocalHost:%d" % p):
            status, _, page = self.req("GET", "/", headers={"Host": host})
            self.assertEqual(status, 200, host)
            self.assertIn("SecretName", page)

    def test_host_checked_for_all_methods(self):
        bad = {"Host": "attacker.example"}
        for method, path in (("POST", "/book"), ("POST", "/cancel"),
                             ("PUT", "/"), ("GET", "/nope"), ("HEAD", "/")):
            status, _, _ = self.req(method, path, "a=b" if method == "POST"
                                    else None, bad)
            self.assertEqual(status, 400, (method, path))
        self.assert_no_state()

    def test_missing_host_rejected(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("GET", "/", skip_host=True)
        conn.endheaders()
        resp = conn.getresponse()
        resp.read()
        conn.close()
        self.assertEqual(resp.status, 400)

    def test_origin_check(self):
        p = self.port
        body = urllib.parse.urlencode({"room": "A", "slot": "09:00",
                                       "name": "Eve", "date": TODAY})
        for origin in ("http://evil.example", "null",
                       "http://127.0.0.1", "https://127.0.0.1:%d" % p):
            status, _, _ = self.req("POST", "/book", body,
                                    dict(FORM, Origin=origin))
            self.assertEqual(status, 403, origin)
            self.assert_no_state()
        status, _, _ = self.req("POST", "/cancel", body,
                                dict(FORM, Origin="http://evil.example"))
        self.assertEqual(status, 403)
        for name in ("127.0.0.1", "localhost"):
            self.setUp()
            origin = "http://%s:%d" % (name, self.port)
            status, resp, _ = self.req(
                "POST", "/book", body, dict(FORM, Origin=origin))
            self.assertEqual(status, 303, origin)
            self.assertEqual(self.store.list_day(TODAY)["A"], {"09:00": "Eve"})
        self.assert_alive()

    def test_slow_partial_body_times_out(self):
        original = app.Handler.timeout
        app.Handler.timeout = 0.5
        try:
            _, port = self.start()
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.putrequest("POST", "/book")
            conn.putheader("Content-Length", "100")
            conn.endheaders()
            conn.send(b"room=A")
            conn.sock.settimeout(5)
            try:
                resp = conn.getresponse()
                resp.read()
            except (http.client.HTTPException, OSError):
                pass  # disconnected without a response
            else:
                self.fail("unexpected response %d" % resp.status)
            conn.close()
        finally:
            app.Handler.timeout = original
        self.assert_no_state()
        self.assert_alive()

    def test_default_timeout_set(self):
        self.assertEqual(app.Handler.timeout, 15)

    def test_csp_header(self):
        _, resp, _ = self.req("GET", "/")
        csp = resp.getheader("Content-Security-Policy")
        self.assertEqual(
            csp, "default-src 'none'; style-src 'unsafe-inline'; "
            "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        _, _, page = self.req("GET", "/")
        self.assertNotIn("http://", page.replace("http://127.0.0.1", ""))
        self.assertNotIn("<script", page)
        self.assertNotIn("<link", page)

    def test_no_version_banner(self):
        _, resp, _ = self.req("GET", "/")
        server = resp.getheader("Server")
        self.assertNotIn("Python", server)
        self.assertNotIn("BaseHTTP", server)
        self.assertNotRegex(server, r"\d")
        self.assertEqual(server, "RoomBooking")

    def test_missing_length_message(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("POST", "/book")
        conn.endheaders()
        resp = conn.getresponse()
        page = resp.read().decode()
        conn.close()
        self.assertEqual(resp.status, 411)
        self.assertIn("Request is missing its length.", page)
        self.assertNotIn("Invalid room", page)

    def test_head_root(self):
        self.book("A", "09:00", "Alice")
        s1, r1, page = self.req("GET", "/")
        s2, r2, body = self.req("HEAD", "/")
        self.assertEqual((s1, s2), (200, 200))
        self.assertEqual(body, "")
        for h in ("Content-Type", "Content-Length", "Cache-Control",
                  "Content-Security-Policy", "X-Content-Type-Options"):
            self.assertEqual(r1.getheader(h), r2.getheader(h), h)
        for p in ("/book", "/cancel"):
            self.assertEqual(self.req("HEAD", p)[0], 405)

    def raw(self, method, path, headers, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest(method, path, skip_host=True)
        for k, v in headers:
            conn.putheader(k, v)
        conn.endheaders(body)
        resp = conn.getresponse()
        data = resp.read().decode()
        conn.close()
        return resp.status, data

    def test_duplicate_host_rejected_both_orders(self):
        self.book("A", "09:00", "SecretName")
        good = "127.0.0.1:%d" % self.port
        for hosts in ((good, "attacker.example"), ("attacker.example", good),
                      (good, good)):
            status, data = self.raw("GET", "/",
                                    [("Host", h) for h in hosts])
            self.assertEqual(status, 400, hosts)
            self.assertEqual(data, "Bad Host header.")

    def test_duplicate_origin_rejected_both_orders(self):
        good = "http://127.0.0.1:%d" % self.port
        host = ("Host", "127.0.0.1:%d" % self.port)
        body = urllib.parse.urlencode({"room": "A", "slot": "09:00",
                                       "name": "Eve", "date": TODAY})
        for origins in ((good, "http://evil.example"),
                        ("http://evil.example", good), (good, good)):
            headers = [host, ("Content-Length", str(len(body)))]
            headers += [("Origin", o) for o in origins]
            status, _ = self.raw("POST", "/book", headers, body.encode())
            self.assertEqual(status, 403, origins)
            self.assert_no_state()

    def test_main_unreadable_data_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as cm:
                    app.main(["--port", "0", "--data", tmp])
            self.assertEqual(cm.exception.code, 1)
            line = err.getvalue()
            self.assertTrue(line.startswith("Cannot use data file " + tmp))
            self.assertEqual(line.count("\n"), 1)
            self.assertNotIn("Traceback", line)
            self.assertEqual(os.listdir(tmp), [])

    def test_joiner_only_names_are_blank(self):
        for name in ("\u200c", "\u200d\u200d", " \u200c "):
            status, resp, _ = self.book(name=name)
            self.assertEqual(status, 303)
            self.assertEqual(resp.getheader("Location"), "/?msg=name_empty")
            self.assertIn("Please enter a name.", self.follow(resp))
            self.assert_no_state()
        status, _, _ = self.book(name="a\u200db")
        self.assertEqual(status, 303)
        self.assertEqual(self.store.list_day(TODAY)["A"]["09:00"],
                         "a\u200db")

    def test_main_port_in_use(self):
        import socket
        with tempfile.TemporaryDirectory() as tmp:
            sock = socket.socket()
            self.addCleanup(sock.close)
            sock.bind(("127.0.0.1", 0))
            sock.listen(1)
            port = sock.getsockname()[1]
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                with self.assertRaises(SystemExit) as cm:
                    app.main(["--port", str(port), "--data",
                              os.path.join(tmp, "b.json")])
            self.assertEqual(cm.exception.code, 1)
            line = err.getvalue()
            self.assertTrue(line.startswith(
                "Cannot start server on 127.0.0.1:%d: " % port), line)
            self.assertEqual(line.count("\n"), 1)
            self.assertNotIn("Traceback", line)

    def test_zwnj_zwj_names_accepted(self):
        for room, slot, name in (("A", "09:00", "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645"),
                                 ("B", "10:00", "Sam \U0001f468\u200d\U0001f4bb")):
            status, resp, _ = self.book(room, slot, name)
            self.assertEqual(status, 303)
            self.assertEqual(resp.getheader("Location"),
                             "/?msg=booked&room=%s&slot=%s" % (
                                 room, urllib.parse.quote(slot, safe="")))
            self.assertEqual(self.store.list_day(TODAY)[room][slot], name)
        _, _, page = self.req("GET", "/")
        self.assertIn("<strong>\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645</strong>", page)
        self.assertIn("Sam \U0001f468\u200d\U0001f4bb", page)

    def test_format_control_names_rejected(self):
        for name in ("a\u202eb", "\u200bhidden", "x\u200b"):
            status, resp, _ = self.book(name=name)
            self.assertEqual(status, 303)
            self.assertEqual(resp.getheader("Location"), "/?msg=name_ctrl")
            page = self.follow(resp)
            self.assertIn("Name contains invalid characters.", page)
            self.assert_no_state()


class RaceTests(HttpTestCase):
    THREADS = 24
    ROUNDS = 10

    def test_ac5_http_race(self):
        for rnd in range(self.ROUNDS):
            store, port = self.start()
            barrier = threading.Barrier(self.THREADS)
            results = [None] * self.THREADS
            errors = []

            def worker(i):
                try:
                    body = urllib.parse.urlencode(
                        {"room": "A", "slot": "09:00", "date": TODAY,
                         "name": "User%d" % i})
                    conn = http.client.HTTPConnection("127.0.0.1", port,
                                                      timeout=20)
                    conn.connect()
                    barrier.wait(20)
                    conn.request("POST", "/book", body, {
                        "Content-Type": "application/x-www-form-urlencoded"})
                    resp = conn.getresponse()
                    resp.read()
                    results[i] = (resp.status, resp.getheader("Location"))
                    conn.close()
                except Exception as exc:  # pragma: no cover
                    errors.append(repr(exc))

            threads = [threading.Thread(target=worker, args=(i,))
                       for i in range(self.THREADS)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(30)
            self.assertEqual(errors, [], "round %d" % rnd)
            ok = [r for r in results if r == (303, BOOKED_LOC)]
            conflict = [r for r in results if r == (303, LOC_CONFLICT)]
            self.assertEqual(len(ok), 1, "round %d: %r" % (rnd, results))
            self.assertEqual(len(conflict), self.THREADS - 1)
            day = store.list_day(TODAY)
            self.assertEqual(len(day["A"]), 1)
            self.assertEqual(day["B"], {})
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(len(data["bookings"][TODAY]["A"]), 1)
            self.assertEqual(day["A"]["09:00"],
                             data["bookings"][TODAY]["A"]["09:00"])


class MainTests(unittest.TestCase):
    def test_main_serves_and_stops_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = os.path.join(tmp, "b.json")
            started = threading.Event()
            box = {}

            def ready(server):
                box["server"] = server
                started.set()

            def run():
                with contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()):
                    app.main(["--port", "0", "--data", data], ready=ready)

            t = threading.Thread(target=run, daemon=True)
            t.start()
            self.assertTrue(started.wait(10))
            server = box["server"]
            port = server.server_address[1]
            self.assertEqual(server.server_address[0], "127.0.0.1")
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.request("GET", "/")
            resp = conn.getresponse()
            self.assertEqual(resp.status, 200)
            resp.read()
            conn.close()
            server.shutdown()
            t.join(10)
            self.assertFalse(t.is_alive())
            self.assertEqual(os.listdir(tmp) in ([], ["b.json"]), True)

    def test_default_today_is_local_date(self):
        import datetime
        with tempfile.TemporaryDirectory() as tmp:
            store = BookingStore(os.path.join(tmp, "b.json"))
            server = app.make_server("127.0.0.1", 0, store)
            try:
                self.assertTrue(server.daemon_threads)
                self.assertEqual(server.today_func(),
                                 datetime.date.today().isoformat())
            finally:
                server.server_close()

    def test_unsupported_host_option(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                app.main(["--host", "0.0.0.0"])


class ImportScanTests(unittest.TestCase):
    def test_ac13_stdlib_only(self):
        allowed = set(sys.stdlib_module_names) | {"booking_store"}
        for fname in ("app.py", "booking_store.py"):
            with open(os.path.join(ROOT, fname), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    self.assertEqual(node.level, 0, fname)
                    mods = [node.module]
                else:
                    continue
                for m in mods:
                    self.assertIn(m.split(".")[0], allowed, (fname, m))


if __name__ == "__main__":
    unittest.main()
