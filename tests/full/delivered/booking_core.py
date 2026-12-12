"""Room-booking core: storage, validation, authorization and sessions.

Standard library only; no HTTP code lives here.
"""

import hmac
import json
import os
import secrets
import tempfile
import threading
import time
from dataclasses import dataclass
from datetime import date as _date
from datetime import datetime

ROOMS = ("A", "B")
HOURS = tuple(range(9, 17))
ROLES = ("customer", "staff")
MIN_TOKEN_LENGTH = 20
MAX_SESSIONS_PER_USER = 20

_BOOKING_KEYS = {"id", "room", "date", "hour", "user_name", "created_at"}


def slot_label(hour):
    return "%02d:00-%02d:00" % (hour, hour + 1)


@dataclass(frozen=True)
class User:
    name: str
    role: str


class BookingError(Exception):
    """Base class; str(e) is a safe human-readable message."""


class InvalidSlot(BookingError):
    pass


class SlotTaken(BookingError):
    pass


class NotFound(BookingError):
    pass


class Forbidden(BookingError):
    pass


class StaleDay(BookingError):
    pass


class CorruptData(BookingError):
    pass


class StorageError(BookingError):
    pass


def _default_clock():
    return datetime.now().astimezone()


def _read_json(path, what):
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        raise
    except OSError as exc:
        raise CorruptData("Cannot read %s (%s): %s" % (what, path, exc.strerror or exc))
    try:
        return json.loads(raw.decode("utf-8"))
    except RecursionError:
        raise CorruptData("%s (%s) is nested too deeply" % (what, path))
    except Exception as exc:
        raise CorruptData("%s (%s) is not valid UTF-8 JSON: %s" % (what, path, exc))


def _load_tokens(path):
    where = "tokens file %s" % path
    try:
        data = _read_json(path, "tokens file")
    except FileNotFoundError:
        raise CorruptData("Missing %s" % where)
    if not isinstance(data, dict):
        raise CorruptData("Invalid %s: top level must be an object" % where)
    extra = set(data) - {"_comment", "tokens"}
    if extra:
        raise CorruptData("Invalid %s: unexpected key %r" % (where, sorted(extra)[0]))
    if "_comment" in data and not isinstance(data["_comment"], str):
        raise CorruptData("Invalid %s: _comment must be a string" % where)
    tokens = data.get("tokens")
    if not isinstance(tokens, dict):
        raise CorruptData("Invalid %s: 'tokens' must be an object" % where)
    result = {}
    names = set()
    for token, entry in tokens.items():
        if not isinstance(token, str) or not token.strip():
            raise CorruptData("Invalid %s: tokens must be non-empty strings" % where)
        if token != token.strip():
            raise CorruptData(
                "Invalid %s: tokens must not have leading or trailing whitespace"
                % where)
        if len(token) < MIN_TOKEN_LENGTH:
            raise CorruptData("Invalid %s: tokens must be at least %d characters"
                              % (where, MIN_TOKEN_LENGTH))
        if not isinstance(entry, dict) or set(entry) != {"name", "role"}:
            raise CorruptData(
                "Invalid %s: each token needs exactly 'name' and 'role'" % where)
        name, role = entry["name"], entry["role"]
        if not isinstance(name, str) or not name.strip():
            raise CorruptData("Invalid %s: names must be non-empty strings" % where)
        if not isinstance(role, str) or role not in ROLES:
            raise CorruptData(
                "Invalid %s: role must be 'customer' or 'staff'" % where)
        if name in names:
            raise CorruptData("Invalid %s: duplicate name %r" % (where, name))
        names.add(name)
        result[token] = User(name=name, role=role)
    return result


def _validate_booking(b, where, index):
    prefix = "Invalid %s: booking #%d" % (where, index)
    if not isinstance(b, dict) or set(b) != _BOOKING_KEYS:
        raise CorruptData("%s must be an object with fields %s"
                          % (prefix, ", ".join(sorted(_BOOKING_KEYS))))
    for key in ("id", "room", "date", "user_name", "created_at"):
        if not isinstance(b[key], str) or not b[key]:
            raise CorruptData("%s: field %r must be a non-empty string" % (prefix, key))
    if b["room"] not in ROOMS:
        raise CorruptData("%s: unknown room" % prefix)
    h = b["hour"]
    if isinstance(h, bool) or not isinstance(h, int) or h not in HOURS:
        raise CorruptData("%s: hour must be an integer in %d..%d"
                          % (prefix, HOURS[0], HOURS[-1]))
    try:
        d = _date.fromisoformat(b["date"])
    except ValueError:
        raise CorruptData("%s: date is not YYYY-MM-DD" % prefix)
    if d.isoformat() != b["date"]:
        raise CorruptData("%s: date is not YYYY-MM-DD" % prefix)
    try:
        datetime.fromisoformat(b["created_at"])
    except ValueError:
        raise CorruptData("%s: created_at is not ISO 8601" % prefix)


