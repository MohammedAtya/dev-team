# Small, Large, Full and risky Maintenance live trials

From the repository root, run:

```sh
python3 tests/replay_builds.py
```

Each trial ran in Claude Code 2.1.346 from a fresh checkout with the skills installed. The developer's messages were the request, one approval of the plan and roster, and, for Large, the decision on unverified sign-offs. Each preset folder holds what the team delivered (`delivered/`) and the planner's final project record (`team-record.md`). `small/baseline/` is the notes CLI before the change. The risky Maintenance trial started from `full/delivered/`, so `maintenance-risky/` holds its change as `change.patch`, which the replay applies to that baseline.

| Preset | Request | Roster as approved |
| --- | --- | --- |
| Small | Add `search` and `delete` to an existing notes CLI | Lead/tester/reviewer, planner, developer |
| Large | Two-room booking web app with simultaneous-booking safety and a JSON store | Lead, planner, UX designer, storage developer, web developer and integration owner, independent tester, fresh-context code reviewer |
| Full | The same app with token sign-in, customer and staff permissions, and an audit log of cancellations | Lead, planner, UX designer, backend developer, web developer, integration engineer, independent tester, code reviewer, security reviewer |
| Maintenance, risky | Change the Full app so customers can't cancel a slot that has started, and staff late cancellations are flagged in the audit log | Lead/tester, planner, developer, plus a fourth fresh-context reviewer/tester proposed because the change touches permissions |

The replay copies each delivered project to a temporary directory, runs the team's own suite, and then runs independent checks the team did not write:

- **Small:** search and delete behavior from outside the CLI, including the defect the lead found during review.
- **Large:** starts `app.py` as a separate process, which the trial's command rules prevented the team from doing. It fires 30 simultaneous bookings at one slot, restarts the app, and cancels the booking.
- **Maintenance, risky:** applies the patch, runs the team's 123 tests, then seeds a booking from yesterday and one for tomorrow. It checks that the customer is refused on the started slot with nothing written, can still cancel the future slot, and that the staff cancellation is logged with `"late": true`.
- **Full:** signs in each demo user over HTTP. It checks that a customer can't see another customer's name or cancel their booking, that a wrong CSRF token is refused, and that a staff cancellation writes one complete audit line.

The same Full flow was also run once in real Chrome, with a separate browser context per user. That closed the gap the team reported because no browser was available. Details are in the [release record](../docs/release-record.md).
