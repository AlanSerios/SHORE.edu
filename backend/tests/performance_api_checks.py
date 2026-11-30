"""Performance invariants against an isolated in-memory database; never production."""
import base64
import copy
import io
import os
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

os.environ['ATTENDANCE_AUTO_TIMEOUT_WORKER'] = '0'
from tracker_import_api_checks import server, FakeDatabase
from PIL import Image


class PerformanceAPI(unittest.TestCase):
    def setUp(self):
        self.db = FakeDatabase()
        self.db.store['users'] = [{'email': 'admin@example.test', 'name': 'Admin', 'role': 'admin', 'password_hash': 'secret'}]
        self.patch = patch.object(server, 'db', self.db)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        with server._CACHE_LOCK:
            server._CACHE.clear()
            server._COLLECTION_LOCKS.clear()
        server._profile_picture_bytes.cache_clear()
        self.client = server.app.test_client()

    def auth(self, method, path, **kwargs):
        with patch.object(server, 'decode_jwt_token', return_value={'email':'admin@example.test', 'role':'admin'}):
            return getattr(self.client, method)(path, headers={'Authorization':'Bearer fixture'}, **kwargs)

    def test_avatar_is_separate_resized_cached_and_preserves_original(self):
        image = Image.new('RGB', (1200, 800), '#2563eb')
        buffer = io.BytesIO()
        image.save(buffer, 'PNG')
        picture = 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode()
        self.db.store['users'][0]['profilePicture'] = picture
        response = self.auth('get', '/api/users')
        self.assertEqual(response.status_code, 200)
        url = response.json['users'][0]['profilePicture']
        self.assertTrue(url.startswith('/api/avatars/'))
        self.assertNotIn(b'secret', response.data)
        self.assertLess(len(response.data), 1000)
        avatar = self.client.get(url)
        self.assertEqual(avatar.status_code, 200)
        self.assertEqual(avatar.mimetype, 'image/webp')
        with Image.open(io.BytesIO(avatar.data)) as resized:
            self.assertEqual(resized.size, (320, 213))
        self.assertIn('private', avatar.headers['Cache-Control'])
        self.assertEqual(self.client.get(url, headers={'If-None-Match':avatar.headers['ETag']}).status_code, 304)
        self.assertEqual(self.client.get('/api/avatars/'+'0'*64).status_code, 404)
        self.assertEqual(self.client.get('/api/avatars/invalid').status_code, 404)
        changed = self.auth('put', '/api/users/admin@example.test', json={'name':'Edited Admin','profilePicture':url})
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.db.store['users'][0]['name'], 'Edited Admin')
        self.assertEqual(self.db.store['users'][0]['profilePicture'], picture)

    def test_external_avatar_and_animated_picture_stay_usable(self):
        user = {'email':'a@example.test','profilePicture':'https://example.test/photo.jpg'}
        self.assertEqual(server.sanitize_user_record(user)['profilePicture'], user['profilePicture'])
        frames = [Image.new('RGB',(8,8),color) for color in ('red','blue')]
        output = io.BytesIO()
        frames[0].save(output,'GIF',save_all=True,append_images=frames[1:],duration=100,loop=0)
        uri = 'data:image/gif;base64,'+base64.b64encode(output.getvalue()).decode()
        raw,mime = server._profile_picture_bytes(uri)
        self.assertEqual(raw,output.getvalue())
        self.assertEqual(mime,'image/gif')

    def test_summary_keeps_streak_fields_without_private_preferences(self):
        self.db.store['users'][0].update({'equippedBorder':'fire','appliedScholarships':['private']})
        summary = self.auth('get','/api/users?view=summary')
        self.assertEqual(set(summary.json['users'][0]), {'name','email','role','equippedBorder'})
        self.assertEqual(self.client.get('/api/users?view=summary').status_code,401)

    def test_inventory_get_does_not_write_and_keeps_saved_stock(self):
        self.db.store['inventory'] = [{'id':1,'name':'Custom Paper','price':8,'stock':2}]
        before = copy.deepcopy(self.db.store)
        with patch.object(server,'save_json') as save:
            one = self.client.get('/api/inventory')
            two = self.client.get('/api/inventory')
            self.assertEqual(one.status_code,200)
            self.assertEqual(one.json,two.json)
            self.assertEqual(one.json['inventory'][0]['stock'],2)
            self.assertEqual(len(one.json['inventory']),11)
            save.assert_not_called()
        self.assertEqual(self.db.store,before)

    def test_local_app_allows_same_origin_attendance_camera(self):
        response=self.client.get('/api/inventory')
        self.assertIn('camera=(self)', response.headers['Permissions-Policy'])
        self.assertIn('microphone=()', response.headers['Permissions-Policy'])

    def test_unrelated_collection_reads_can_overlap(self):
        barrier = threading.Barrier(2)
        class DB:
            def reference(self, name):
                class Ref:
                    def get(self):
                        barrier.wait(timeout=2)
                        return [{'name':name}]
                return Ref()
        with patch.object(server,'db',DB()), ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(server.load_json,'alpha')
            b = pool.submit(server.load_json,'beta')
            self.assertEqual(a.result(timeout=3),[{'name':'alpha'}])
            self.assertEqual(b.result(timeout=3),[{'name':'beta'}])

    def test_first_border_purchase_works_without_a_prior_inventory_write(self):
        self.db.store['inventory'] = []
        for name in ('purchases','attendance','recitations'):
            self.db.store[name] = []
        def save(name, value):
            self.db.store[name] = copy.deepcopy(value)
            with server._CACHE_LOCK:
                server._CACHE.pop(name,None)
        with patch.object(server,'save_json',side_effect=save):
            response=self.auth('post','/api/inventory/purchase',json={'itemId':'border_fire'})
        self.assertEqual(response.status_code,200)
        self.assertIn('border_fire', self.db.store['users'][0]['ownedBorders'])
        self.assertEqual(len(self.db.store['purchases']),1)
        self.assertEqual(next(i for i in self.db.store['inventory'] if i['id']=='border_fire')['stock'],99998)

    def test_same_collection_misses_coalesce_and_returns_are_isolated(self):
        entered = threading.Event()
        release = threading.Event()
        calls = []
        class DB:
            def reference(self,name):
                class Ref:
                    def get(self):
                        calls.append(name)
                        entered.set()
                        release.wait(2)
                        return [{'nested':{'count':1}}]
                return Ref()
        with patch.object(server,'db',DB()), ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(server.load_json,'shared')
            self.assertTrue(entered.wait(2))
            b=pool.submit(server.load_json,'shared')
            release.set()
            first,second=a.result(3),b.result(3)
        first[0]['nested']['count']=20
        self.assertEqual(second[0]['nested']['count'],1)
        self.assertEqual(server.load_json('shared')[0]['nested']['count'],1)
        self.assertEqual(calls,['shared'])

    def test_newer_save_wins_over_inflight_read(self):
        entered=threading.Event()
        release=threading.Event()
        class DB:
            def reference(self,name):
                class Ref:
                    def get(self): entered.set(); release.wait(2); return [{'version':'old'}]
                    def set(self, value): pass
                return Ref()
        with patch.object(server,'db',DB()), ThreadPoolExecutor(max_workers=1) as pool:
            pending=pool.submit(server.load_json,'versioned')
            self.assertTrue(entered.wait(2))
            server.save_json('versioned',[{'version':'new'}])
            release.set()
            pending.result(3)
            self.assertEqual(server.load_json('versioned'),[{'version':'new'}])

    def test_strict_expired_reads_raise_and_do_not_hide_database_outage(self):
        server._CACHE['strict'] = ([{'old':True}],time.time()-30)
        with patch.object(self.db,'reference',side_effect=RuntimeError('offline')):
            with self.assertRaises(RuntimeError): server.load_json('strict',strict=True)
            with self.assertRaises(RuntimeError): server.load_json('strict',require_fresh=True)


if __name__ == '__main__':
    unittest.main()