def _load_bookings(path):
    where = "bookings file %s" % path
    try:
        data = _read_json(path, "bookings file")
    except FileNotFoundError:
        return []
    if (not isinstance(data, dict) or set(data) != {"version", "bookings"}
            or isinstance(data["version"], bool) or data["version"] != 1
            or not isinstance(data["bookings"], list)):
        raise CorruptData(
            "Invalid %s: expected {\"version\": 1, \"bookings\": [...]}" % where)
    ids = set()
    slots = set()
    result = []
    for i, b in enumerate(data["bookings"]):
        _validate_booking(b, where, i)
        if b["id"] in ids:
            raise CorruptData("Invalid %s: duplicate booking id" % where)
        key = (b["date"], b["room"], b["hour"])
        if key in slots:
            raise CorruptData("Invalid %s: duplicate slot %s room %s hour %d"
                              % ((where,) + key))
        ids.add(b["id"])
        slots.add(key)
        result.append(dict(b))
    return result


def _parse_slot(room, hour):
    if not isinstance(room, str) or room not in ROOMS:
        raise InvalidSlot("Unknown room.")
    if isinstance(hour, bool):
        raise InvalidSlot("Invalid hour.")
    if isinstance(hour, str):
        if not (hour and hour.isascii() and hour.isdigit() and len(hour) <= 4):
            raise InvalidSlot("Invalid hour.")
        hour = int(hour)
    elif not isinstance(hour, int):
        raise InvalidSlot("Invalid hour.")
    if hour not in HOURS:
        raise InvalidSlot("Hour must be between %d and %d."
                          % (HOURS[0], HOURS[-1]))
    return room, hour


