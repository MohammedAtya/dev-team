"""Room booking web app (Python 3 standard library only)."""

import argparse
import datetime
import html
import os
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from booking_store import (MAX_NAME, ROOMS, SLOTS, BookingStore,
                           has_bad_name_chars, name_is_blank)

MAX_BODY = 4096

DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
             "Saturday", "Sunday")
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December")

# code -> (role, text). Booked/cancelled texts are formatted with room/slot.
MESSAGES = {
    "booked": ("status", "Booked Room {room}, {label}."),
    "cancelled": ("status", "Cancelled Room {room}, {label}."),
    "conflict": ("alert", "Slot already booked by someone else."),
    "nothing": ("alert", "Nothing to cancel: that slot is already free."),
    "stale": ("alert", "The page is out of date, please reload."),
    "name_empty": ("alert", "Please enter a name."),
    "name_long": ("alert",
                  "Name must be %d characters or fewer." % MAX_NAME),
    "name_ctrl": ("alert", "Name contains invalid characters."),
    "invalid": ("alert", "Invalid room or time slot."),
    "error": ("alert", "Could not save the booking, please try again."),
    "length_missing": ("alert", "Request is missing its length."),
    "length_bad": ("alert", "Request length is invalid."),
    "too_large": ("alert", "Request too large."),
}

CSS = (
    'body{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;'
    "font-size:1rem;line-height:1.4;margin:0 auto;padding:16px;"
    "max-width:48rem;color:#1a1a1a;background:#fff}"
    ".wrap{overflow-x:auto}"
    "table{border-collapse:collapse;width:100%}"
    "th,td{border:1px solid #767676;padding:8px 10px;text-align:left;"
    "vertical-align:top}"
    "td.free{background:#f1f8f1}td.booked{background:#fdf1e0}"
    ".state{font-weight:700;display:block}"
    ".msg{padding:8px 12px;border-left:6px solid;font-weight:600}"
    ".ok{background:#e6f4e6;border-color:#1b5e20}"
    ".err{background:#fdeaea;border-color:#8b0000}"
    "input[type=text]{width:100%;max-width:12rem;box-sizing:border-box;"
    "padding:6px;font:inherit}"
    "button{padding:6px 12px;font:inherit;min-height:44px}"
    ":focus{outline:3px solid #0050b3;outline-offset:2px}"
    ".vh{position:absolute;width:1px;height:1px;overflow:hidden;"
    "clip:rect(0 0 0 0);white-space:nowrap}"
    "@media (max-width:480px){th,td{padding:6px}}"
)


def slot_label(slot):
    """'09:00' -> '09:00-10:00'."""
    hour = int(slot[:2])
    return "%s-%02d:00" % (slot, hour + 1)


def human_date(iso):
    d = datetime.date.fromisoformat(iso)
    return "%s %d %s %d" % (DAY_NAMES[d.weekday()], d.day,
                            MONTH_NAMES[d.month - 1], d.year)


def esc(text):
    return html.escape(str(text), quote=True)


def message_html(code, room=None, slot=None):
    """Return the message paragraph for a code, or '' if unknown/invalid."""
    entry = MESSAGES.get(code)
    if entry is None:
        return ""
    role, template = entry
    if code in ("booked", "cancelled"):
        if room not in ROOMS or slot not in SLOTS:
            return ""
        text = template.format(room=room, label=slot_label(slot))
    else:
        text = template
    cls = "ok" if role == "status" else "err"
    return '<p role="%s" class="msg %s">%s</p>' % (role, cls, esc(text))


