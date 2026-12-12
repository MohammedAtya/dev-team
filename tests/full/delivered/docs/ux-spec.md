# UX spec: room booking

Aligned with the approved contract.

All user text is HTML-escaped (`html.escape`). No JavaScript. Every page: `<html lang="en">`, viewport meta, one inline `<style>`.

## Sign-in page (`GET /`, no session; also used for 401)
- `<title>Sign in - Room Booking</title>`, `<h1>Room Booking</h1>`.
- Error area: `<p class="flash error" role="alert">` only when there is an error.
- Form `POST /login`: `<label for="token">Access token</label>`, `<input id="token" name="token" type="password" autocomplete="off" required>`, button "Sign in".

## Main page
- `<header>`: `<h1>Room Booking</h1>`, `<p>Date: YYYY-MM-DD</p>` (server-local), `<p>Signed in as NAME (role)</p>`, form `POST /logout` (hidden csrf) with button "Sign out".
- Flash area, rendered above the grid. Info messages use `role="status"`, errors use `role="alert"`:

| Trigger | Text | Class |
|---|---|---|
| msg=booked | Room booked. | ok |
| msg=cancelled | Booking cancelled. | ok |
| msg=signed_out | You have been signed out. | ok (shown on the sign-in page) |
| error | the escaped message | error |

- Grid: `<table><caption>Bookings for DATE</caption>`. Header row: empty corner `<th scope="col">Time</th>`, `<th scope="col">Room A</th>`, `<th scope="col">Room B</th>`. 8 body rows, each starting with `<th scope="row">09:00-10:00</th>` (use the contract's slot labels).
- Cell states. Each is a `<td class="free|booked|yours">` that starts with a visible text label:
  - Free: a Book form. The button reads "Book" and has `aria-label="Book Room A 09:00-10:00"`.
  - Booked (customer view, other person's): the text "Booked".
  - Yours: "Yours" plus a Cancel form. The button reads "Cancel" and has `aria-label="Cancel Room A 09:00-10:00"`.
  - Staff view: every booked cell shows the booker name (escaped) plus a Cancel button. Same aria-label as above. When a staff member's own booking appears, show their name like any other booked cell, with class "yours".
- "My bookings": `<section><h2>My bookings</h2>`, shown to customers and staff. It is a `<ul>`. Each `<li>` reads "Room A, 09:00-10:00" plus a Cancel form with `aria-label="Cancel Room A 09:00-10:00"`. Empty state: `<p>You have no bookings today.</p>`.

## Forms
Every POST form has `<input type="hidden" name="csrf" value="...">`.
- Book: `POST /book`, hidden `room` (A or B) and hidden `hour` (start hour 9-16, e.g. 9 for 09:00-10:00), plus hidden `date` (YYYY-MM-DD, the page's date).
- Cancel: `POST /cancel`, hidden `booking_id`.
- Sign out: `POST /logout`.

## Error pages
Status codes 400/401/403/404/409/413/500 re-render the main page, with an error flash at the top. The sign-in page is used for 401. Use the status code on the HTTP response.

| Code | Message |
|---|---|
| 400 | That request was not valid. Please check it and try again. |
| 401 | Please sign in with a valid token. |
| 403 | You are not allowed to do that. |
| 404 | That page or booking was not found. |
| 405 | That method is not allowed here. |
| 409 | That slot is already booked. Choose another. |
| 409 (date changed) | The date has changed. Reload the page and try again. |
| 413 | That request was too large. |
| 500 | Something went wrong on our side. Please try again. |

## Styles (put in one `<style>` block)
```css
:root{--fg:#1a1a1a;--bg:#fff;--free:#eef7ee;--booked:#e4e4e4;--yours:#fff3c4;--line:#767676}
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
@media(prefers-color-scheme:dark){:root{--fg:#eee;--bg:#161616;--free:#1d2f1d;--booked:#333;--yours:#4a3f10;--line:#999}td.booked{color:#ddd}}
```
Free, booked and yours differ by label text, background and border weight, not by colour alone.

## Skeleton
```html
<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Room Booking</title><style>/* above */</style></head><body>
<header><h1>Room Booking</h1><p>Date: 2025-01-01</p>
<p>Signed in as Ann (customer)</p>
<form method="post" action="/logout"><input type="hidden" name="csrf" value="C"><button>Sign out</button></form></header>
<p class="flash ok" role="status">Room booked.</p>
<main><table><caption>Bookings for 2025-01-01</caption>
<thead><tr><th scope="col">Time</th><th scope="col">Room A</th><th scope="col">Room B</th></tr></thead>
<tbody><tr><th scope="row">09:00-10:00</th>
<td class="free">Free
<form method="post" action="/book"><input type="hidden" name="csrf" value="C"><input type="hidden" name="room" value="A"><input type="hidden" name="hour" value="9"><button aria-label="Book Room A 09:00-10:00">Book</button></form></td>
<td class="yours">Yours
<form method="post" action="/cancel"><input type="hidden" name="csrf" value="C"><input type="hidden" name="booking_id" value="7"><button aria-label="Cancel Room B 09:00-10:00">Cancel</button></form></td></tr>
<!-- 7 more rows; booked cell: <td class="booked">Booked</td> -->
</tbody></table>
<section><h2>My bookings</h2><ul><li>Room B, 09:00-10:00 <!-- cancel form --></li></ul>
<!-- empty: <p>You have no bookings today.</p> --></section></main></body></html>
```
Free cells also show the word "Free", so the state is clear without colour.
