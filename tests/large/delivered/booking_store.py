"""Thread-safe, file-backed booking store for the room-booking app.

Implements the FROZEN store interface contract in DEV-TEAM-PLAN.md.

Design notes:
- A single threading.Lock guards every read of mutable state and every
  mutation, including the check-free -> persist -> commit sequence.
- Persistence is copy-on-write: the NEW state is built without touching the
  in-memory state, written to a temp file in the same directory (flush +
  fsync), and moved onto the data file with os.replace. Only after that
  succeeds is the new state committed to memory. On failure the temp file is
  removed and memory and the existing data file are left unchanged.
- Methods never raise for user-input problems; they return a Result.
"""

import datetime
import json
import os
import re
import stat
import sys
import tempfile
import threading
import unicodedata
from typing import NamedTuple, Optional

ROOMS = ("A", "B")
SLOTS = ("09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00")
MAX_NAME = 40

FILE_VERSION = 1

# Message wording follows UX-SPEC.md section 3 as amended by the lead
# (booked-ok message carries no name). Callers should still HTML-escape any
# message they render.
MSG_BOOKED = "Booked Room %s, %s."
MSG_CANCELLED = "Cancelled Room %s, %s."
MSG_CONFLICT = "Slot already booked by someone else."
MSG_NOT_FOUND = "Nothing to cancel: that slot is already free."
MSG_BAD_DATE = "Invalid date."
MSG_BAD_PLACE = "Invalid room or time slot."
MSG_NAME_EMPTY = "Please enter a name."
MSG_NAME_TOO_LONG = "Name must be %d characters or fewer." % MAX_NAME
MSG_NAME_BAD_CHARS = "Name contains invalid characters."
MSG_SAVE_ERROR = "Could not save the booking, please try again."

_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# Unicode categories rejected in names: control chars (Cc), format chars such
# as bidi overrides / zero-width / BOM (Cf), surrogates (Cs), line and
# paragraph separators (Zl, Zp). Public so app.py can mirror it.
BAD_NAME_CATEGORIES = frozenset(("Cc", "Cf", "Cs", "Zl", "Zp"))
# Format chars that are allowed despite category Cf: ZWNJ (U+200C) and ZWJ
# (U+200D), needed for Persian/Indic names and emoji sequences.
ALLOWED_NAME_FORMAT_CHARS = frozenset(("‌", "‍"))


def name_is_blank(name):
    """True if `name`, after strip(), has no character other than
    whitespace and ALLOWED_NAME_FORMAT_CHARS (i.e. it would render blank).
    Shared with app.py.
    """
    for ch in name.strip():
        if not ch.isspace() and ch not in ALLOWED_NAME_FORMAT_CHARS:
            return False
    return True


def has_bad_name_chars(name):
    """True if `name` contains a character not allowed in names.

    Rejects categories in BAD_NAME_CATEGORIES except the characters in
    ALLOWED_NAME_FORMAT_CHARS. Shared with app.py.
    """
    for ch in name:
        if ch in ALLOWED_NAME_FORMAT_CHARS:
            continue
        if unicodedata.category(ch) in BAD_NAME_CATEGORIES:
            return True
    return False

# Mode for a newly created data file (before umask).
NEW_FILE_MODE = 0o644


def _current_umask():
    """Return the process umask without changing it where possible."""
    try:
        with open("/proc/self/status", "r", encoding="ascii", errors="replace") as f:
            for line in f:
                if line.startswith("Umask:"):
                    return int(line.split()[1], 8)
    except (OSError, ValueError, IndexError):
        pass
    # Fallback: briefly swap the umask (process-global; only done at store
    # construction, on platforms without /proc). Swap to the strictest mask
    # so anything created concurrently in that instant can only be stricter.
    mask = os.umask(0o077)
    os.umask(mask)
    return mask


class Result(NamedTuple):
    status: str
    message: str
    holder: Optional[str] = None


def _valid_date(date):
    if not isinstance(date, str) or not _DATE_RE.fullmatch(date):
        return False
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        return False
    return True


def _check_place(date, room, slot):
    """Return an error message for date/room/slot, or None if all valid."""
    if not _valid_date(date):
        return MSG_BAD_DATE
    if not isinstance(room, str) or room not in ROOMS:
        return MSG_BAD_PLACE
    if not isinstance(slot, str) or slot not in SLOTS:
        return MSG_BAD_PLACE
    return None


def slot_label(slot):
    """'09:00' -> '09:00-10:00' (UX-SPEC slot label)."""
    return "%s-%02d:00" % (slot, int(slot[:2]) + 1)


def _clean_name(name):
    """Return (clean_name, None) or (None, error_message)."""
    if not isinstance(name, str):
        return None, MSG_NAME_EMPTY
    name = name.strip()
    if name_is_blank(name):
        return None, MSG_NAME_EMPTY
    if len(name) > MAX_NAME:
        return None, MSG_NAME_TOO_LONG
    if has_bad_name_chars(name):
        return None, MSG_NAME_BAD_CHARS
    return name, None


def _parse_state(data):
    """Validate the decoded file content; return the bookings dict.

    Raises ValueError if the shape is wrong.
    """
    if not isinstance(data, dict) or data.get("version") != FILE_VERSION:
        raise ValueError("missing or unsupported version")
    bookings = data.get("bookings")
    if not isinstance(bookings, dict):
        raise ValueError("bookings is not an object")
    for day, rooms in bookings.items():
        if not isinstance(day, str) or not isinstance(rooms, dict):
            raise ValueError("bad day entry")
        for room, slots in rooms.items():
            if not isinstance(room, str) or not isinstance(slots, dict):
                raise ValueError("bad room entry")
            for slot, holder in slots.items():
                if not isinstance(slot, str) or not isinstance(holder, str):
                    raise ValueError("bad slot entry")
    return bookings


