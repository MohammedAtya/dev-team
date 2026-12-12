# UX-SPEC: Room booking page (T2)

Covers AC2, AC3, AC4, AC6, AC10, AC14. Server-rendered, no JavaScript. Single page: GET /.

## 1. Page structure (in order)
1. `<!doctype html><html lang="en">`, `<meta charset="utf-8">`, viewport `width=device-width, initial-scale=1`.
2. `<title>Room booking - YYYY-MM-DD</title>`
3. `<main>` containing:
   - `<h1>Room booking</h1>`
   - `<p>Today: <time datetime="2026-12-13">Sunday 13 December 2026</time> (2026-12-13)</p>` (human-readable plus ISO; use English day/month names, not locale-dependent strftime).
   - Status region (only if a message exists): success `<p role="status" class="msg ok">TEXT</p>`, error `<p role="alert" class="msg err">TEXT</p>`. Placed directly under the date, above the table. The message text itself says what happened; `.msg` also gets a thick left border and bold text so colour is not the only cue.
   - `<div class="wrap">` (scroll wrapper) containing the table.

## 2. Table
- Orientation: rows = time slots, columns = rooms. Justification: 8 rows x 2 columns fits phone width without horizontal scrolling and reads like a day schedule.
- `<table><caption>Bookings for 2026-12-13, rooms A and B</caption>`
- `<thead><tr><th scope="col">Time</th><th scope="col">Room A</th><th scope="col">Room B</th></tr></thead>`
- `<tbody>`: 8 `<tr>`, each `<th scope="row">09:00-10:00</th>` then 2 `<td>` (A then B). Slot labels: 09:00-10:00 ... 16:00-17:00. Exactly 16 `<td>` cells (AC2); no other cells.

### Free cell (`<td class="free">`)
```
<span class="state">Free</span>
<form method="post" action="/book">
  <input type="hidden" name="room" value="A">
  <input type="hidden" name="slot" value="09:00">
  <input type="hidden" name="date" value="2026-12-13">
  <label class="vh" for="n-A-0900">Your name for Room A, 09:00-10:00</label>
  <input id="n-A-0900" name="name" type="text" maxlength="40" required autocomplete="off">
  <button type="submit">Book</button>
</form>
```
Input ids unique per cell (`n-{room}-{slot without colon}`). `slot` value is the start time ("09:00").

### Booked cell (`<td class="booked">`)
```
<span class="state">Booked</span> by <strong>NAME_ESCAPED</strong>
<form method="post" action="/cancel">
  <input type="hidden" name="room" value="A">
  <input type="hidden" name="slot" value="09:00">
  <input type="hidden" name="date" value="2026-12-13">
  <button type="submit" aria-label="Cancel Room A, 09:00-10:00">Cancel</button>
</form>
```
Accessible name of Cancel includes room and time (via aria-label; visible text "Cancel" is a prefix of it, satisfying label-in-name). Visible text of the cell must contain the word "Free" or "Booked" (AC2 labelling).

### Escaping
All user-supplied text (names) must go through `html.escape(s, quote=True)` in every place: element text and any attribute. Never build markup from unescaped data. Hidden field values come from server constants/today, not echoed request data.

## 3. Messages (exact text, one-shot via redirect, e.g. `/?msg=CODE`; map CODE to text server-side, never echo arbitrary query text)
| Outcome | Role | Text |
|---|---|---|
| booked ok | status | `Booked Room A, 09:00-10:00 for NAME.` (NAME escaped) |
| cancelled ok | status | `Cancelled Room A, 09:00-10:00.` |
| conflict | alert | `Slot already booked by someone else.` |
| nothing to cancel | alert | `Nothing to cancel: that slot is already free.` |
| stale page (date != today) | alert | `The page is out of date, please reload.` |
| name empty/whitespace | alert | `Please enter a name.` |
| name too long | alert | `Name must be 40 characters or fewer.` |
| name has control chars | alert | `Name contains invalid characters.` |
| invalid room or slot / missing field | alert | `Invalid room or time slot.` |
| save error | alert | `Could not save the booking, please try again.` |
| request too large | alert | `Request too large.` |

Notes: ok message is shown once (redirect target renders it, reload of / shows none; use a query code or one-shot cookie, developer's choice). Error responses may either 303 to / with the message or render the page directly with a 4xx status; both must show the exact text in a `role="alert"` element. Request too large: 413 (page with message, or plain text containing the same words). Unknown path 404 / wrong method 405 are plain minimal pages, no spec needed.

## 4. Minimal inline CSS (single `<style>` block)
- `body{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;font-size:1rem;line-height:1.4;margin:0 auto;padding:16px;max-width:48rem;color:#1a1a1a;background:#fff}`
- `.wrap{overflow-x:auto}` `table{border-collapse:collapse;width:100%}` `th,td{border:1px solid #767676;padding:8px 10px;text-align:left;vertical-align:top}`
- `td.free{background:#f1f8f1}` `td.booked{background:#fdf1e0}` (subtle; text "Free"/"Booked" is the real signal). `.state{font-weight:700;display:block}`
- `.msg{padding:8px 12px;border-left:6px solid;font-weight:600}` `.ok{background:#e6f4e6;border-color:#1b5e20}` `.err{background:#fdeaea;border-color:#8b0000}` (text colour stays #1a1a1a, contrast above 4.5:1).
- `input[type=text]{width:100%;max-width:12rem;box-sizing:border-box;padding:6px;font:inherit}` `button{padding:6px 12px;font:inherit;min-height:44px}`
- `:focus{outline:3px solid #0050b3;outline-offset:2px}` (never remove outlines).
- `.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}` (visually hidden label).
- `@media (max-width:480px){th,td{padding:6px}}`; no fixed widths so the page works at 320px; table scrolls inside `.wrap` if needed.

## 5. Accessibility checklist (tester, AC14)
1. Exactly one `<h1>`; `<html lang="en">`; non-empty `<title>`.
2. One real `<table>` with `<caption>`; header cells are `<th>` with `scope="col"` (Time, Room A, Room B) and `scope="row"` (8 slot labels); no layout tables.
3. 16 `<td>` cells; each contains the visible word "Free" or "Booked".
4. Every text input has an associated `<label for>` (or aria-label) naming room and time; ids unique; `maxlength="40"` and `required` present.
5. Every Cancel button's accessible name contains room and time; every Book button is a real `<button type="submit">`.
6. Free vs booked is distinguishable without colour (the words, plus bold state label); success/error distinguished by text, border and role, not colour alone.
7. Success message has `role="status"`, error message has `role="alert"`; absent when no message; shown only once.
8. Viewport meta present; no horizontal page scroll at 320px (table may scroll inside `.wrap`).
9. Focus outline not suppressed; all controls reachable and usable by keyboard in DOM order; no JavaScript.
10. Names such as `<script>alert(1)</script>` or `"><b>` appear escaped (`&lt;script&gt;`) in text and in attributes.
