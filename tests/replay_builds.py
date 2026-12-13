"""Replay the Small, Large and Full live trials.

For each preset, copy the delivered project to a temporary directory, run the team's own
test suite, then run independent checks the team did not write. Standard library only.
"""
import atexit
import datetime
import http.client
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAILURES = []


def check(name, condition):
    print(("PASS " if condition else "FAIL ") + name)
    if not condition:
        FAILURES.append(name)


def copy(preset):
    work = Path(tempfile.mkdtemp(prefix=f"dev-team-{preset}-"))
    atexit.register(shutil.rmtree, work)
    shutil.copytree(HERE / preset / "delivered", work, dirs_exist_ok=True)
    return work


def team_suite(preset, work, args):
    result = subprocess.run([sys.executable, "-B", "-m", "unittest", *args],
                            cwd=work, capture_output=True, text=True)
    ran = re.search(r"Ran (\d+) tests?", result.stderr)
    passed = result.returncode == 0 and ran is not None and int(ran.group(1)) > 0
    if not passed:
        print(result.stdout, result.stderr, file=sys.stderr)
    check(f"{preset}: team suite ({ran.group(1) if ran else '?'} tests)", passed)


def start(work, port, *extra):
    proc = subprocess.Popen([sys.executable, "-B", "app.py", "--port", str(port), *extra],
                            cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    proc.stdout.readline()  # wait for the startup line
    return proc


def request(port, method, path, form=None, cookie=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Host": f"127.0.0.1:{port}", "Origin": f"http://127.0.0.1:{port}"}
    body = None
    if form is not None:
        body = urllib.parse.urlencode(form)
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    if cookie:
        headers["Cookie"] = cookie
    conn.request(method, path, body, headers)
    resp = conn.getresponse()
    data = resp.read().decode("utf-8", "replace")
    return resp.status, resp.getheader("Location"), resp.getheader("Set-Cookie"), data


def small():
    work = copy("small")
    team_suite("small", work, ["-q"])
    store = Path(tempfile.mkdtemp())
    atexit.register(shutil.rmtree, store)

    def cli(*args):
        p = subprocess.run([sys.executable, "-B", str(work / "notes.py"), *args],
                           cwd=store, capture_output=True, text=True)
        return p.returncode, p.stdout, p.stderr

    notes = store / "notes.json"
    check("small: delete with no store exits 1 and creates nothing",
          cli("delete", "1")[0] == 1 and not notes.exists())
    for text in ("buy milk", "Call SAM", "milk shake"):
        cli("add", *text.split())
    check("small: search is case-insensitive", cli("search", "MILK")[1] == "1: buy milk\n3: milk shake\n")
    check("small: multi-word search", cli("search", "call", "sam")[1] == "2: Call SAM\n")
    check("small: no match prints nothing", cli("search", "zzz") == (0, "", ""))
    before = notes.read_bytes()
    code, out, err = cli("delete", "9")
    check("small: unknown id errors and leaves file", code == 1 and out == "" and err and notes.read_bytes() == before)
    code, out, err = cli("delete", "x1")
    check("small: non-numeric id errors and leaves file", code == 1 and out == "" and notes.read_bytes() == before)
    check("small: delete prints confirmation", cli("delete", "2") == (0, "Deleted note 2\n", ""))
    check("small: other ids kept", cli("list")[1] == "1: buy milk\n3: milk shake\n")
    check("small: next add uses highest id + 1", cli("add", "x")[1] == "Added note 4\n")
    check("small: usage errors exit 2", cli("delete")[0] == 2 and cli("search")[0] == 2)
    code, out, err = cli("delete", "9" * 5000)
    check("small: huge id gives a clean error (defect found by lead)", code == 1 and "Traceback" not in err)


def large():
    work = copy("large")
    team_suite("large", work, ["discover", "-s", "tests", "-q"])
    port, today = 8781, datetime.date.today().isoformat()
    proc = start(work, port)
    try:
        results, barrier = [], threading.Barrier(30)

        def book(i):
            barrier.wait()
            results.append(request(port, "POST", "/book",
                                   {"room": "A", "slot": "11:00", "date": today, "name": f"user{i}"})[1])

        threads = [threading.Thread(target=book, args=(i,)) for i in range(30)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        winners = [loc for loc in results if "msg=booked" in loc]
        check("large: 30 simultaneous bookings, separate process, exactly one wins", len(results) == 30 and len(winners) == 1)
    finally:
        proc.terminate()
        proc.wait()
    proc = start(work, port)
    try:
        page = request(port, "GET", "/")[3]
        check("large: booking survives restart", re.search(r"user\d+", page) is not None)
        loc = request(port, "POST", "/cancel", {"room": "A", "slot": "11:00", "date": today})[1]
        check("large: cancel frees the slot", "msg=cancelled" in loc)
    finally:
        proc.terminate()
        proc.wait()
    check("large: file empty after cancel", json.loads((work / "bookings.json").read_text())["bookings"] == {})


def full():
    work = copy("full")
    team_suite("full", work, ["discover", "-s", "tests", "-t", ".", "-q"])
    tokens = {v["name"]: k for k, v in json.loads((work / "tokens.json").read_text())["tokens"].items()}
    port = 8782
    proc = start(work, port)
    try:
        def login(name):
            status, _, cookie, _ = request(port, "POST", "/login", {"token": tokens[name]})
            cookie = cookie.split(";")[0]
            page = request(port, "GET", "/", cookie=cookie)[3]
            return cookie, re.search(r'name="csrf" value="([^"]+)"', page).group(1), page

        check("full: bad token is refused", request(port, "POST", "/login", {"token": "x" * 32})[0] == 401)
        alice, alice_csrf, page = login("Alice")
        day = re.search(r'name="day" value="([^"]+)"', page) or re.search(r'name="date" value="([^"]+)"', page)
        form = {"csrf": alice_csrf, "room": "A", "hour": "10"}
        if day:
            form[re.search(r'name="(day|date)"', page).group(1)] = day.group(1)
        request(port, "POST", "/book", form, cookie=alice)
        page = request(port, "GET", "/", cookie=alice)[3]
        booking_id = re.search(r'name="booking_id" value="([^"]+)"', page).group(1)
        check("full: customer books a slot", "Yours" in page)

        bob, bob_csrf, page = login("Bob")
        check("full: other customer sees Booked without the name", "Alice" not in page and "booking_id" not in page)
        status = request(port, "POST", "/cancel", {"csrf": bob_csrf, "booking_id": booking_id}, cookie=bob)[0]
        check("full: customer cannot cancel another's booking (403)", status == 403)
        check("full: no audit line for the refused cancel", not (work / "audit.log").exists()
              or (work / "audit.log").read_text().strip() == "")
        status = request(port, "POST", "/cancel", {"csrf": "wrong", "booking_id": booking_id}, cookie=alice)[0]
        check("full: wrong CSRF token is refused (403)", status == 403)

        staff_name = next(n for n in tokens if "staff" in n.lower())
        sam, sam_csrf, page = login(staff_name)
        check("full: staff see the booker's name", "Booked by Alice" in page)
        request(port, "POST", "/cancel", {"csrf": sam_csrf, "booking_id": booking_id}, cookie=sam)
        lines = (work / "audit.log").read_text().strip().splitlines()
        entry = json.loads(lines[-1]) if lines else {}
        check("full: staff cancel writes one complete audit line",
              len(lines) == 1 and entry.get("booking_id") == booking_id and entry.get("booked_by") == "Alice"
              and entry.get("actor", {}).get("role") == "staff" and "timestamp" in entry)
    finally:
        proc.terminate()
        proc.wait()


def maintenance_risky():
    """Maintenance change to the Full app: customers can't cancel a started slot; staff cancels log late."""
    work = copy("full")
    subprocess.run(["git", "apply", str(HERE / "maintenance-risky" / "change.patch")], cwd=work, check=True)
    team_suite("maintenance-risky", work, ["discover", "-s", "tests", "-t", ".", "-q"])
    yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    tomorrow = (datetime.date.today() + datetime.timedelta(days=1)).isoformat()
    bookings = [
        {"id": "aaaa000011112222", "room": "A", "date": yesterday, "hour": 10, "user_name": "Alice",
         "created_at": yesterday + "T08:00:00+00:00"},
        {"id": "bbbb000011112222", "room": "B", "date": tomorrow, "hour": 16, "user_name": "Alice",
         "created_at": yesterday + "T08:00:00+00:00"},
    ]
    (work / "bookings.json").write_text(json.dumps({"version": 1, "bookings": bookings}))
    tokens = {v["name"]: k for k, v in json.loads((work / "tokens.json").read_text())["tokens"].items()}
    port = 8783
    proc = start(work, port)
    try:
        def login(name):
            cookie = request(port, "POST", "/login", {"token": tokens[name]})[2].split(";")[0]
            page = request(port, "GET", "/", cookie=cookie)[3]
            return cookie, re.search(r'name="csrf" value="([^"]+)"', page).group(1)

        alice, alice_csrf = login("Alice")
        before = (work / "bookings.json").read_bytes()
        status, _, _, body = request(port, "POST", "/cancel", {"csrf": alice_csrf, "booking_id": "aaaa000011112222"}, alice)
        check("maintenance-risky: customer can't cancel a started slot (403 with message)",
              status == 403 and "already started" in body)
        check("maintenance-risky: refused cancel changes nothing",
              (work / "bookings.json").read_bytes() == before and not (work / "audit.log").exists())
        status = request(port, "POST", "/cancel", {"csrf": alice_csrf, "booking_id": "bbbb000011112222"}, alice)[0]
        check("maintenance-risky: customer can still cancel a future slot", status == 303)
        staff, staff_csrf = login(next(n for n in tokens if "staff" in n.lower()))
        request(port, "POST", "/cancel", {"csrf": staff_csrf, "booking_id": "aaaa000011112222"}, staff)
        audit = [json.loads(line) for line in (work / "audit.log").read_text().splitlines()]
        late = {entry["booking_id"]: entry.get("late") for entry in audit}
        check("maintenance-risky: staff cancel of a started slot is logged late",
              late == {"bbbb000011112222": False, "aaaa000011112222": True})
    finally:
        proc.terminate()
        proc.wait()


if __name__ == "__main__":
    small()
    large()
    full()
    maintenance_risky()
    print(f"{len(FAILURES)} failed" if FAILURES else "all checks passed")
    sys.exit(1 if FAILURES else 0)
