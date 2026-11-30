"""Attendance occurrence identity and deterministic scheduled time-outs."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import hashlib
import re

MANILA = ZoneInfo('Asia/Manila')
DEFAULT_END_TIMES = {'Morning': '12:00', 'Afternoon': '16:00'}
AUTO_TIMEOUT_EFFECTIVE_DATE = '2026-11-29'


def parse_timestamp(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        # Historical browser timestamps without offsets were local Philippine time.
        return parsed.replace(tzinfo=MANILA) if parsed.tzinfo is None else parsed
    except (TypeError, ValueError):
        return None


def occurrence(log):
    stamp = parse_timestamp(log.get('timestamp'))
    if not stamp:
        return None
    return (str(log.get('email') or '').strip().lower(),
            str(log.get('event') or '').strip(), log.get('session') or 'Morning',
            stamp.astimezone(MANILA).date().isoformat())


def validate_schedule(data):
    if not isinstance(data, dict):
        raise ValueError('Provide a session schedule.')
    event = str(data.get('event') or '').strip()
    session = data.get('session')
    date = str(data.get('date') or '')
    end_time = str(data.get('endTime') or '')
    if not event or len(event) > 160 or session not in ('Morning', 'Afternoon'):
        raise ValueError('An event and Morning or Afternoon session are required.')
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', end_time):
        raise ValueError('Use a valid date (YYYY-MM-DD) and endTime (HH:MM, Philippine time).')
    try:
        end = datetime.fromisoformat(f'{date}T{end_time}').replace(tzinfo=MANILA)
    except ValueError as exc:
        raise ValueError('Invalid session date.') from exc
    return {'event': event, 'session': session, 'date': date, 'endTime': end_time,
            'endsAt': end.astimezone(timezone.utc).isoformat(), 'timezone': 'Asia/Manila'}


def schedule_key(schedule):
    text = '\0'.join(str(schedule.get(k) or '') for k in ('event', 'session', 'date'))
    return hashlib.sha256(text.encode()).hexdigest()


def scheduled_end(log, schedules):
    identity = occurrence(log)
    if not identity:
        return None
    for schedule in schedules:
        if (schedule.get('event'), schedule.get('session'), schedule.get('date')) == identity[1:]:
            return parse_timestamp(schedule.get('endsAt'))
    if (identity[3] >= AUTO_TIMEOUT_EFFECTIVE_DATE or log.get('source') == 'checklist') and identity[2] in DEFAULT_END_TIMES:
        return parse_timestamp(f'{identity[3]}T{DEFAULT_END_TIMES[identity[2]]}')
    return None


def close_due_sessions(logs, schedules, now):
    """Add one time-out per checked-in occurrence; preserve all existing records."""
    result = list(logs)
    closed = {occurrence(log) for log in logs if log.get('type') == 'Time Out'}
    for log in logs:
        if log.get('type') != 'Time In':
            continue
        identity = occurrence(log)
        if not identity or not identity[0] or identity in closed or log.get('suppressAutomaticTimeOut'):
            continue
        end = scheduled_end(log, schedules)
        checked_in = parse_timestamp(log.get('timestamp'))
        if not end or checked_in > end or end > now:
            continue
        digest = hashlib.sha256('\0'.join(identity).encode()).hexdigest()
        result.append({'id': f'auto-timeout-{digest}', 'email': identity[0], 'event': identity[1],
                       'session': identity[2], 'type': 'Time Out',
                       'timestamp': end.astimezone(timezone.utc).isoformat(), 'source': 'automatic',
                       'reason': 'scheduled_session_end', 'timeInId': log.get('id'),
                       'processedAt': now.astimezone(timezone.utc).isoformat()})
        closed.add(identity)
    return result
