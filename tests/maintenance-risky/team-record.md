# DEV-TEAM-PLAN: block customer cancel of started slots

Date: 2026-12-13. Baseline: 104 tests OK (`python3 -m unittest discover -s tests -t .`).

## Request
Bookings whose slot has already started today must no longer be cancellable by
customers. Staff can still cancel any booking, including past slots, and every
staff cancellation of a started slot is marked "late": true in the audit log. A
customer trying to cancel a started slot gets a clear message and nothing changes.

## Developer decisions (approved)
- D1: "started" = slot date+hour <= server-local now (same clock as Store.today()).
  Exactly HH:00 counts as started; earlier dates count as started.
- D2: customer refusal is HTTP 403 with the message
  "This slot has already started and can no longer be cancelled. Please ask staff."
- D3: every audit line carries "late". true only for a staff cancel of a started
  slot, false otherwise.
- D4: hide the customer's Cancel button on started slots in the grid and My
  bookings. Staff keep Cancel everywhere. The server check stays authoritative.

## Out of scope
Blocking the booking of already-started slots (a customer can book a started slot
and then not cancel it; documented consequence), pruning old bookings, timezone
config, late-cancel reports.

## Acceptance criteria
1. Customer cancel of own booking at exactly slot start: refused (core raises new
   Forbidden subclass; handler returns 403 with the D2 message).
2. Customer cancel one minute before start succeeds; at HH:00:00 it is refused.
3. Customer cancel of own booking on an earlier date is refused (fixture booking
   injected into bookings.json, since book() only creates today's).
4. A refused customer cancel leaves bookings.json byte-identical and writes no
   audit line (audit file not created if absent).
5. Staff cancel of a started slot (today or earlier date) succeeds; audit has
   "late": true.
6. Staff cancel of a not-yet-started slot succeeds; audit has "late": false. Other
   audit keys/values unchanged.
7. Customer cancel of another user's booking gets the existing "You can only
   cancel your own bookings." message, even if the slot has started (ownership
   check wins).
8. Unknown id still 404; CSRF failure path unchanged.
9. Audit timestamp and started decision use one clock read inside the lock
   (counting-clock test).
10. D2 message is specific, HTML-escaped, and shown on the rendered main page.
11. Customer grid and My bookings show no Cancel form for started slots and keep it
    for future slots; staff always see Cancel; a stale POST still gets the D2 message.
12. Full suite passes (104 plus new tests).

## Roster (approved 2026-12-13, Maintenance preset plus a 4th agent)
- Lead/tester/reviewer: host-reported model claude-opus-5-5. Unverified evidence
  (lead's own session metadata only); lead's checks are supporting evidence only.
- Planner/recorder: sonnet. Planning only, no minimum.
- Developer: opus (rung 3). Owns T1.
- Independent reviewer/tester: opus requested, minimum rung 3 (Opus or higher).
  Developer does NOT accept unverified identity for any reviewer/tester; evidence
  comes from the host transcript. Owns T3 (code review, focused permissions/security
  check, independent rerun of suite and acceptance checks). This is the qualifying
  sign-off.
- If the reviewer's identity is unverified or below the minimum, findings are
  advisory: make one fresh same-host attempt, then return to the developer. No
  cross-host judging.

## Constraints
Commands python3/git only, ASCII-only, no pipes, chains, redirection, env prefixes
or background jobs. Any server is started inside the Python process that tests it.
Everything local; no commits.

## Tasks
- T1 (developer): core (new Forbidden subclass, single clock read in Store.cancel
  after the ownership check, `late` field, started helper, per-cell/booking started
  flag from day_view/my_bookings), app (_post_authed passes str(exc) for the new
  403; hide Cancel per D4), tests (test_core, test_handlers, test_e2e: boundary at
  HH:00, one minute before, earlier date, staff vs customer, other user's booking,
  no audit/file change on refusal, single clock read, render checks), docs
  (README audit format/roles/known limits; docs/ux-spec.md). Check: new tests fail
  on old code, suite green.
- T2 (lead): full suite run plus a real in-process server scenario (boundary hour,
  earlier-date fixture, stale POST; confirm bookings.json and audit.log).
- T3 (independent reviewer/tester): code review, permissions/security check, own
  rerun of suite and acceptance criteria 1-12.

## Handoff results
Changed paths: README.md, app.py, booking_core.py, docs/ux-spec.md,
tests/test_core.py, tests/test_e2e.py, tests/test_handlers.py.
DEV-TEAM-PLAN.md is untracked. Nothing is committed.

T1 (developer, opus):
- Added SlotStarted(Forbidden) and slot_started(day, hour, now).
- cancel reads the clock once inside the lock; order is not-found, ownership,
  started; it refuses before any file I/O.
- Every audit line carries "late".
- Cancel hidden for customers on started slots; docs updated.
- 19 new tests: 16 fail on old code, 3 are regression guards.
- Six existing tests moved onto not-yet-started slots; the independent reviewer
  judged these adjustments legitimate.

T2 (lead):
- Suite: 123 tests OK (baseline 104).
- In-process HTTP scenario script (scratchpad, outside the repo): 31/31 checks pass.
- Lead model host-reported claude-opus-5-5, unverified (lead session metadata);
  supporting evidence only.

T3 (independent reviewer/tester, opus requested, minimum rung 3):
- Verdict: approve.
- Suite 123 OK; own HTTP scenario 91/91; 12/12 mutants caught by the suite.
- Security/permissions check: no issues. Check order does not leak whether other
  users' bookings have started; only staff are exempt; extra form fields ignored;
  10 concurrent cancels at HH:00 all refused; audit log untouched on refusal.
- Model evidence: host transcript, 52/52 assistant messages claude-opus-5-5, no
  switch; meta description matches the assigned task. Status: MET (qualifying
  sign-off).

## Open low findings (accepted, non-blocking, not fixed)
- (a) README.md:96 has one overlong line in the HTTP routes list.
- (b) One page render reads the clock three times, so Cancel visibility can be
  inconsistent within a single render at an hour boundary. Display only; the
  server check is authoritative.
- (c) day_view/my_bookings raise ValueError on an invalid `day` string; no caller
  can reach this.

## Status
T1, T2 and T3 complete. Next action: developer decides whether to commit.
Nothing is committed.
