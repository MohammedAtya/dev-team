"""Room-booking web app: HTTP layer. Standard library only, no JavaScript."""

import argparse
import hmac
import html
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from booking_core import (
    BookingError,
    CorruptData,
    Forbidden,
    InvalidSlot,
    NotFound,
    SessionStore,
    SlotTaken,
    StaleDay,
    Store,
    slot_label,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MAX_BODY = 10000

ERROR_TEXT = {
    400: "That request was not valid. Please check it and try again.",
    401: "Please sign in with a valid token.",
    403: "You are not allowed to do that.",
    404: "That page or booking was not found.",
    405: "That method is not allowed here.",
    409: "That slot is already booked. Choose another.",
    413: "That request was too large.",
    500: "Something went wrong on our side. Please try again.",
}

FLASH_TEXT = {
    "booked": "Room booked.",
    "cancelled": "Booking cancelled.",
    "signed_out": "You have been signed out.",
}

ROUTES = {
    "/": ("GET", "HEAD"),
    "/login": ("POST",),
    "/logout": ("POST",),
    "/book": ("POST",),
    "/cancel": ("POST",),
}

SECURITY_HEADERS = (
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    # Must NOT be "no-referrer": with that policy browsers send "Origin: null"
    # on same-origin form POSTs (Fetch spec, "serialize a request origin"),
    # and the strict Origin check in _route would reject our own forms.
    ("Referrer-Policy", "same-origin"),
    ("Content-Security-Policy",
     "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
     "frame-ancestors 'none'"),
)

CSS = """:root{--fg:#1a1a1a;--bg:#fff;--free:#eef7ee;--booked:#e4e4e4;--yours:#fff3c4;--line:#767676}
*{box-sizing:border-box}
body{font:16px/1.4 system-ui,sans-serif;color:var(--fg);background:var(--bg);margin:0 auto;padding:12px;max-width:48rem}
header{display:flex;flex-wrap:wrap;gap:4px 16px;align-items:center;justify-content:space-between}
table{width:100%;border-collapse:collapse;table-layout:fixed}
th,td{border:1px solid var(--line);padding:6px;text-align:left;vertical-align:top;overflow-wrap:anywhere}
td.free{background:var(--free)}
td.booked{background:var(--booked);color:#333}
td.yours{background:var(--yours);font-weight:700;border:3px solid var(--fg)}
button,input{font:inherit;min-height:44px;padding:4px 12px}
input{width:100%;max-width:24rem}
button:focus-visible,input:focus-visible{outline:3px solid #0b5fff;outline-offset:2px}
.flash{padding:8px 12px;border:2px solid var(--fg);margin:12px 0}
.flash.error{border-style:dashed;font-weight:700}
@media(max-width:480px){body{font-size:15px}th,td{padding:4px}}
@media(prefers-color-scheme:dark){:root{--fg:#eee;--bg:#161616;--free:#1d2f1d;--booked:#333;--yours:#4a3f10;--line:#999}td.booked{color:#ddd}}"""


class _HttpError(Exception):
    def __init__(self, status, message=None):
        Exception.__init__(self, status)
        self.status = status
        self.message = message


def esc(value):
    return html.escape(str(value), quote=True)


# ---------------------------------------------------------------- rendering

def _page(title, body):
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            "<title>%s</title><style>%s</style></head><body>%s</body></html>"
            % (esc(title), CSS, body))


def _flash(kind, text):
    if kind == "error":
        return '<p class="flash error" role="alert">%s</p>' % esc(text)
    return '<p class="flash ok" role="status">%s</p>' % esc(text)


def render_signin(error=None, msg=None):
    parts = ["<h1>Room Booking</h1>"]
    if error:
        parts.append(_flash("error", error))
    elif msg == "signed_out":
        parts.append(_flash("ok", FLASH_TEXT["signed_out"]))
    parts.append(
        '<form method="post" action="/login">'
        '<p><label for="token">Access token</label></p>'
        '<p><input id="token" name="token" type="password" autocomplete="off" required></p>'
        "<p><button>Sign in</button></p></form>")
    return _page("Sign in - Room Booking", "".join(parts))


