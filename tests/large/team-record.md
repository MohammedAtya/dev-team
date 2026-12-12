# DEV-TEAM-PLAN

Project: room-booking web app, Python 3 stdlib only.
Status: COMPLETE 2026-12-13 (scope approved by developer; release signed off by lead; local changes only, nothing committed).
Date convention: absolute dates.

## Approved scope

In:
- `python3 app.py` starts ThreadingHTTPServer on 127.0.0.1:8000 (optional --port, --data).
- GET / shows today's table: rooms A and B x hourly slots.
- POST /book (room, slot, name, date) and POST /cancel (room, slot, date), both POST-redirect-GET (303) with a one-shot status message.
- booking_store.py: one lock over check+write+commit, atomic JSON write (temp file in same dir, fsync, os.replace), load on start.
- Tests in tests/, run with `python3 -m unittest discover -s tests`; servers under test start in-process on port 0.
- Stdlib only.

Deferred:
- accounts/auth/per-user cancel rights
- other dates, date picker, past-day view (past data kept in file)
- edit/move bookings; multi-hour/recurring
- more rooms/config
- JavaScript/auto-refresh
- timezone beyond server local time
- CSRF tokens, HTTPS, deployment
- multi-process/multi-host locking

## Developer decisions (all recommended defaults accepted)

- D1 Slots: 8 slots starting 09:00..16:00 (last ends 17:00).
- D2 Cancel: anyone can cancel any booking; one Cancel button per booked cell; no name check.
- D3 Names: trim whitespace; 1-40 chars; reject control characters; always HTML-escaped on output.
- D4 Corrupt data file: rename to bookings.json.corrupt (if exists, add a numeric suffix rather than overwrite), start empty, warn on stderr. Missing file = empty store.
- D5 Stale page: forms carry hidden date; POST with date != server's today rejected with "The page is out of date, please reload." No state change.
- D6 Conflict: 303 redirect to / with message "Slot already booked by someone else."
- D7 Data file: bookings.json next to app.py (override --data); past days retained, only today shown.
- Port/bind: 127.0.0.1:8000.
- Model evidence: developer does NOT accept unverified model identity in advance for tester or reviewer; if unverified at the end, the lead brings those sign-offs back to the developer. Cross-host judging: off.
- Accepted risks (state in handoff): CSRF from other pages to the local server (no accounts, local-only bind); single-process lock only.

## Acceptance criteria

- AC1 `python3 app.py` starts and prints URL; GET / returns 200 HTML with today's date.
- AC2 Exactly 16 slot cells (A/B x 09:00-16:00), each labelled free or booked; booked shows the name.
- AC3 Booking a free slot with valid name -> 303 to /; slot shows name; confirmation shown once.
- AC4 Booking a taken slot -> clear "already booked" message; original unchanged; no second booking.
- AC5 Race: >=20 threads booking the same slot simultaneously (threading.Barrier), at store level and via concurrent HTTP POSTs to an in-process ThreadingHTTPServer, repeated many times -> exactly 1 success, N-1 conflicts; file holds exactly one booking for that slot. Negative check: a lock-free variant is shown to fail the test (proves the test detects the bug).
- AC6 Cancel a booked slot -> free on page and absent from file. Cancel a free slot -> "nothing to cancel", no change.
- AC7 Bookings and cancellations persist across restart (new store/server on same file).
- AC8 File always valid JSON; temp file + os.replace; no temp files left after normal operation; simulated failed write leaves previous file intact, in-memory state unchanged, and user sees an error message.
- AC9 Missing file -> empty store; corrupt/invalid file -> per D4, no crash, no data loss.
- AC10 Invalid room (e.g. C), invalid slot (08:00, 17:00, abc), empty/whitespace name, name >40 chars, control chars, missing field, date != today -> 4xx or error message, no state change, server stays up.
- AC11 Name `<script>alert(1)</script>` renders escaped (&lt;script&gt;), never as raw tag; safe in attributes too.
- AC12 Request body capped (~4 KB) and oversize rejected; unknown path 404; wrong method 405; no file path derived from request data.
- AC13 Only standard library imported (import scan).
- AC14 Accessibility basics per UX spec: real table with scoped th headers, labelled inputs, status conveyed by text not colour alone.

## Store interface contract (FROZEN; changes go through the planner)

Module booking_store.py constants:
- ROOMS = ("A", "B")
- SLOTS = ("09:00","10:00","11:00","12:00","13:00","14:00","15:00","16:00")
- MAX_NAME = 40

Result: frozen dataclass or NamedTuple Result(status: str, message: str, holder: str|None = None).

