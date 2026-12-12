# Room Booking

A small web app for booking meeting rooms. It shows today's grid of two rooms
(A and B) by one-hour slots from 09:00 to 17:00. Signed-in users can book a free
slot and cancel bookings, depending on their role. There is no JavaScript.

Requirements: Python 3 and the standard library only. No packages to install.

## Run

    python3 app.py [--port N]

The default port is 8000. The server listens on 127.0.0.1 only (there is no
`--host` option). Open http://127.0.0.1:8000/ (or `localhost`) and sign in with a
token. Other host names are rejected.

`app.py` reads `tokens.json`, `bookings.json` and `audit.log` from the directory
that contains `app.py`. If `tokens.json` is missing or invalid, or `bookings.json`
is corrupt, the app prints `Error: <message>` to stderr and exits with status 1.
It never overwrites a file it cannot parse.

## Tokens (`tokens.json`)

The repository ships a **demo** `tokens.json` for local testing only. Replace the
tokens with new random secrets before any real use (for example
`python3 -c "import secrets; print(secrets.token_urlsafe(24))"`).

| Name        | Role     |
|-------------|----------|
| Alice       | customer |
| Bob         | customer |
| Sam (staff) | staff    |

Format:

    {
      "_comment": "optional, ignored",
      "tokens": {
        "<token>": {"name": "Alice", "role": "customer"}
      }
    }

Names must be non-empty and unique, roles are `customer` or `staff`, and tokens
must be at least 20 characters with no leading or trailing whitespace. Anything
else makes startup fail with an error. Bookings are owned by user name.

## Data files

Both files are created next to `app.py` and are listed in `.gitignore`.

- `bookings.json`: `{"version": 1, "bookings": [...]}`. Each booking has `id`,
  `room`, `date`, `hour`, `user_name` and `created_at`. Writes are atomic
  (temp file, fsync, replace).
- `audit.log`: one JSON object per line (UTF-8), written for every successful
  cancellation (bookings are not audited):

      {"timestamp": "2026-01-05T10:15:00+01:00", "actor": {"name": "Sam (staff)", "role": "staff"},
       "booking_id": "...", "room": "A", "date": "2026-01-05", "hour": 9,
       "slot": "09:00-10:00", "booked_by": "Alice"}

  A new `audit.log` is created with mode 0600; an existing file keeps its
  current mode. The line is written and synced before the booking is removed. If
  it cannot be written, or the booking cannot then be saved, the cancellation is
  aborted and the booking stays. On any failure after bytes were written to the
  audit log, the line is truncated away if the file size is exactly as expected;
  otherwise the log is left untouched and a stray line may remain.

## Roles and permissions

- **customer**: sees each slot as Free, Booked or Yours (never other users'
  names). Can book free slots and cancel their own bookings.
- **staff**: sees who booked every slot (booked cells read "Booked by NAME").
  Can book and cancel any booking.

## HTTP routes

- `GET /` (and `HEAD /`): the grid when signed in, otherwise the sign-in form.
- `POST /login` (`token`), `POST /logout`, `POST /book` (`room`, `hour`, `date`,
  `csrf`), `POST /cancel` (`booking_id`, `csrf`).
- Successful actions redirect (303) to `/?msg=booked`, `cancelled` or `signed_out`.
- Errors: 400 bad request, 401 not signed in or bad token, 403 wrong CSRF token,
  foreign origin or not allowed, 404 unknown path or booking, 405 wrong method for
  a known path (with an `Allow` header), 409 slot already taken or stale day,
  413 body over 10000 bytes, 500 storage failure.

Every POST except sign-in needs the session's CSRF token. The session cookie is
`HttpOnly; SameSite=Strict` and never contains the token.

Day field: each book form carries a hidden `date` (the server's `today()`). If the
day has changed since the page was rendered, `/book` returns 409 instead of
booking on the new day; reload the page to continue.

Host and Origin rules (DNS-rebinding and cross-site protection):
- The `Host` header must be `127.0.0.1:<port>` or `localhost:<port>`; anything
  else gets 400. Open the app through `127.0.0.1` or `localhost` only.
- A POST with a foreign `Origin` header, or `Sec-Fetch-Site: cross-site`, gets 403.
  A POST with no `Origin` header is allowed.
- Requests with more than one `Host`, `Origin` or `Sec-Fetch-Site` header get 400.
- Requests with `Transfer-Encoding`, malformed request lines, a malformed `date`,
  or a short or slow body get 400.
- Responses use `Referrer-Policy: same-origin`, so browsers send a normal
  `Origin` on the app's own form posts.
- These checks restrict the app to direct local access; a reverse proxy is not
  supported (see Known limits).

## Tests

    python3 -m unittest discover -s tests -t .

Run this from the repository root. Tests use temporary directories and start
their own servers on random ports; they never touch the real data files.

## Known limits

- Single process only. Locking is in-process, so do not run two copies on the
  same data files.
- Booking hours that have already passed today is allowed.
- Sessions are in memory with an 8-hour idle expiry, so everyone signs in again
  after a restart.
- HTTP only, so the session cookie has no `Secure` flag. The Host and Origin
  checks restrict the app to direct local access at `127.0.0.1` or `localhost` on
  the configured port, so a TLS terminator or reverse proxy is not supported.
- `--port 80` does not work for browsers: a browser omits the port from `Host`,
  so the request gets 400.
- Each user can have at most 20 live sessions; signing in again beyond that
  evicts the oldest one.
- The page shows the server's local date.
- Each connection gets its own thread with no cap. A slow-client (slowloris)
  attack from a local process is a known, accepted low risk.
- No HTTPS and no sign-in throttling.