def render_page(date_iso, day, message=""):
    parts = []
    parts.append(
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>Room booking - %s</title>\n<style>%s</style>\n</head>\n"
        "<body>\n<main>\n<h1>Room booking</h1>\n"
        '<p>Today: <time datetime="%s">%s</time> (%s)</p>\n'
        % (esc(date_iso), CSS, esc(date_iso), esc(human_date(date_iso)),
           esc(date_iso)))
    if message:
        parts.append(message + "\n")
    parts.append(
        '<div class="wrap">\n<table>\n<caption>Bookings for %s, rooms A and '
        "B</caption>\n<thead><tr><th scope=\"col\">Time</th>" % esc(date_iso))
    for room in ROOMS:
        parts.append('<th scope="col">Room %s</th>' % esc(room))
    parts.append("</tr></thead>\n<tbody>\n")
    for slot in SLOTS:
        label = slot_label(slot)
        parts.append('<tr><th scope="row">%s</th>\n' % esc(label))
        for room in ROOMS:
            holder = day.get(room, {}).get(slot)
            hidden = (
                '<input type="hidden" name="room" value="%s">'
                '<input type="hidden" name="slot" value="%s">'
                '<input type="hidden" name="date" value="%s">'
                % (esc(room), esc(slot), esc(date_iso)))
            if holder is None:
                nid = "n-%s-%s" % (room, slot.replace(":", ""))
                parts.append(
                    '<td class="free"><span class="state">Free</span>'
                    '<form method="post" action="/book">%s'
                    '<label class="vh" for="%s">Your name for Room %s, '
                    '%s</label>'
                    '<input id="%s" name="name" type="text" maxlength="%d" '
                    'required autocomplete="off">'
                    '<button type="submit">Book</button></form></td>\n'
                    % (hidden, esc(nid), esc(room), esc(label), esc(nid),
                       MAX_NAME))
            else:
                parts.append(
                    '<td class="booked"><span class="state">Booked</span> '
                    "by <strong>%s</strong>"
                    '<form method="post" action="/cancel">%s'
                    '<button type="submit" aria-label="Cancel Room %s, %s">'
                    "Cancel</button></form></td>\n"
                    % (esc(holder), hidden, esc(room), esc(label)))
        parts.append("</tr>\n")
    parts.append("</tbody>\n</table>\n</div>\n</main>\n</body>\n</html>\n")
    return "".join(parts)


