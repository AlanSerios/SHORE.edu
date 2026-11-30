"""Run with python -m unittest discover -s backend/tests -p test_attendance_sessions.py."""
import sys
from pathlib import Path
import unittest
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from attendance_sessions import close_due_sessions, validate_schedule, scheduled_end, occurrence


def instant(text):
    return datetime.fromisoformat(text).astimezone(timezone.utc)


def scan(session='Morning', day='2026-11-29'):
    return {'id': 'in-1', 'email': 'student@example.com', 'event': 'Session 1',
            'session': session, 'type': 'Time In',
            'timestamp': f'{day}T{ "13:00" if session == "Afternoon" else "09:00"}:00+08:00'}


class AutomaticAttendanceTests(unittest.TestCase):
    def test_morning_boundary_and_actual_recorded_time(self):
        logs = [scan()]
        self.assertEqual(close_due_sessions(logs, [], instant('2026-11-29T11:59:59+08:00')), logs)
        after = close_due_sessions(logs, [], instant('2026-11-29T12:00:00+08:00'))
        self.assertEqual(len(after), 2)
        self.assertEqual(after[1]['timestamp'], '2026-11-29T04:00:00+00:00')
        self.assertEqual(after[1]['source'], 'automatic')
        self.assertEqual(logs, [scan()])

    def test_afternoon_ends_at_four_not_five(self):
        logs = [scan('Afternoon')]
        self.assertEqual(len(close_due_sessions(logs, [], instant('2026-11-29T15:59:59+08:00'))), 1)
        result = close_due_sessions(logs, [], instant('2026-11-29T16:00:00+08:00'))
        self.assertEqual(result[1]['timestamp'], '2026-11-29T08:00:00+00:00')

    def test_manual_early_exit_is_preserved(self):
        logs = [scan(), {**scan(), 'id': 'out', 'type': 'Time Out', 'source': 'manual',
                         'timestamp': '2026-11-29T11:00:00+08:00'}]
        self.assertEqual(close_due_sessions(logs, [], instant('2026-11-29T20:00:00+08:00')), logs)

    def test_restart_catchup_uses_end_time_and_is_idempotent(self):
        now = instant('2026-12-01T08:00:00+08:00')
        result = close_due_sessions([scan()], [], now)
        self.assertEqual(result[1]['timestamp'], '2026-11-29T04:00:00+00:00')
        self.assertEqual(close_due_sessions(result, [], now), result)
        self.assertEqual(close_due_sessions([scan()], [], now)[1]['id'], result[1]['id'])

    def test_date_session_and_person_do_not_cross_match(self):
        logs = [scan(), scan('Afternoon'), {**scan(), 'email': 'other@example.com'},
                {**scan(), 'type': 'Time Out', 'timestamp': '2026-11-28T12:00:00+08:00'}]
        result = close_due_sessions(logs, [], instant('2026-11-29T12:00:00+08:00'))
        self.assertEqual(len(result), 6)  # two morning time-outs; afternoon remains open

    def test_old_records_bad_timestamps_and_late_checkin_untouched(self):
        logs = [scan(day='2026-11-22'), {**scan(), 'timestamp': 'bad'},
                {**scan(), 'timestamp': '2026-11-29T13:00:00+08:00'}]
        self.assertEqual(close_due_sessions(logs, [], instant('2026-11-30T16:00:00+08:00')), logs)

    def test_explicit_override_and_validation(self):
        schedule = validate_schedule({'event': 'Session 1', 'session': 'Morning',
                                      'date': '2026-11-29', 'endTime': '11:30'})
        self.assertEqual(scheduled_end(scan(), [schedule]), instant('2026-11-29T11:30:00+08:00'))
        with self.assertRaises(ValueError):
            validate_schedule({'event': 'Session 1', 'session': 'Morning', 'date': 'bad', 'endTime': '25:00'})

    def test_admin_removed_automatic_exit_is_not_regenerated(self):
        logs = [{**scan(), 'suppressAutomaticTimeOut': True}]
        self.assertEqual(close_due_sessions(logs, [], instant('2026-11-29T16:00:00+08:00')), logs)

    def test_manila_occurrence_uses_local_date(self):
        log = {**scan(), 'timestamp': '2026-11-28T23:00:00+00:00'}
        self.assertEqual(occurrence(log)[3], '2026-11-29')


if __name__ == '__main__':
    unittest.main()
