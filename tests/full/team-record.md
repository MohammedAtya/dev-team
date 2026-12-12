# DEV-TEAM-PLAN: room-booking web app (Full preset)

Owner: planner/recorder. Only the planner edits this file.
Authoritative spec: the approved contract (lead-owned, read-only for workers). It supersedes
earlier drafts. Section names referenced below: "Command rules", "Approved product answers",
"Acceptance criteria", "booking_core.py", "app.py".

## 1. Approved scope, deferred items and criteria

**In scope.** Python 3 standard library only. Two rooms (A, B), hourly slots 09:00-17:00 for the
server-local today, shown on one page. Token sign-in (tokens.json) leading to a cookie session.
Roles: customer (sees Free/Booked/Yours, books, cancels own) and staff (sees booker names,
cancels any). Bookings persist in bookings.json (atomic write). Cancellations are appended to
audit.log (JSON Lines). One process-wide lock prevents double booking. Run with `python3 app.py`.
Tests use stdlib unittest. README covers run and test instructions.

**Deferred.** Multi-process locking; other dates, recurring or edited bookings; blocking past
hours; token management UI and expiry; sign-in rate limiting; HTTPS and the Secure cookie flag;
persistent sessions; audit rotation; `--host` flag.

**Acceptance criteria (full wording in contract, "Acceptance criteria").**
1. Serves on 127.0.0.1:8000, `--port` overrides.
2. Unauthenticated GET / shows sign-in only; unauthenticated POST /book, /cancel, /logout give 401 and change nothing.
3. Valid token gives 303 plus HttpOnly, SameSite=Strict session cookie (never the token); bad token gives 401, no cookie.
4. Grid is 16 cells (A,B x 9..16) for today.
5. Customer view shows Free/Booked/Yours with no other user's name in the HTML.
6. Staff view shows booker names.
7. Booking works and survives restart.
8. Taken slot gives 409, no change.
9. 16 or more concurrent POSTs for one slot: exactly one 303, rest 409, one stored entry.
10. Customer cancelling another's booking gives 403, booking stays, no audit line.
11. Customer cancels own; staff cancels any; slot frees.
12. Each successful cancellation appends exactly one audit line.
13. Every POST except /login needs a valid CSRF token, else 403 and no change.
14. All user-derived output is HTML-escaped.
15. Corrupt or missing tokens.json or corrupt bookings.json: clear startup error, non-zero exit, file not overwritten.
16. Audit write failure aborts the cancellation (audit line written before removal).
17. `python3 -m unittest discover -s tests` passes.

Changes from the draft, now in the contract: new `StorageError` (500); `/logout` without a
session returns 401; audit line is written before the booking is removed; `_comment` key allowed
in tokens.json; 413 for oversized body (Content-Length over 10000); security headers on every
HTML response.

**Interface summary (details in contract, "booking_core.py" and "app.py").**
- `booking_core.py`, no HTTP imports: `Store` (authenticate, today, day_view, my_bookings, book,
  cancel), `SessionStore` and `Session`, frozen `User`, error classes with the HTTP mapping
  InvalidSlot 400, SlotTaken 409, NotFound 404, Forbidden 403, CorruptData (startup), StorageError 500.
  Role-based redaction happens in `day_view`, not in the web layer.
- `app.py`: `make_server(store, sessions, host, port)` and `main(argv)`; routes GET /, POST
  /login, /logout, /book, /cancel; 303 redirects with whitelisted `?msg=` codes.

## 2. Tasks

| ID | Owner | Depends on | Deliverable | Check | Status |
|---|---|---|---|---|---|
| T1 | Planner | none | Scope, criteria, interface, this record (`DEV-TEAM-PLAN.md`) | Developer approval | Done |
| T2 | UX designer | T1 | UX spec: layout, cell states, messages, accessibility, sign-in and error pages | Lead review | Done |
| T3 | Backend developer | T1 | `booking_core.py`, `tests/test_core.py` (threaded race, persistence, authorization matrix, audit, corrupt files) | `python3 -m unittest discover -s <REPO>/tests -t <REPO>` | Done |
| T4 | Web developer | T1, T2 | `app.py`, `tests/test_handlers.py` | Same discover command | Done |
| T5 | Config owner | T1 | Demo `tokens.json` (marked demo), `.gitignore` for bookings.json and audit.log | Lead check | Done |
| T6 | Integration engineer | T3, T4, T5 | Wiring, `tests/test_e2e.py` (HTTP race, restart, role flows), README | Full discover run passes | Done |
| T7 | Independent tester | T6 | Pass/fail table against criteria 1-17 | Run from the discover command | Done |
| T8 | Code reviewer | T6 | Correctness and concurrency findings | Findings resolved | Done |
| T9 | Security reviewer | T6 | Findings on sessions, CSRF, escaping, headers, body limits, token leakage | Findings resolved | Done |

T7, T8 and T9 run in parallel after T6. Fixes go back to the owning role.

### Progress notes

- **T2:** `docs/ux-spec.md`. The lead reviewed and corrected it: `hour` is the start hour, and staff's own cell uses the `yours` class.
- **T3:** `booking_core.py`, `tests/__init__.py`, `tests/test_core.py` (39 tests). Test file-handle warnings were cleaned up later. Process note: the backend developer once ran a stray `python3 -` heredoc, which is outside the command rules. They reported it as a no-op, and `git status` shows no unexpected files.
- **T4:** `app.py`, `tests/test_handlers.py`. Web-layer choices: 405 with an `Allow` header for a wrong method on a known path; staff cells read "Booked by NAME"; Transfer-Encoding is rejected with 400; 30-second socket timeout; `BASE_DIR` constant.
- **T5:** `tokens.json` (demo: Alice and Bob as customers, "Sam (staff)" as staff), `.gitignore`.
- **T6:** `tests/test_e2e.py` (9 tests), `README.md`.
  - Defect found during integration: the listen backlog defaulted to 5, which reset connections in the 20-client race. Owner: web developer. Fix: `BookingHTTPServer` with `request_queue_size = 128`, plus a regression test.
  - Verification: the integration engineer ran the full suite (74 tests OK), then the e2e file 3 times (9 OK each). The lead independently ran `tests.test_core` earlier: 39 OK.