class Handler(BaseHTTPRequestHandler):
    server_version = "RoomBooking"
    sys_version = ""

    def version_string(self):
        return self.server_version
    timeout = 15  # seconds; slow or partial requests cannot hold a thread
    CSP = ("default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
           "frame-ancestors 'none'; base-uri 'none'")

    def log_message(self, format, *args):
        if getattr(self.server, "verbose", False):
            super().log_message(format, *args)

    # ---- helpers -------------------------------------------------------
    def _send(self, status, body, content_type="text/html; charset=utf-8",
              headers=(), close=False):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if content_type.startswith("text/html"):
            self.send_header("Content-Security-Policy", self.CSP)
        for name, value in headers:
            self.send_header(name, value)
        if close:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _redirect(self, params):
        query = urllib.parse.urlencode(params)
        self.send_response(303)
        self.send_header("Location", "/?" + query)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def _error_page(self, status, code, close=False):
        """Render the page directly with a 4xx status and a message."""
        today = self.server.today_func()
        day = self.server.store.list_day(today)
        body = render_page(today, day, message_html(code))
        self._send(status, body, close=close)

    def _plain(self, status, text, headers=()):
        self._send(status, text, "text/plain; charset=utf-8", headers)

    ALLOWED = {"/": "GET, HEAD", "/book": "POST", "/cancel": "POST"}

    def _host_ok(self):
        port = self.server.server_address[1]
        hosts = self.headers.get_all("Host") or []
        if len(hosts) != 1:
            return False
        host = hosts[0].strip().lower()
        allowed = {"127.0.0.1:%d" % port, "localhost:%d" % port}
        if port == 80:
            allowed |= {"127.0.0.1", "localhost"}
        return host in allowed

    def _origin_ok(self):
        origins = self.headers.get_all("Origin") or []
        if not origins:
            return True
        if len(origins) != 1:
            return False
        origin = origins[0]
        port = self.server.server_address[1]
        return origin.strip().lower() in ("http://127.0.0.1:%d" % port,
                                          "http://localhost:%d" % port)

    def _route(self):
        if not self._host_ok():
            self._plain(400, "Bad Host header.", [("Connection", "close")])
            self.close_connection = True
            return None
        path = urllib.parse.urlsplit(self.path).path
        allow = self.ALLOWED.get(path)
        if allow is None:
            self._plain(404, "Not found.")
            return None
        if self.command not in allow.split(", "):
            self._plain(405, "Method not allowed.", [("Allow", allow)])
            return None
        return path

    # ---- methods -------------------------------------------------------
    def do_GET(self):
        path = self._route()
        if path is None:
            return
        query = urllib.parse.urlsplit(self.path).query
        qs = urllib.parse.parse_qs(query, keep_blank_values=True)
        first = lambda k: (qs.get(k) or [None])[0]
        message = message_html(first("msg"), first("room"), first("slot"))
        today = self.server.today_func()
        day = self.server.store.list_day(today)
        self._send(200, render_page(today, day, message))

    def do_POST(self):
        path = self._route()
        if path is None:
            return
        if not self._origin_ok():
            self._plain(403, "Forbidden.", [("Connection", "close")])
            self.close_connection = True
            return
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            self._error_page(411, "length_missing", close=True)
            return
        try:
            if not raw_len.strip().isdigit():
                raise ValueError
            length = int(raw_len.strip())
        except ValueError:
            self._error_page(400, "length_bad", close=True)
            return
        if length > MAX_BODY:
            self._error_page(413, "too_large", close=True)
            return
        body = self.rfile.read(length)
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            self._error_page(400, "invalid")
            return
        try:
            parsed = urllib.parse.parse_qs(text, keep_blank_values=True,
                                           errors="strict")
        except (UnicodeDecodeError, ValueError):
            self._error_page(400, "invalid")
            return
        form = {k: v[0] for k, v in parsed.items() if v}
        if path == "/book":
            self._book(form)
        else:
            self._cancel(form)

    def _check_common(self, form, needed):
        """Return an error code or None."""
        if any(f not in form for f in needed):
            return "invalid"
        if form["room"] not in ROOMS or form["slot"] not in SLOTS:
            return "invalid"
        if form["date"] != self.server.today_func():
            return "stale"
        return None

    def _book(self, form):
        err = self._check_common(form, ("room", "slot", "date", "name"))
        if err is None:
            name = form["name"].strip()
            if name_is_blank(name):
                err = "name_empty"
            elif len(name) > MAX_NAME:
                err = "name_long"
            elif has_bad_name_chars(name):
                err = "name_ctrl"
        if err:
            self._redirect({"msg": err})
            return
        room, slot = form["room"], form["slot"]
        result = self.server.store.book(form["date"], room, slot, name)
        if result.status == "ok":
            self._redirect({"msg": "booked", "room": room, "slot": slot})
        elif result.status == "conflict":
            self._redirect({"msg": "conflict"})
        elif result.status == "invalid":
            self._redirect({"msg": "invalid"})
        else:
            self._redirect({"msg": "error"})

    def _cancel(self, form):
        err = self._check_common(form, ("room", "slot", "date"))
        if err:
            self._redirect({"msg": err})
            return
        room, slot = form["room"], form["slot"]
        result = self.server.store.cancel(form["date"], room, slot)
        if result.status == "ok":
            self._redirect({"msg": "cancelled", "room": room, "slot": slot})
        elif result.status == "not_found":
            self._redirect({"msg": "nothing"})
        elif result.status == "invalid":
            self._redirect({"msg": "invalid"})
        else:
            self._redirect({"msg": "error"})

    def do_PUT(self):
        # Any non-GET/POST method: _route answers 404 or 405 (with Allow).
        self._route()

    def do_HEAD(self):
        path = self._route()
        if path is not None:
            self.do_GET()

    do_DELETE = do_PATCH = do_OPTIONS = do_PUT


class BookingServer(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # default 5 drops SYNs under bursts of clients


def make_server(host, port, store, today_func=None):
    if today_func is None:
        def today_func():
            return datetime.date.today().isoformat()
    server = BookingServer((host, port), Handler)
    server.daemon_threads = True
    server.store = store
    server.today_func = today_func
    server.verbose = False
    return server


def main(argv=None, ready=None):
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="Room booking web app")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--data", default=os.path.join(here, "bookings.json"))
    args = parser.parse_args(argv)
    try:
        store = BookingStore(args.data)
    except OSError as exc:
        print("Cannot use data file %s: %s"
              % (args.data, exc.strerror or exc), file=sys.stderr)
        raise SystemExit(1)
    try:
        server = make_server("127.0.0.1", args.port, store)
    except OSError as exc:
        print("Cannot start server on 127.0.0.1:%d: %s"
              % (args.port, exc.strerror or exc), file=sys.stderr)
        raise SystemExit(1)
    server.verbose = True
    print("Room booking running at http://127.0.0.1:%d/"
          % server.server_address[1], flush=True)
    if ready is not None:
        ready(server)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