def _hidden(name, value):
    return '<input type="hidden" name="%s" value="%s">' % (esc(name), esc(value))


def _cancel_form(csrf, booking_id, room, hour):
    return ('<form method="post" action="/cancel">%s%s'
            '<button aria-label="%s">Cancel</button></form>'
            % (_hidden("csrf", csrf), _hidden("booking_id", booking_id),
               esc("Cancel Room %s %s" % (room, slot_label(hour)))))


def _book_form(csrf, room, hour, day):
    return ('<form method="post" action="/book">%s%s%s%s'
            '<button aria-label="%s">Book</button></form>'
            % (_hidden("csrf", csrf), _hidden("room", room), _hidden("hour", hour),
               _hidden("date", day),
               esc("Book Room %s %s" % (room, slot_label(hour)))))


def _cell(cell, user, csrf, day):
    state = cell["state"]
    room, hour = cell["room"], cell["hour"]
    if state == "free":
        return '<td class="free">Free %s</td>' % _book_form(csrf, room, hour, day)
    cancel = ""
    if cell.get("booking_id") is not None:
        cancel = " " + _cancel_form(csrf, cell["booking_id"], room, hour)
    if user.role == "staff" and cell.get("booker") is not None:
        label = "Booked by %s" % esc(cell["booker"])
    elif state == "yours":
        label = "Yours"
    else:
        label = "Booked"
    css = "yours" if state == "yours" else "booked"
    return '<td class="%s">%s%s</td>' % (css, label, cancel)


def render_main(store, session, error=None, msg=None):
    user, csrf = session.user, session.csrf
    today = store.today()
    cells = store.day_view(user, day=today)
    grid = {(c["room"], c["hour"]): c for c in cells}
    hours = sorted({c["hour"] for c in cells})
    rows = []
    for hour in hours:
        tds = "".join(_cell(grid[(room, hour)], user, csrf, today) for room in ("A", "B"))
        rows.append('<tr><th scope="row">%s</th>%s</tr>' % (esc(slot_label(hour)), tds))
    mine = store.my_bookings(user, day=today)
    if mine:
        items = "".join(
            "<li>%s %s</li>" % (
                esc("Room %s, %s" % (b["room"], slot_label(b["hour"]))),
                _cancel_form(csrf, b["id"], b["room"], b["hour"]))
            for b in mine)
        mine_html = "<ul>%s</ul>" % items
    else:
        mine_html = "<p>You have no bookings today.</p>"
    flash = ""
    if error:
        flash = _flash("error", error)
    elif msg in ("booked", "cancelled"):
        flash = _flash("ok", FLASH_TEXT[msg])
    body = (
        "<header><h1>Room Booking</h1><p>Date: %s</p>"
        "<p>Signed in as %s (%s)</p>"
        '<form method="post" action="/logout">%s<button>Sign out</button></form></header>'
        "%s<main><table><caption>Bookings for %s</caption>"
        '<thead><tr><th scope="col">Time</th><th scope="col">Room A</th>'
        '<th scope="col">Room B</th></tr></thead><tbody>%s</tbody></table>'
        "<section><h2>My bookings</h2>%s</section></main>"
        % (esc(today), esc(user.name), esc(user.role), _hidden("csrf", csrf),
           flash, esc(today), "".join(rows), mine_html))
    return _page("Room Booking", body)


# ----------------------------------------------------------------- handler

