"""Offline regression checks. No Firebase reads or writes."""
import ast
import json
import re
import secrets
import threading
import unicodedata
from pathlib import Path
from flask import Flask, request, jsonify

root = Path(__file__).resolve().parents[2]
tree = ast.parse((root / 'server.py').read_text(encoding='utf8'))
names = {'_normalize_roster_name', '_roster_tokens_are_subset', '_roster_name_anchor_tokens',
         '_student_name_variants', '_canonical_student_name', '_name_match_rank',
         'find_roster_matches', '_resolve_roster_name', '_own_tracker_record', 'register', 'validate_roster_name', 'RateLimiter'}
nodes = []
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names:
        node.decorator_list = []
        nodes.append(node)
roster = ['Ladra John Zhie S', 'Lajot, Dorwin Jr., H.', 'Carnoso Broswyne V.',
          'Viadnes, Marry Angel H.', 'Mary Angel Viadnes', 'Cruz, Ana M.', 'Cruz, Ana P.']
aliases = {'angel': {'name': 'Viadnes, Marry Angel H.', 'aliases': ['Mary Angel Viadnes']}}
app = Flask(__name__)
class Store:
    def __init__(self): self.records = []
    def reference(self, path): return self
    def transaction(self, fn):
        # An intervening registration appears after the request's cached read.
        self.records = fn([{'email': 'other@shoreskwela.com'}] + self.records)
store = Store()
g = dict(re=re, json=json, secrets=secrets, unicodedata=unicodedata,
         threading=threading, time=__import__('time'), app=app, request=request, jsonify=jsonify,
         STUDENTS_FILE='students', VOLUNTEERS_FILE='volunteers', USERS_FILE='users', db=store,
         load_json=lambda k: roster if k == 'students' else [], load_dict=lambda k: aliases,
         _invalidate_collections=lambda *_names: None,
         sanitize_text=lambda s:s, generate_password_hash=lambda s:'test-hash',
         sanitize_user_record=lambda u:{k:v for k,v in u.items() if 'hash' not in k},
         create_jwt_token=lambda u:'test-token', _CACHE={}, _CACHE_LOCK=threading.Lock())
exec(compile(ast.Module(body=nodes, type_ignores=[]), 'server.py', 'exec'), g)
g['_RATE_LIMITER'] = g['RateLimiter']()
for entered, expected in [('John Zhie Ladra', 'Ladra John Zhie S'), ('Lajot Dorwin', 'Lajot, Dorwin Jr., H.'),
                          ('Carnoso Broswyne', 'Carnoso Broswyne V.'), ('Mary Angel Viadnes', 'Viadnes, Marry Angel H.')]:
    assert g['_resolve_roster_name'](entered, 'student')[0] == expected, entered
assert g['_resolve_roster_name']('Ana Cruz', 'student')[2] == 'roster_name_ambiguous'
assert g['_resolve_roster_name']('Ana Maria Cruz', 'student')[0] == 'Cruz, Ana M.'
assert g['_resolve_roster_name']('Ana M Cruz', 'student')[0] == 'Cruz, Ana M.'
assert g['_resolve_roster_name']('Ladra', 'student')[0] is None
assert g['_resolve_roster_name']('John Zhie Ladraa', 'student')[0] is None
angel = {'name':'Viadnes, Marry Angel H.', 'email':'angel@example.com'}
records = {'Mary Angel Viadnes': {'name':'Mary Angel Viadnes', 'total':88}}
assert g['_own_tracker_record'](records, angel)[1]['total'] == 88
assert g['_own_tracker_record']({'x':dict(records['Mary Angel Viadnes'], email='someoneelse@example.com')}, angel) is None
assert g['_own_tracker_record']({'a':records['Mary Angel Viadnes'], 'b':records['Mary Angel Viadnes']}, angel) is None
for n in range(25):
    with app.test_request_context('/api/users/validate-roster-name', method='POST', json={'role':'student','name':'John Zhie Ladra'}):
        response = g['validate_roster_name']()
        assert response.status_code == 200, n
payload = {'role':'student','name':'John Zhie Ladra','email':'newstudent','password':'Testing123!','pin':'1234'}
with app.test_request_context('/api/users/register', method='POST', json=payload):
    response, status = g['register']()
    assert status == 201
assert {u['email'] for u in store.records} == {'other@shoreskwela.com','newstudent@shoreskwela.com'}
with app.test_request_context('/api/users/register', method='POST', json=payload):
    response, status = g['register']()
    assert status == 400 and response.json['code'] == 'account_exists'
def fail_transaction(fn): raise RuntimeError('database unavailable')
store.transaction = fail_transaction
with app.test_request_context('/api/users/register', method='POST', json=dict(payload, email='another')):
    response, status = g['register']()
    assert status == 503 and response.json['code'] == 'registration_unavailable'
print('PASS: name variants, ambiguity and privacy, Angel alias, shared Wi-Fi, concurrent account save, duplicate and outage handling')