class Store:
    def __init__(self, tokens_path, bookings_path, audit_path, clock=None):
        self._tokens_path = str(tokens_path)
        self._bookings_path = str(bookings_path)
        self._audit_path = str(audit_path)
        self._clock = clock or _default_clock
        self._lock = threading.Lock()
        self._tokens = _load_tokens(self._tokens_path)
        self._bookings = _load_bookings(self._bookings_path)

    # -- helpers ---------------------------------------------------------
    def authenticate(self, token):
        if not isinstance(token, str):
            return None
        probe = token.encode("utf-8", "surrogatepass")
        found = None
        for known, user in self._tokens.items():
            if hmac.compare_digest(probe, known.encode("utf-8", "surrogatepass")):
                found = user
        return found

    def today(self):
        return self._clock().date().isoformat()

    def _write_bookings(self, bookings):
        payload = json.dumps({"version": 1, "bookings": bookings},
                             indent=2, ensure_ascii=True) + "\n"
        directory = os.path.dirname(os.path.abspath(self._bookings_path))
        tmp = None
        try:
            fd, tmp = tempfile.mkstemp(dir=directory, prefix=".bookings-",
                                       suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self._bookings_path)
            tmp = None
            try:  # best effort: make the rename itself durable
                dfd = os.open(directory, os.O_RDONLY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            except OSError:
                pass
        except OSError as exc:
            raise StorageError("Could not save bookings: %s"
                               % (exc.strerror or "storage error"))
        finally:
            if tmp is not None:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

    # -- views -----------------------------------------------------------
    def day_view(self, user, day=None):
        today = day if day is not None else self.today()
        with self._lock:
            by_slot = {(b["room"], b["hour"]): dict(b)
                       for b in self._bookings if b["date"] == today}
        cells = []
        for room in ROOMS:
            for hour in HOURS:
                b = by_slot.get((room, hour))
                cell = {"room": room, "hour": hour, "label": slot_label(hour),
                        "state": "free", "booking_id": None, "booker": None}
                if b is not None:
                    own = b["user_name"] == user.name
                    cell["state"] = "yours" if own else "booked"
                    if own or user.role == "staff":
                        cell["booking_id"] = b["id"]
                    if user.role == "staff":
                        cell["booker"] = b["user_name"]
                cells.append(cell)
        return cells

    def my_bookings(self, user, day=None):
        today = day if day is not None else self.today()
        with self._lock:
            mine = [dict(b) for b in self._bookings
                    if b["date"] == today and b["user_name"] == user.name]
        mine.sort(key=lambda b: (b["hour"], ROOMS.index(b["room"])))
        return mine

    # -- mutations -------------------------------------------------------
    def book(self, user, room, hour, day=None):
        room, hour = _parse_slot(room, hour)
        if day is not None:
            try:
                valid = (isinstance(day, str)
                         and _date.fromisoformat(day).isoformat() == day)
            except ValueError:
                valid = False
            if not valid:
                raise InvalidSlot("Invalid date.")
        with self._lock:
            now = self._clock()
            today = now.date().isoformat()
            if day is not None and day != today:
                raise StaleDay("The date has changed. Reload the page and try again.")
            for b in self._bookings:
                if b["date"] == today and b["room"] == room and b["hour"] == hour:
                    raise SlotTaken("That slot is already booked.")
            ids = {b["id"] for b in self._bookings}
            new_id = secrets.token_hex(8)
            while new_id in ids:
                new_id = secrets.token_hex(8)
            booking = {"id": new_id, "room": room, "date": today, "hour": hour,
                       "user_name": user.name, "created_at": now.isoformat()}
            self._write_bookings(self._bookings + [booking])
            # Commit to memory only after the file write succeeded.
            self._bookings.append(booking)
            return dict(booking)

    @staticmethod
    def _audit_rollback(fd, offset, written):
        if fd is None or offset is None or written == 0:
            return
        try:
            if os.fstat(fd).st_size == offset + written:
                os.ftruncate(fd, offset)
                os.fsync(fd)
        except OSError:
            pass

    def cancel(self, user, booking_id):
        with self._lock:
            target = None
            if isinstance(booking_id, str):
                for b in self._bookings:
                    if b["id"] == booking_id:
                        target = b
                        break
            if target is None:
                raise NotFound("Booking not found.")
            if user.role != "staff" and target["user_name"] != user.name:
                raise Forbidden("You can only cancel your own bookings.")
            line = json.dumps({
                "timestamp": self._clock().isoformat(),
                "actor": {"name": user.name, "role": user.role},
                "booking_id": target["id"],
                "room": target["room"],
                "date": target["date"],
                "hour": target["hour"],
                "slot": slot_label(target["hour"]),
                "booked_by": target["user_name"],
            })
            data = (line + "\n").encode("utf-8")
            # Goal: every audit line corresponds to a completed cancel.
            # The audit fd stays open for the whole cancel. If the audit write
            # or the later bookings write fails, we try to roll the line back
            # with ftruncate on that same fd (never by path), but only when the
            # file is exactly as long as offset + bytes we wrote, i.e. nobody
            # else appended to or rotated the file. The truncation is then
            # fsynced. If the size does not match, or the truncate/fsync fails,
            # the log is left as it is; we still raise StorageError and the
            # booking stays, so a stray audit line is possible in that case.
            fd = None
            offset = None
            written = 0
            try:
                fd = os.open(self._audit_path,
                             os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
                offset = os.fstat(fd).st_size
                while written < len(data):
                    written += os.write(fd, data[written:])
                os.fsync(fd)
                remaining = [b for b in self._bookings if b is not target]
                self._write_bookings(remaining)
            except (OSError, StorageError) as exc:
                self._audit_rollback(fd, offset, written)
                if isinstance(exc, StorageError):
                    raise
                raise StorageError("Could not write the audit log; booking not "
                                   "cancelled: %s" % (exc.strerror or "error"))
            finally:
                if fd is not None:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
            self._bookings = remaining
            return dict(target)


@dataclass
class Session:
    sid: str
    user: User
    csrf: str
    last_seen: float


class SessionStore:
    def __init__(self, idle_timeout=8 * 3600, clock=time.monotonic):
        self._idle = idle_timeout
        self._clock = clock
        self._lock = threading.Lock()
        self._sessions = {}

    def create(self, user):
        with self._lock:
            now = self._clock()
            for old in [k for k, v in self._sessions.items()
                        if now - v.last_seen > self._idle]:
                del self._sessions[old]
            mine = sorted((v for v in self._sessions.values() if v.user == user),
                          key=lambda v: v.last_seen)
            while len(mine) >= MAX_SESSIONS_PER_USER:
                del self._sessions[mine.pop(0).sid]
            sid = secrets.token_urlsafe(32)
            while sid in self._sessions:
                sid = secrets.token_urlsafe(32)
            s = Session(sid=sid, user=user, csrf=secrets.token_urlsafe(32),
                        last_seen=self._clock())
            self._sessions[sid] = s
            return s

    def get(self, sid):
        if not isinstance(sid, str):
            return None
        with self._lock:
            s = self._sessions.get(sid)
            if s is None:
                return None
            now = self._clock()
            if now - s.last_seen > self._idle:
                del self._sessions[sid]
                return None
            s.last_seen = now
            return s

    def destroy(self, sid):
        with self._lock:
            self._sessions.pop(sid, None)
