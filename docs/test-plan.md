# Release integrity and inspection quality

## Highest-risk scenario

A station times out after the warehouse receives a board. Replay the prefilled EV-0014 on a fresh demo database. A second release, a jump in first-pass yield or a new history entry on retry would each be a defect.

| Case | Stimulus | Expected result |
|---|---|---|
| Thresholds | Each limit and the adjacent integers | Limits included, only neighbours outside the range fail |
| Invalid data | Missing fields, strings, bool, extra key or negative value | 422, no record |
| Simultaneous retry | 24 submissions of the same event | 1 write and 23 replays |
| Two testers | 6 new IDs for an identical passing serial | 1 release and 5 conflicts |
| Rework | Failure, pass, replay initial failure | 2 tests, 1 release, first-pass yield 0% |
| Traceability | Move held serial to a different lot | 409 with original lot preserved |
| Filter | Inspect HOLD history on a fresh demo | 3 failed events, 2 boards still held |
| Mobile | 390 px viewport | Scroll table locally while the page fits the viewport |

## Example incident report for practice

**Hypothesis** — A network retry increments inventory twice.

**Environment** — New demo database with 10 released units. POST the README request twice. Compare response status, event history and release ledger before and after each request.

**Expected** — First call returns 201. Second call returns 200 with replay set to true. Both snapshots after the first call show 11 released units. No second stock posting is permitted.

**If reproduced** — Record serial, lot, request ID, response bodies, time and the inventory discrepancy. Block release pending resolution and rerun the replay and concurrent event tests after the fix.
