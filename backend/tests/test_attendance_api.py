"""Flask attendance routes with an in-memory store; no production access."""
import ast
import copy
import datetime
import json
import re
import sys
import threading
import unittest
from pathlib import Path
from flask import Flask, request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from attendance_sessions import close_due_sessions, occurrence, scheduled_end, validate_schedule, schedule_key, parse_timestamp


class MemoryDB:
    def __init__(self): self.values = {'attendance': [], 'attendance_schedules': {}}; self.fail = False
    def reference(self, path):
        store = self
        class Reference:
            def get(self):
                if store.fail: raise RuntimeError('offline')
                return copy.deepcopy(store.values.get(path))
            def transaction(self, fn):
                value = fn(self.get())
                store.values[path] = value
                return copy.deepcopy(value)
            def child(self, key):
                class Child:
                    def set(self, value): store.values.setdefault(path, {})[key] = value
                return Child()
        return Reference()


class AttendanceAPI(unittest.TestCase):
    def setUp(self):
        self.store = MemoryDB()
        app = Flask(__name__)
        def authenticated():
            role = request.headers.get('X-Fixture-Role')
            if role is None: return {'error': 'unauthorized'}, 401
            request.current_user = {'role': role, 'email': 'student@example.com' if role == 'student' else 'staff@example.com'}
        app.before_request(authenticated)
        def load(collection, **kwargs):
            if collection == 'users': return [{'email': 'student@example.com'}, {'email': 'other@example.com'}]
            value = self.store.reference(collection).get()
            return list(value.values()) if isinstance(value, dict) else (value or [])
        g = dict(app=app, request=request, db=self.store, json=json, re=re, datetime=datetime,
                 threading=threading, ATTENDANCE_FILE='attendance', USERS_FILE='users',
                 _CACHE={}, _CACHE_LOCK=threading.Lock(), load_json=load,
                 token_required=lambda **kw: lambda fn: fn,
                 close_due_sessions=close_due_sessions, occurrence=occurrence, scheduled_end=scheduled_end,
                 validate_schedule=validate_schedule, schedule_key=schedule_key, parse_timestamp=parse_timestamp)
        names = {'AttendanceRejected', '_attendance_records', '_invalidate_attendance_cache',
                 '_reconcile_attendance', 'attendance_schedules', 'correct_attendance',
                 'get_attendance', 'add_attendance', 'delete_attendance', 'save_attendance_checklist', 'delete_attendance_batch'}
        tree = ast.parse((ROOT/'server.py').read_text(encoding='utf8'))
        nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), 'server.py', 'exec'), g)
        self.client = app.test_client()
        self.staff = {'X-Fixture-Role': 'admin'}
        self.day = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat()

    def seed(self, hour='09:00'):
        record = {'id': 'in-1', 'email': 'student@example.com', 'event': 'Session 1', 'session': 'Morning',
                  'type': 'Time In', 'timestamp': f'{self.day}T{hour}:00+08:00'}
        self.store.values['attendance'] = [record]
        # Make the fixture due irrespective of the host's current time of day.
        self.store.values['attendance_schedules'] = {'s': validate_schedule(
            {'event':'Session 1','session':'Morning','date':self.day,'endTime':'09:05'})}
        return record

    def test_reads_catch_up_persist_and_filter_students(self):
        self.seed('00:00')
        self.store.values['attendance_schedules']['s']['endsAt'] = f'{self.day}T00:01:00+08:00'
        self.store.values['attendance'].append({'id':'other', 'email':'other@example.com','type':'Time In',
                                               'event':'Session 1','session':'Morning','timestamp':f'{self.day}T00:00:00+08:00'})
        r = self.client.get('/api/attendance', headers=self.staff)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json['attendance']), 4)
        self.assertEqual(len(self.client.get('/api/attendance', headers=self.staff).json['attendance']), 4)
        own = self.client.get('/api/attendance', headers={'X-Fixture-Role':'student'})
        self.assertEqual(len(own.json['attendance']), 2)
        self.assertTrue(all(log['email'] == 'student@example.com' for log in own.json['attendance']))

    def test_schedule_role_and_validation(self):
        self.assertEqual(self.client.get('/api/attendance/schedules').status_code, 401)
        self.assertEqual(self.client.put('/api/attendance/schedules',json={},headers={'X-Fixture-Role':'student'}).status_code,403)
        self.assertEqual(self.client.put('/api/attendance/schedules',json={},headers=self.staff).status_code,400)
        r=self.client.get('/api/attendance/schedules',headers=self.staff)
        self.assertEqual(r.json['defaults']['Afternoon'], '16:00')

    def test_database_failure_returns_retryable_error(self):
        self.store.fail=True
        self.assertEqual(self.client.get('/api/attendance',headers=self.staff).status_code,503)

    def test_manual_timeout_without_checkin_rejected(self):
        r=self.client.post('/api/attendance',json={'email':'student@example.com','event':'Unscheduled',
            'session':'Afternoon','type':'Time Out'},headers=self.staff)
        self.assertEqual(r.status_code,400)

    def test_only_staff_can_scan(self):
        self.assertEqual(self.client.post('/api/attendance',json={},headers={'X-Fixture-Role':'student'}).status_code,403)

    def test_session_sheet_delete_is_scoped_and_archived(self):
        first = self.seed()
        second = dict(first, id='another-day', timestamp='2026-11-22T09:00:00+08:00')
        self.store.values['attendance'].append(second)
        body = {'ids':['in-1','another-day'], 'event':'Session 1', 'date':self.day}
        response=self.client.post('/api/attendance/delete-batch',json=body,headers=self.staff)
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.store.values['attendance'],[second])
        archives=self.store.values['attendance_deletion_history']
        self.assertEqual(next(iter(archives.values()))['records'],[first])
        self.assertEqual(self.client.post('/api/attendance/delete-batch',json=body,headers=self.staff).status_code,200)

    def test_session_sheet_delete_needs_admin(self):
        self.assertEqual(self.client.post('/api/attendance/delete-batch',json={},headers={'X-Fixture-Role':'student'}).status_code,403)

    def test_checklist_saves_selected_accounts_once(self):
        body = {'emails':['student@example.com','other@example.com','STUDENT@example.com'],
                'event':'Session 1','session':'Morning','timestamp':'2026-11-29T09:00:00+08:00'}
        first=self.client.post('/api/attendance/checklist',json=body,headers=self.staff)
        self.assertEqual(first.status_code,200)
        self.assertEqual(first.json['savedCount'],2)
        self.assertEqual(len([log for log in self.store.values['attendance'] if log['type']=='Time In']),2)
        second=self.client.post('/api/attendance/checklist',json=body,headers=self.staff)
        self.assertEqual(second.json['savedCount'],0)
        self.assertEqual(second.json['alreadyRecordedCount'],2)

    def test_checklist_invalid_user_and_non_admin_cannot_write(self):
        body = {'emails':['missing@example.com'],'event':'Session 1','session':'Morning','timestamp':'2026-11-29T09:00:00+08:00'}
        self.assertEqual(self.client.post('/api/attendance/checklist',json=body,headers=self.staff).status_code,400)
        self.assertEqual(self.store.values['attendance'],[])
        self.assertEqual(self.client.post('/api/attendance/checklist',json=body,headers={'X-Fixture-Role':'volunteer'}).status_code,403)

    def test_checklist_rejects_arrival_after_session_end(self):
        body = {'emails':['student@example.com'],'event':'Session 1','session':'Morning','timestamp':'2026-11-29T13:00:00+08:00'}
        self.assertEqual(self.client.post('/api/attendance/checklist',json=body,headers=self.staff).status_code,400)

    def test_auto_exit_correction_is_audited_and_can_be_removed(self):
        self.seed('00:00')
        self.store.values['attendance_schedules']['s']['endsAt']=f'{self.day}T00:02:00+08:00'
        logs=self.client.get('/api/attendance',headers=self.staff).json['attendance']
        auto=next(log for log in logs if log['type']=='Time Out')
        r=self.client.patch('/api/attendance/'+auto['id'],json={'timestamp':f'{self.day}T00:01:00+08:00','reason':'Left early'},headers=self.staff)
        self.assertEqual(r.status_code,200)
        corrected=self.store.values['attendance'][-1]
        self.assertEqual(corrected['source'],'manual_correction')
        self.assertEqual(corrected['corrections'][0]['source'],'automatic')
        self.assertEqual(len(self.client.get('/api/attendance',headers=self.staff).json['attendance']),2)


if __name__ == '__main__': unittest.main()
