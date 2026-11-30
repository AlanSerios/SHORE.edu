"""Confirmed saves and concurrent shop operations, using an isolated memory DB."""
import copy
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from tracker_import_api_checks import FakeDatabase, FakeReference, server
from shop_transactions import ChangeRejected, balance, redeem, records


class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDatabase()
        self.db.store = {
            'users': [{'email': 'admin@example.test', 'role': 'admin'},
                      {'email': 'a@example.test', 'role': 'student', 'name': 'A'},
                      {'email': 'b@example.test', 'role': 'student', 'name': 'B'}],
            'recitations': [{'studentEmail': account, 'score': 20} for account in ('a@example.test', 'b@example.test')],
            'inventory': [{'id': 'limited', 'name': 'Limited reward', 'stock': 1, 'price': 75},
                          {'id': 'other', 'name': 'Other reward', 'stock': 5, 'price': 75}],
            'unrelated': {'preserve': True},
        }
        patcher = patch.object(server, 'db', self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        actor = patch.object(server, 'get_current_user', side_effect=lambda: {
            'email': server.request.headers.get('X-Fixture-Email', 'a@example.test'),
            'role': 'admin' if server.request.headers.get('X-Fixture-Email') == 'admin@example.test' else 'student'})
        actor.start()
        self.addCleanup(actor.stop)
        with server._CACHE_LOCK:
            server._CACHE.clear()
            server._CACHE_GENERATIONS.clear()
            server._COLLECTION_LOCKS.clear()
        server.app.config['TESTING'] = True

    def call(self, method, path, account='a@example.test', **kwargs):
        headers = {'X-Fixture-Email': account, **kwargs.pop('headers', {})}
        with server.app.test_client() as client:
            return getattr(client, method)(path, headers=headers, **kwargs)

    def buy(self, account='a@example.test', key='test-operation-0001', item='limited'):
        return self.call('post', '/api/inventory/purchase', account, json={'itemId': item, 'requestId': key})

    def test_last_stock_has_exactly_one_winner(self):
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(self.buy, ('a@example.test', 'b@example.test')))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        self.assertEqual(len(self.db.store['purchases']), 1)
        self.assertEqual(self.db.store['inventory'][0]['stock'], 0)
        self.assertEqual(self.db.store['unrelated'], {'preserve': True})

    def test_same_account_cannot_overspend_on_different_items(self):
        with ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(self.buy, 'a@example.test', 'test-operation-0001', item) for item in ('limited', 'other')]
            results = [job.result() for job in jobs]
        self.assertEqual(sorted(r.status_code for r in results), [200, 409])
        self.assertEqual(balance(self.db.store, 'a@example.test'), 25)

    def test_parallel_retries_return_one_receipt_and_one_charge(self):
        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda _: self.buy(), range(6)))
        self.assertTrue(all(r.status_code == 200 for r in results))
        self.assertEqual(len({r.json['purchase']['id'] for r in results}), 1)
        self.assertEqual(len(self.db.store['purchases']), 1)
        self.assertTrue(all(r.json['balance'] == 25 for r in results))

    def test_request_key_cannot_be_reused_for_another_item(self):
        self.assertEqual(self.buy().status_code, 200)
        self.assertEqual(self.buy(item='other').json['code'], 'request_conflict')
        self.assertEqual(len(self.db.store['purchases']), 1)

    def test_failed_commit_leaves_all_collections_unchanged(self):
        before = copy.deepcopy(self.db.store)
        with patch.object(FakeReference, 'transaction', side_effect=RuntimeError('offline')):
            response = self.buy()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json['code'], 'save_not_confirmed')
        self.assertEqual(self.db.store, before)

    def test_lost_ack_after_commit_retries_without_second_charge(self):
        original = FakeReference.transaction
        def lose_ack(reference, callback):
            original(reference, callback)
            raise RuntimeError('response lost after commit')
        with patch.object(FakeReference, 'transaction', new=lose_ack):
            self.assertEqual(self.buy().status_code, 503)
        self.assertEqual(self.buy().status_code, 200)
        self.assertEqual(len(self.db.store['purchases']), 1)
        self.assertEqual(balance(self.db.store, 'a@example.test'), 25)

    def test_failed_save_does_not_publish_success_to_cache(self):
        server._CACHE['example'] = ([{'old': True}], server.time.time())
        with patch.object(FakeReference, 'set', side_effect=RuntimeError('offline')):
            with self.assertRaises(server.DatabaseSaveError): server.save_json('example', [{'new': True}])
        self.assertEqual(server._CACHE['example'][0], [{'old': True}])

    def test_save_waits_for_database_acknowledgement(self):
        entered, release, finished = threading.Event(), threading.Event(), threading.Event()
        def hold(_value):
            entered.set()
            self.assertTrue(release.wait(3))
        with patch.object(FakeReference, 'set', side_effect=hold), ThreadPoolExecutor(1) as pool:
            job = pool.submit(lambda: (server.save_json('example', []), finished.set()))
            self.assertTrue(entered.wait(2))
            self.assertFalse(finished.is_set())
            self.assertNotIn('example', server._CACHE)
            release.set()
            job.result(timeout=3)
        self.assertTrue(finished.is_set())

    def test_user_patch_preserves_latest_other_fields_and_accounts(self):
        self.db.store['users'][1].update(ownedBorders=['border_fire'], password_hash='unchanged')
        response = self.call('put', '/api/users/a@example.test', json={'name': 'Updated A'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.db.store['users'][1]['ownedBorders'], ['border_fire'])
        self.assertEqual(self.db.store['users'][1]['password_hash'], 'unchanged')
        self.assertEqual(len(self.db.store['users']), 3)

    def test_failed_profile_write_does_not_report_success(self):
        with patch.object(FakeReference, 'transaction', side_effect=RuntimeError('offline')):
            response = self.call('put', '/api/users/a@example.test', json={'name': 'Changed'})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(self.db.store['users'][1]['name'], 'A')

    def test_user_cannot_grant_self_borders_or_change_role(self):
        self.assertEqual(self.call('put', '/api/users/a@example.test', json={'ownedBorders': ['border_fire']}).status_code, 403)
        self.assertEqual(self.call('put', '/api/users/a@example.test', json={'role': 'admin'}).status_code, 403)

    def test_last_admin_role_cannot_be_removed(self):
        response = self.call('put', '/api/users/admin@example.test', 'admin@example.test', json={'role': 'student'})
        self.assertEqual(response.status_code, 409)

    def test_inventory_revision_blocks_overwriting_a_purchase(self):
        snapshot = self.call('get', '/api/inventory').json
        self.assertEqual(self.buy().status_code, 200)
        response = self.call('post', '/api/inventory', 'admin@example.test', json=snapshot['inventory'], headers={'If-Match': snapshot['revision']})
        self.assertEqual(response.status_code, 412)
        self.assertEqual(self.db.store['inventory'][0]['stock'], 0)

    def test_inventory_save_and_exact_retry_succeed(self):
        snapshot = self.call('get', '/api/inventory').json
        snapshot['inventory'][0]['stock'] = 4
        for _ in range(2):
            response = self.call('post', '/api/inventory', 'admin@example.test', json=snapshot['inventory'], headers={'If-Match': snapshot['revision']})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json['inventory'][0]['stock'], 4)

    def test_voided_purchase_cannot_be_recharged_by_old_retry(self):
        receipt = self.buy().json['purchase']['id']
        self.assertEqual(self.call('delete', '/api/purchases/'+receipt, 'admin@example.test').status_code, 200)
        self.assertEqual(balance(self.db.store, 'a@example.test'), 100)
        self.assertEqual(self.buy().json['code'], 'request_voided')
        self.assertEqual(len(self.call('get', '/api/purchases').json['purchases']), 0)

    def test_dict_collections_and_border_ownership_remain_intact(self):
        self.db.store['users'] = {str(i): user for i, user in enumerate(self.db.store['users'])}
        self.db.store['inventory'][0].update(itemType='border')
        self.db.store['purchases'] = {}
        response = self.buy()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['user']['ownedBorders'], ['limited'])
        self.assertIsInstance(self.db.store['users'], dict)
        self.assertIsInstance(self.db.store['purchases'], dict)

    def test_malformed_ledger_rejects_without_changing_stock(self):
        self.db.store['purchases'] = 'unreadable'
        with self.assertRaises(ChangeRejected): redeem(self.db.store, 'a@example.test', 'a@example.test', 'limited', 'operation', 'now')
        self.assertEqual(self.db.store['inventory'][0]['stock'], 1)

    def test_inflight_old_read_cannot_repopulate_invalidated_cache(self):
        entered, release = threading.Event(), threading.Event()
        def hold():
            entered.set()
            self.assertTrue(release.wait(3))
            return [{'old': True}]
        with patch.object(FakeReference, 'get', side_effect=hold), ThreadPoolExecutor(1) as pool:
            job = pool.submit(server.load_json, 'example')
            self.assertTrue(entered.wait(2))
            server._invalidate_collections('example')
            release.set()
            job.result(timeout=3)
        self.assertNotIn('example', server._CACHE)

    def test_health_does_not_read_firebase(self):
        with patch.object(self.db, 'reference', side_effect=AssertionError('Health must not query Firebase')):
            response = self.call('get', '/api/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json['status'], 'ok')
        self.assertIn('no-store', response.headers['Cache-Control'])

    def test_worker_starts_once_after_app_initialization(self):
        with patch.dict(server.os.environ, {'ATTENDANCE_AUTO_TIMEOUT_WORKER': '1'}), \
                patch.object(server, '_ATTENDANCE_WORKER_STARTED', False), \
                patch.object(server.threading, 'Thread') as thread:
            server.start_attendance_worker()
            server.start_attendance_worker()
            thread.assert_called_once_with(target=server._attendance_timeout_worker, daemon=True, name='attendance-timeout')
            thread.return_value.start.assert_called_once()

    def test_gunicorn_initialization_hook_starts_worker(self):
        import runpy
        from pathlib import Path
        config = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'gunicorn.conf.py'))
        with patch.object(server, 'start_attendance_worker') as start:
            config['post_worker_init'](object())
            start.assert_called_once()

    def test_production_origin_receives_cors_headers(self):
        response = self.call('get', '/api/health', headers={'Origin': 'https://shore-edu.vercel.app'})
        self.assertEqual(response.headers.get('Access-Control-Allow-Origin'), 'https://shore-edu.vercel.app')
        self.assertEqual(response.headers.get('Access-Control-Allow-Credentials'), 'true')

    def test_inventory_preflight_allows_revision_and_auth_headers(self):
        response = self.call('options', '/api/inventory', headers={
            'Origin': 'https://shore-edu.vercel.app', 'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'authorization, content-type, if-match'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('if-match', response.headers['Access-Control-Allow-Headers'].lower())
        self.assertEqual(response.headers['Access-Control-Allow-Origin'], 'https://shore-edu.vercel.app')

    def test_unapproved_origin_has_no_cors_and_cannot_write(self):
        headers = {'Origin': 'https://unapproved.example.test'}
        self.assertIsNone(self.call('get', '/api/health', headers=headers).headers.get('Access-Control-Allow-Origin'))
        self.assertEqual(self.call('post', '/api/inventory', 'admin@example.test', headers=headers, json=[]).status_code, 403)


if __name__ == '__main__': unittest.main()