class BookingStore:
    def __init__(self, path):
        self._path = os.path.abspath(os.fspath(path))
        self._dir = os.path.dirname(self._path)
        self._lock = threading.Lock()
        # Mapping date -> room -> slot -> holder. Treated as immutable once
        # committed: mutations build a new mapping (copy-on-write).
        self._bookings = self._load()
        self._new_file_mode = NEW_FILE_MODE & ~_current_umask()

    @property
    def path(self):
        return self._path

    # ------------------------------------------------------------- loading

    def _load(self):
        """Load the data file.

        Missing file -> empty. Content that cannot be decoded/parsed or has
        the wrong shape -> quarantined (renamed to .corrupt), empty.
        Any other OSError (directory, permission denied, I/O error) is
        raised: that is an environment problem, not corrupt data, and the
        file must not be moved or later overwritten.
        """
        try:
            with open(self._path, "rb") as f:
                raw = f.read()
        except FileNotFoundError:
            return {}
        try:
            return _parse_state(json.loads(raw.decode("utf-8")))
        except (ValueError, RecursionError) as exc:
            # json.JSONDecodeError and UnicodeDecodeError are ValueErrors.
            self._quarantine("invalid (%s)" % exc)
            return {}

    def _quarantine(self, reason):
        """Move the bad data file aside without overwriting anything.

        If the rename itself fails the OSError propagates: starting empty
        would risk overwriting the user's data on the next save.
        """
        target = self._path + ".corrupt"
        n = 0
        while os.path.lexists(target):
            n += 1
            target = "%s.corrupt.%d" % (self._path, n)
        os.rename(self._path, target)
        print(
            "WARNING: data file %s is %s; moved it to %s and starting empty."
            % (self._path, reason, target),
            file=sys.stderr,
        )

    # --------------------------------------------------------- persistence

    def _persist(self, bookings):
        """Atomically write `bookings` to the data file.

        Raises OSError (or ValueError) on failure, after removing the temp
        file; the existing data file is left untouched in that case.
        """
        payload = json.dumps(
            {"version": FILE_VERSION, "bookings": bookings},
            ensure_ascii=True,
            sort_keys=True,
            indent=1,
        ).encode("ascii")
        fd, tmp = tempfile.mkstemp(
            dir=self._dir, prefix=".bookings-", suffix=".tmp"
        )
        try:
            try:
                self._set_mode(fd, tmp)
                f = os.fdopen(fd, "wb")
            except BaseException:
                os.close(fd)
                raise
            with f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self._path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        self._fsync_dir()

    def _set_mode(self, fd, tmp):
        """Give the temp file the existing data file's permission bits
        (mkstemp creates 0600), or NEW_FILE_MODE minus umask for a new file."""
        try:
            mode = stat.S_IMODE(os.stat(self._path).st_mode)
        except FileNotFoundError:
            mode = self._new_file_mode
        if hasattr(os, "fchmod"):
            os.fchmod(fd, mode)
        else:
            os.chmod(tmp, mode)

    def _fsync_dir(self):
        # Best effort durability of the rename; the replace already happened.
        try:
            dfd = os.open(self._dir, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(dfd)
        except OSError:
            pass
        finally:
            os.close(dfd)

    def _commit(self, new_bookings):
        """Persist then commit to memory. Caller must hold the lock."""
        try:
            self._persist(new_bookings)
        except (OSError, ValueError) as exc:
            print("ERROR: could not save bookings: %s" % exc, file=sys.stderr)
            return False
        self._bookings = new_bookings
        return True

    # ----------------------------------------------------------------- API

    def list_day(self, date):
        """Return {"A": {slot: name}, "B": {...}} for `date` (a copy)."""
        result = {room: {} for room in ROOMS}
        if not _valid_date(date):
            return result
        with self._lock:
            day = self._bookings.get(date, {})
            for room in ROOMS:
                for slot, holder in day.get(room, {}).items():
                    if slot in SLOTS:
                        result[room][slot] = holder
        return result

    def book(self, date, room, slot, name):
        error = _check_place(date, room, slot)
        if error is None:
            name, error = _clean_name(name)
        if error is not None:
            return Result("invalid", error)
        with self._lock:
            day = self._bookings.get(date, {})
            holder = day.get(room, {}).get(slot)
            if holder is not None:
                return Result("conflict", MSG_CONFLICT, holder)
            new_day = dict(day)
            new_room = dict(day.get(room, {}))
            new_room[slot] = name
            new_day[room] = new_room
            new_bookings = dict(self._bookings)
            new_bookings[date] = new_day
            if not self._commit(new_bookings):
                return Result("error", MSG_SAVE_ERROR)
        return Result("ok", MSG_BOOKED % (room, slot_label(slot)), name)

    def cancel(self, date, room, slot):
        error = _check_place(date, room, slot)
        if error is not None:
            return Result("invalid", error)
        with self._lock:
            day = self._bookings.get(date, {})
            holder = day.get(room, {}).get(slot)
            if holder is None:
                return Result("not_found", MSG_NOT_FOUND)
            new_room = dict(day[room])
            del new_room[slot]
            new_day = dict(day)
            if new_room:
                new_day[room] = new_room
            else:
                del new_day[room]
            new_bookings = dict(self._bookings)
            if new_day:
                new_bookings[date] = new_day
            else:
                del new_bookings[date]
            if not self._commit(new_bookings):
                return Result("error", MSG_SAVE_ERROR)
        return Result("ok", MSG_CANCELLED % (room, slot_label(slot)), holder)