- **Known edge:** the audit line is written before the bookings save. If that save fails, a retry can log a second audit line. This is documented in the README.

## 3. Roster

| Role | Requested model |
|---|---|
| Lead | claude-opus-5-5 (as reported by the host session), rung 3 |
| Planner/recorder, UX designer, backend developer, web developer, integration engineer | Sonnet |
| Independent tester, code reviewer, security reviewer | Opus, approved minimum rung 2 |

**Model evidence.** The host's Agent results report token usage but no executed model ID, so every
reviewer identity is unverified. The developer accepts unverified identity for the tester and, for
this run only, for the code reviewer and the security reviewer (option (a)). The final handoff must
state this. No cross-host judging. No Fable.

## 4. Decisions

Product answers (contract, "Approved product answers"):
1. tokens.json is `{"_comment": optional, "tokens": {"<token>": {"name", "role"}}}`; names unique and non-empty; roles customer or staff; bookings owned by name.
2. Booking past hours today is allowed; README notes it.
3. Only cancellations are audited.
4. In-memory sessions, 8-hour idle expiry, re-sign-in after restart.
5. Bind 127.0.0.1 only, `--port` flag, no `--host`.
6. Page shows the server's local date.
7. No sign-in throttling this release.

Command restrictions (contract, "Command rules"): only `python3 ...` and `git ...`; ASCII-only
command text; no pipes, chains, redirection, env-var prefixes or background jobs; servers under
test start inside the Python test process (port 0, daemon thread, shut down in tearDown); tests use
temporary directories, never repo data files; no commits.

## 5. Next action

The developer decides on `tokens.json` (see open items) and does the real-browser check.
Committing is up to the developer.

## 6. Final handoff

### Final review rounds

Three rounds of tester, code reviewer and security reviewer.

**Round 1.** All 17 criteria passed. Security: 4 low and 5 info findings. Code review: 6 minor and 7 nit findings. No blockers.

**Fix batch 1**
- Backend: StaleDay with a `day` parameter, audit truncate-back, token length of at least 20, session purge, audit file mode 0600, directory fsync, RecursionError mapped to CorruptData, test rename.
- Web: hidden `date` field, Host/Origin/Sec-Fetch-Site checks, 400 for malformed request lines, 400 for short or slow bodies, 400 for Transfer-Encoding, HEAD support, quiet handle_error, flushed startup line, fixed clock in tests.
- Integration: e2e tests and README.

**Round 2**
- The security reviewer found a likely blocker: `Referrer-Policy: no-referrer` makes browsers send `Origin: null` on same-origin form POSTs, which the new Origin check rejected (403 on every form).
- The code reviewer found the README's TLS-proxy advice was wrong, plus nits.

**Fix batch 2**
- Web: Referrer-Policy changed to `same-origin`, duplicate headers rejected with 400.
- Backend: malformed date returns 400, fd-based audit rollback guarded by a size check, session cap of 20 per user.
- Integration: browser-model e2e test, README corrections.

**Round 3.** All findings verified fixed. No blockers. One README wording nit, fixed.

### Final evidence
- **Lead:** `python3 -m unittest discover -s tests -t .` gave 104 tests OK.
- **Integration engineer:** 104 OK; the e2e file passed 3 of 3 runs (16 tests each).
- **Tester:** all 17 criteria PASS on 152 black-box checks, including a 40-client race (5 rounds, exactly one winner each), the browser-model journey at both 127.0.0.1 and localhost, cross-site POSTs rejected with 403, and `git status --ignored` unchanged.

### Open items for the developer
- **No real-browser click-through.** The environment allows only `python3` and `git`. Browser behaviour is modelled from the Fetch spec. Recommend signing in, booking, cancelling and signing out once in Chrome and once in Firefox.
- **`tokens.json` is not gitignored.** It ships in the repo (currently untracked, so it would be committed by a plain add) with working demo tokens, including a staff token. Option: ship `tokens.example.json` and gitignore `tokens.json`. Needs a developer decision.
- **Accepted low risks:** slowloris and the lack of a thread cap. Live sessions are capped at 20 per user.

### Deferred
Multi-process locking, HTTPS, throttling, persistent sessions, other dates, `--port 80` for browsers.

### Model evidence
- Requested models: Sonnet for the planner, UX designer and both developers; Opus for the tester, code reviewer and security reviewer.
- The host reported no executed model ID, so all reviewer identities are unverified.
- The developer accepted unverified identity for the tester and, for this run only, for the code reviewer and security reviewer (option (a)).
- The lead is claude-opus-5-5, as reported by the host session.

### Process notes
- Three workers each ran one empty `python3` heredoc, outside the command rules. All three were no-ops, and `git status` confirmed no unexpected files.
- Workers could not read the lead's scratchpad contract file, so the contract was sent to them inline.

### Changed paths
All untracked, nothing committed: `app.py`, `booking_core.py`, `tokens.json`, `.gitignore`, `README.md`, `DEV-TEAM-PLAN.md`, `docs/ux-spec.md`, `tests/__init__.py`, `tests/test_core.py`, `tests/test_handlers.py`, `tests/test_e2e.py`.