class BookingStore(path): loads at construction (missing -> empty; corrupt -> D4). One threading.Lock guards all reads of mutable state and all mutations.
- list_day(date: str) -> dict: date ISO "YYYY-MM-DD"; returns a deep copy {"A": {"09:00": "Name", ...}, "B": {...}} with both room keys always present and only booked slots inside.
- book(date, room, slot, name) -> Result: validates date format, room, slot, name (trim; 1..MAX_NAME; no control chars). Under the lock: check free, build new state, write temp file + fsync + os.replace, then commit to memory (or roll back memory on failure). status in {"ok","conflict","invalid","error"}; conflict sets holder.
- cancel(date, room, slot) -> Result: status in {"ok","not_found","invalid","error"}.
- Methods never raise for user-input problems.

File format: {"version": 1, "bookings": {"2026-12-13": {"A": {"09:00": "Name"}}}}. Unknown days untouched.

Store knows nothing of "today"; app.py supplies an injectable today() returning ISO date string (server local time).
app.py should expose a way to build the server for tests, e.g. make_server(host, port, store, today_func) returning a ThreadingHTTPServer, plus main(argv).

## Roster

Role | Model requested | Deliverable | Review minimum
- Lead | Opus 5.5 (current session, claude-opus-5-5, host-reported for the conversation) | assignments, oversight, sign-off | -
- Planner/recorder | Sonnet | this file, frozen contract | - (planning only)
- UX designer | Sonnet | UX-SPEC.md page spec | -
- Dev 1 storage/concurrency | Opus | booking_store.py, tests/test_store.py | -
- Dev 2 web + integration owner | Sonnet | app.py, tests/test_http.py, merged green suite | -
- Independent tester | Opus | E2E script in lead's scratchpad (not repo) + per-AC pass/fail report | rung 3 (Opus); unverified identity NOT pre-accepted
- Independent code reviewer (fresh context) | Opus | review + proportional defensive check | rung 3 (Opus); unverified identity NOT pre-accepted

Highest author rung: 3 (Dev 1 Opus).

## Tasks

Format: id | owner | depends | deliverable | check | status

- T0 | Lead | - | decisions + roster approval | - | DONE 2026-12-13 (defaults accepted)
- T1 | Planner | T0 | DEV-TEAM-PLAN.md with frozen contract | - | DONE 2026-12-13
- T2 | UX designer | T1 | UX-SPEC.md: grid layout, free/booked states, forms, exact message wording, a11y | lead checks it covers AC2,3,4,6,14 | DONE 2026-12-13 (lead checked coverage)
- T3 | Dev 1 | T1 | booking_store.py | imports cleanly; T4 passes | DONE 2026-12-13
- T4 | Dev 1 | T1 | tests/test_store.py: book, conflict, cancel, persistence, corrupt/missing, write failure, 20-thread barrier race repeated, negative lock-free check | `python3 -m unittest tests.test_store` | DONE 2026-12-13 (33 tests)
- T5 | Dev 2 | T1,T2 | app.py per UX spec | in-process smoke | DONE 2026-12-13
- T6 | Dev 2 | T3,T5 | tests/test_http.py: AC1-4, AC10-12, concurrent POSTs (AC5) | `python3 -m unittest tests.test_http` | DONE 2026-12-13 (36 tests)
- T7 | Dev 2 (integration owner) | T3,T5,T6 | merged tracks; full suite green; app starts/stops cleanly | `python3 -m unittest discover -s tests` | DONE 2026-12-13 (lead check: 69 tests OK)
- T8 | Tester | T7 | E2E + per-AC report with evidence | all ACs pass/fail | DONE 2026-12-13 (4 rounds; AC1-AC14 PASS; sign-off accepted: unverified identity, developer-accepted)
- T9 | Code reviewer | T7 | findings list incl. defensive check | blocking findings fixed and retested | DONE 2026-12-13 (4 rounds; approve; sign-off accepted: unverified identity, developer-accepted)
- T10 | Lead | T8,T9 | sign-off + handoff; no commit unless asked | - | DONE 2026-12-13 (signed off on verified technical evidence: 101 tests OK, tester AC1-AC14 PASS, reviewer approve; unverified judge identity disclosed and developer-accepted)

## Environment constraints (bind every worker)

Only `python3 ...` and `git ...` commands; ASCII-only command text; no pipes, chains, redirection, env-var prefixes, or background shell jobs. Servers under test start inside the testing Python process. Local only; no commits unless developer asks.

## Next action

None pending. Commit, publishing or follow-up work only if the developer asks.

## Handoff log