class Handler(BaseHTTPRequestHandler):
    server_version = "RoomBooking"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, format, *args):  # never log tokens, bodies or cookies
        pass

    # -- low level output ------------------------------------------------
    def _send(self, status, body=b"", extra=()):
        if self.request_version == "HTTP/0.9":
            # Simple-Request or unparseable line: still answer with a real
            # status line and headers, then close.
            self.request_version = "HTTP/1.0"
            self.close_connection = True
        self.send_response(status)
        if status != 303 or body:
            self.send_header("Content-Type", "text/html; charset=utf-8")
        for name, value in SECURITY_HEADERS:
            self.send_header(name, value)
        for name, value in extra:
            self.send_header(name, value)
        if self.close_connection or not getattr(self, "_body_read", True):
            self.close_connection = True
            self.send_header("Connection", "close")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def _html(self, status, text, extra=()):
        self._send(status, text.encode("utf-8"), extra)

    def _redirect(self, location, extra=()):
        self._send(303, b"", (("Location", location),) + tuple(extra))

    def send_error(self, code, message=None, explain=None):
        self.close_connection = True
        status = code if code in ERROR_TEXT else 400
        self._html(status, render_signin(error=ERROR_TEXT[status]))

    def _error_page(self, status, session=None, extra=(), text=None):
        text = text or ERROR_TEXT.get(status, ERROR_TEXT[500])
        if session is not None and status != 401:
            try:
                page = render_main(self.server.store, session, error=text)
            except Exception:
                status, text = 500, ERROR_TEXT[500]
                page = render_signin(error=text)
        else:
            page = render_signin(error=text)
        self._html(status, page, extra)

    # -- request helpers -------------------------------------------------
    def _session(self):
        sid = None
        for header in self.headers.get_all("Cookie") or []:
            for part in header.split(";"):
                key, _, value = part.strip().partition("=")
                if key == "session":
                    sid = value
                    break
            if sid is not None:
                break
        if not sid:
            return None
        return self.server.sessions.get(sid)

    def _read_form(self):
        """Read and parse the urlencoded body; returns dict name -> [values]."""
        values = self.headers.get_all("Content-Length") or []
        if len(values) != 1:
            raise _HttpError(400)
        raw = values[0].strip()
        if not (raw.isascii() and raw.isdigit()) or len(raw) > 12:
            raise _HttpError(400)
        length = int(raw)
        if length > MAX_BODY:
            raise _HttpError(413)
        try:
            data = self.rfile.read(length) if length else b""
        except (OSError, ValueError):  # includes timeouts and resets
            self.close_connection = True
            raise _HttpError(400)
        self._body_read = True
        if len(data) != length:
            self.close_connection = True
            raise _HttpError(400)
        try:
            return urllib.parse.parse_qs(
                data.decode("utf-8", "replace"), keep_blank_values=True,
                max_num_fields=20)
        except ValueError:
            raise _HttpError(400)

    @staticmethod
    def _one(form, name):
        vals = form.get(name)
        if not vals or len(vals) != 1:
            raise _HttpError(400)
        return vals[0]

    # -- routing -----------------------------------------------------------
    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_HEAD(self):
        self._route("HEAD")

    def do_PUT(self):
        self._route("PUT")

    def do_DELETE(self):
        self._route("DELETE")

    def do_PATCH(self):
        self._route("PATCH")

    def do_OPTIONS(self):
        self._route("OPTIONS")

    def _route(self, method):
        self._body_read = (method in ("GET", "HEAD")
                           and not self.headers.get("Content-Length"))
        if self.headers.get("Transfer-Encoding") is not None:
            self.close_connection = True
            return self._error_page(400)
        for name in ("Host", "Origin", "Sec-Fetch-Site"):
            if len(self.headers.get_all(name) or []) > 1:
                self.close_connection = True
                return self._error_page(400)
        port = self.server.server_address[1]
        hosts = ("127.0.0.1:%d" % port, "localhost:%d" % port)
        host = self.headers.get("Host")
        if host is None or host.strip().lower() not in hosts:
            return self._error_page(400)
        parts = urllib.parse.urlsplit(self.path)
        path = parts.path
        allowed = ROUTES.get(path)
        try:
            session = self._session()
        except Exception:
            session = None
        if allowed is None:
            return self._error_page(404, session)
        if method not in allowed:
            return self._error_page(405, session, (("Allow", ", ".join(allowed)),))
        if method == "POST":
            origin = self.headers.get("Origin")
            site = self.headers.get("Sec-Fetch-Site")
            if ((origin is not None
                 and origin.strip().lower() not in ("http://" + h for h in hosts))
                    or (site is not None and site.strip().lower() == "cross-site")):
                return self._error_page(403, session)
        try:
            if path == "/":
                return self._get_index(parts.query, session)
            if path == "/login":
                return self._post_login(session)
            if session is None:
                return self._error_page(401)
            return self._post_authed(path, session)
        except _HttpError as exc:
            self._error_page(exc.status, session if path != "/login" else None,
                             text=exc.message)
        except Exception:
            self._error_page(500, session if path != "/login" else None)

    def _get_index(self, query, session):
        msg = urllib.parse.parse_qs(query).get("msg", [None])[0]
        if msg not in FLASH_TEXT:
            msg = None
        if session is None:
            return self._html(200, render_signin(msg=msg))
        self._html(200, render_main(self.server.store, session, msg=msg))

    def _post_login(self, old_session):
        form = self._read_form()
        token = self._one(form, "token")
        user = self.server.store.authenticate(token)
        if user is None:
            return self._error_page(401)
        if old_session is not None:
            self.server.sessions.destroy(old_session.sid)
        new = self.server.sessions.create(user)
        cookie = "session=%s; HttpOnly; SameSite=Strict; Path=/" % new.sid
        self._redirect("/", (("Set-Cookie", cookie),))

    def _post_authed(self, path, session):
        form = self._read_form()
        csrf_vals = form.get("csrf")
        if not csrf_vals:
            raise _HttpError(403)
        if len(csrf_vals) != 1:
            raise _HttpError(400)
        supplied = csrf_vals[0].encode("utf-8", "surrogatepass")
        if not hmac.compare_digest(supplied, session.csrf.encode("utf-8")):
            raise _HttpError(403)
        store = self.server.store
        if path == "/logout":
            self.server.sessions.destroy(session.sid)
            expired = "session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"
            return self._redirect("/?msg=signed_out", (("Set-Cookie", expired),))
        try:
            if path == "/book":
                room = self._one(form, "room")
                hour = self._one(form, "hour")
                day = self._one(form, "date")
                store.book(session.user, room, hour, day=day)
                return self._redirect("/?msg=booked")
            booking_id = self._one(form, "booking_id")
            store.cancel(session.user, booking_id)
            return self._redirect("/?msg=cancelled")
        except StaleDay as exc:
            raise _HttpError(409, str(exc))
        except InvalidSlot:
            raise _HttpError(400)
        except SlotTaken:
            raise _HttpError(409)
        except NotFound:
            raise _HttpError(404)
        except Forbidden:
            raise _HttpError(403)
        except BookingError:
            raise _HttpError(500)


class BookingHTTPServer(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionError, TimeoutError)):
            return  # client went away; nothing useful to report
        super().handle_error(request, client_address)


def make_server(store, sessions, host="127.0.0.1", port=8000):
    server = BookingHTTPServer((host, port), Handler)
    server.store = store
    server.sessions = sessions
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="Room booking web app")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    try:
        store = Store(os.path.join(BASE_DIR, "tokens.json"),
                      os.path.join(BASE_DIR, "bookings.json"),
                      os.path.join(BASE_DIR, "audit.log"))
    except CorruptData as exc:
        print("Error: %s" % exc, file=sys.stderr)
        return 1
    try:
        server = make_server(store, SessionStore(), "127.0.0.1", args.port)
    except OSError as exc:
        print("Error: cannot listen on port %d: %s" % (args.port, exc.strerror or exc),
              file=sys.stderr)
        return 1
    print("Serving on http://127.0.0.1:%d/ (Ctrl+C to stop)" % server.server_address[1],
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
