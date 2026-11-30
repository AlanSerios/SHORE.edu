# Automatic Attendance Time Out

Default session endings use Asia/Manila time: Morning at 12:00 and Afternoon at 16:00.
Defaults apply to check-ins dated November 29, 2026 onward. Earlier records stay unchanged
unless an administrator explicitly supplies a dated schedule override or records new
backdated attendance through the checklist. Existing historical records stay unchanged.

An existing Time In is required. Account sign-in/sign-out does not record attendance.
An early manual Time Out takes precedence. Each occurrence is identified by email,
event, Morning/Afternoon session, and Philippine date.

While the service is awake, a background worker checks every 60 seconds. Attendance
reads also reconcile overdue sessions, so a sleeping/restarted Render service catches
up. The recorded attendance time is the scheduled ending; `processedAt` states when
the database record was actually created. This does not keep a free Render service awake.

Attendance writes use Firebase transactions and return an error if persistence fails.
Automatic records include `source: automatic`, `reason: scheduled_session_end`, and
the original `timeInId`. Manual records include `source: manual` and `recordedBy`.
The existing frontend can display the resulting times; it has no controls yet for
schedule overrides, correction history, or automatic/manual labels.

## Staff APIs

All require a valid bearer session. These operations do not accept a body email as
authentication.

- `POST /api/attendance/checklist`: administrators can mark selected registered accounts
  using `{"emails":["volunteer@example.com"],"event":"Session 1","session":"Morning",
  "timestamp":"2026-11-29T09:00:00+08:00"}`. The timestamp is the actual arrival time
  declared by staff, while `recordedAt` retains when the checklist was saved. Unknown
  accounts, future arrivals, and arrivals at/after the scheduled ending are rejected.
  Already-present accounts are skipped. The whole save is one transaction, so retries
  do not duplicate attendance. Due exits are generated in that same transaction.

- `GET /api/attendance/schedules`: staff can inspect defaults and dated overrides.
- `POST /api/attendance/delete-batch`: administrators can delete a displayed session-sheet
  row using `ids`, `event`, and `date`. Only the specified IDs matching that event and
  Philippine date are removed in one transaction. A recovery copy is saved under
  `attendance_deletion_history` before deletion. Repeating the request is safe.
- `PUT /api/attendance/schedules`: administrators can set a dated override using
  `{"event":"Session 1","session":"Morning","date":"2026-11-29","endTime":"11:30"}`.
  Date and time are Philippine local time. These overrides live in `attendance_schedules`.
- `PATCH /api/attendance/<log_id>`: administrators can correct a Time Out using
  `{"timestamp":"2026-11-29T11:15:00+08:00","reason":"Left early; confirmed by teacher"}`.
  It must be on the same Philippine date, at/after check-in, and not in the future.
  Prior timestamp/source and actor/reason are retained in `corrections`.
- Deleting an automatic Time Out suppresses its regeneration on that check-in.
  Deleting a mistaken check-in also removes its paired automatic Time Out.

Configure the end time before the session ends: an already-generated exit is an
attendance record, so changing a schedule does not silently rewrite it. Use correction
with a reason when an existing exit is wrong.

## Verification

`python -m unittest discover -s backend/tests -p "test_attendance*.py" -v`

The tests use fixtures and an in-memory store. They do not create production attendance.
Set `ATTENDANCE_AUTO_TIMEOUT_WORKER=0` for server import smoke tests and local tools
that must not start the background reconciler. Leave the default enabled in deployment.