2026-12-13 - T1-T7 DONE; T8/T9 in progress.
- Decision (lead, T2): booked-ok message omits the name ("Booked Room A, 09:00-10:00."); redirects carry only a message code plus room/slot validated against ROOMS/SLOTS; no arbitrary query text echoed.
- T3/T4 (Dev 1): booking_store.py, tests/test_store.py (33 tests), tests/__init__.py. Messages match UX-SPEC wording. Extras beyond contract: slot_label(slot) helper, read-only path property. Open choice, accepted by lead as safe default: if a corrupt data file cannot be renamed aside, the constructor raises OSError rather than starting empty (avoids overwriting data).
- T5/T6/T7 (Dev 2, integration owner): app.py, tests/test_http.py (36 tests). Choices: all POST outcomes 303 to /?msg=CODE; 413, 400 (bad UTF-8, bad Content-Length) and 411 rendered directly; 405 with Allow (HEAD also 405); listen backlog 128 via BookingServer subclass (24-client burst stalled at default 5); main(argv=None, ready=None) hook for in-process tests; --host rejected (bind fixed to 127.0.0.1).
- Lead integration check: `python3 -m unittest discover -s tests` -> Ran 69 tests in 1.836s, OK.
- Next: evaluate T8/T9 findings, route defects to owners, retest. (Superseded by the final entry below.)

2026-12-13 - FINAL: implementation, independent testing and review COMPLETE; technical result verified. Tester and reviewer sign-offs PENDING DEVELOPER DECISION: their model identity is unverified (Opus requested via the Agent tool; only self-reports of Opus 5.5 / claude-opus-5-5, no host-reported execution metadata). Per the developer's decision, these sign-offs go back to the developer.
- Rounds. R1: tester all 14 ACs PASS; reviewer approve with 3 should-fix (non-corrupt read errors renamed data aside; no Host check, enabling DNS-rebinding reads; no socket timeout) plus nits.
- R2 fixes: quarantine only on decode/shape errors, other read errors raise; Host allowlist; POST Origin check (403) as cheap CSRF hardening; handler timeout 15s; Cf chars rejected; CSP header; Server banner hidden; 411 wording; HEAD / supported; data file mode preserved; fdopen fd leak closed; store booked message without name.
- R3: allow U+200C/U+200D (lead decision: ZWNJ/ZWJ needed for Persian/Indic names and emoji) via has_bad_name_chars; Allow: GET, HEAD; duplicate Host -> 400, duplicate Origin -> 403; main() prints one-line error and exits 1 for unreadable data file; fallback umask probe 0o077.
- R4: joiner-only names treated as blank via name_is_blank (both layers); busy port -> one-line error, exit 1; wording "Cannot use data file PATH: REASON"; redundant HEAD special case removed.
- Final evidence: lead ran `python3 -m unittest discover -s tests` -> Ran 101 tests in 2.704s, OK. Tester R4: suite 3/3 OK (101 tests), own in-process e2e 342 checks, 0 failed, x2, AC1-AC14 PASS. Reviewer R4: approve; 15 repeated full runs clean.
- Known nits accepted, not fixed: invisible non-format names accepted (U+3164, U+115F, U+2800, lone U+0301 or U+FE0F); joiners at name ends kept; --port out of range -> traceback; --data in nonexistent dir starts but every save errors; URL-forged confirmation text (fixed text, no injection); maxlength counts UTF-16 vs server code points; timeout is per read, not per request; symlinked data file replaced by regular file on first save; 413 closes without draining body; check-then-rename window on corrupt quarantine (single process); split-lock mutant not detectable by race tests (code correct by reading); no HTTP-level negative race check in the suite.
- Accepted risks (unchanged, reduced): CSRF (Origin check blocks browser cross-origin POSTs; non-browser local clients can still POST); single-process lock only.
- Not verifiable here: running `python3 app.py` as a separate process (in-process runpy __main__ equivalent used); real browser checks (CSP enforcement, layout, keyboard/screen reader); disk-full; midnight rollover.
- Process exceptions: planner ran one no-op `true` command earlier (outside the python3/git allowance; no effect).
- Changed paths: app.py, booking_store.py, tests/__init__.py, tests/test_store.py (48 tests), tests/test_http.py (53 tests), UX-SPEC.md, DEV-TEAM-PLAN.md; untracked __pycache__/ from test runs. Nothing committed.
- Next: developer decides on the unverified tester/reviewer identity; commit only if the developer asks. (Resolved by the entry below.)

2026-12-13 - DEVELOPER DECISION: explicitly ACCEPTED both unverified sign-offs for this run, independent tester (T8) and independent code reviewer (T9). Requested model Opus (approved minimum rung 3); evidence was self-report only (Opus 5.5 / claude-opus-5-5), no host-reported execution metadata; status "unverified, accepted by developer". Applies to this run only, not a standing preference.
- T8, T9 now DONE with sign-off accepted. T10 DONE: lead signed off the release on verified technical evidence (101 tests OK; tester AC1-AC14 PASS; reviewer approve), with the unverified judge identity disclosed. Known nits and accepted risks as recorded above.
- Overall status: COMPLETE. Local changes only; nothing committed. Next: none pending; commit, publishing or follow-up only if the developer asks.
