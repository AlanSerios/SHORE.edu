"""Browser failure/retry checks against compiled UI; all APIs are isolated fixtures."""
import copy
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get('SHORE_TEST_URL', 'http://127.0.0.1:5179')
OUT = Path(__file__).resolve().parents[2] / 'output/reliability-2026-11-30/screenshots'
OUT.mkdir(parents=True, exist_ok=True)
SCHOLARSHIP = {'id': 'fixture', 'title': 'Fixture Scholarship', 'provider': 'Test Provider', 'kind': 'scholarship',
               'description': 'Isolated test listing.', 'deadline': '2027-01-31', 'requirements': ['Report card']}
ITEM = {'id': 'fixture', 'name': 'Fixture Reward', 'price': 10, 'stock': 1, 'iconType': 'Gift'}


def check(browser, width, height):
    user = {'email': 'fixture@example.test', 'name': 'Fixture Admin', 'role': 'admin', 'hasPassword': True,
            'appliedScholarships': [], 'studentPreferences': {}}
    state = {'userMode': 'hold', 'held': None, 'purchases': [], 'inventory': [copy.deepcopy(ITEM)], 'inventoryWrites': []}
    context = browser.new_context(viewport={'width': width, 'height': height}, service_workers='block', reduced_motion='reduce')
    context.add_init_script('localStorage.setItem("shore_user",'+json.dumps(json.dumps(user))+');localStorage.setItem("shore_token","fixture")')

    def api(route):
        path = urlsplit(route.request.url).path
        method = route.request.method
        if method == 'PUT' and path.startswith('/api/users/'):
            if state['userMode'] == 'hold':
                state['held'] = route
                return
            if state['userMode'] == 'fail': return route.fulfill(status=503, json={'error': 'Could not confirm save. Retry.'})
            user.update(route.request.post_data_json)
            return route.fulfill(json={'success': True, 'user': user})
        if method == 'POST' and path == '/api/inventory/purchase':
            state['purchases'].append(route.request.post_data_json)
            if len(state['purchases']) == 1: return route.abort('failed')
            state['inventory'][0]['stock'] = 0
            return route.fulfill(json={'success': True, 'balance': 0, 'item': state['inventory'][0], 'purchase': {'id': 'one'}, 'user': user})
        if method == 'POST' and path == '/api/inventory':
            state['inventoryWrites'].append((route.request.headers, route.request.post_data_json))
            return route.fulfill(status=412, json={'error': 'Inventory changed. Refresh before saving.'})
        payload = {
            '/api/health': {'status': 'ok'}, '/api/users': {'users': [user]}, '/api/users/me': {'user': user},
            '/api/inventory': {'inventory': state['inventory'], 'revision': 'a'*64},
            '/api/purchases': {'purchases': []}, '/api/attendance': {'attendance': []}, '/api/recitations': {'recitations': []},
            '/api/scholarships': {'scholarships': [SCHOLARSHIP], 'sync': {'status': 'manual'}},
            '/api/allowed_students': {'students': []}, '/api/allowed_volunteers': {'volunteers': []},
            '/api/unread_counts': {}, '/api/tracker_data': {'pre': {}, 'post': {}},
        }.get(path, {})
        route.fulfill(json=payload)

    context.route('**/api/**', api)
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(BASE+'/#scholarships')
    page.get_by_role('heading', name='Fixture Scholarship', exact=True).wait_for()
    page.get_by_role('button', name='Track', exact=True).click()
    expect(page.get_by_role('button', name='Tracked', exact=True)).to_have_count(0)
    expect(page.get_by_role('button', name='Track', exact=True)).to_be_disabled()
    assert state['held'] is not None
    state['held'].fulfill(status=503, json={'error': 'Could not confirm save.'})
    expect(page.get_by_role('button', name='Track', exact=True)).to_be_enabled()
    state['userMode'] = 'success'
    page.get_by_role('button', name='Track', exact=True).click()
    expect(page.get_by_role('button', name='Tracked', exact=True)).to_be_visible()
    page.reload()
    expect(page.get_by_role('button', name='Tracked', exact=True)).to_be_visible()

    page.goto(BASE+'/#shop')
    page.get_by_role('button', name='View reward', exact=True).click()
    page.get_by_role('button', name='Redeem as admin', exact=True).click()
    expect(page.get_by_role('button', name='Retry redemption', exact=True)).to_be_visible()
    first_id = state['purchases'][0]['requestId']
    page.reload()
    page.get_by_role('button', name='View reward', exact=True).click()
    page.get_by_role('button', name='Retry redemption', exact=True).click()
    expect(page.get_by_role('heading', name='Reward redeemed', exact=True)).to_be_visible()
    assert len(state['purchases']) == 2 and state['purchases'][1]['requestId'] == first_id
    page.get_by_role('button', name='Done', exact=True).click()
    page.get_by_role('button', name='Manage inventory', exact=True).click()
    dialog = page.get_by_role('dialog')
    price = dialog.get_by_label('Price')
    price.fill('22')
    dialog.get_by_role('button', name='Save changes', exact=True).click()
    expect(dialog.get_by_role('alert')).to_have_text('Inventory changed. Refresh before saving.')
    expect(price).to_have_value('22')
    assert state['inventoryWrites'][0][0]['if-match'] == '"'+'a'*64+'"'
    assert state['inventory'][0]['stock'] == 0
    assert not page.evaluate('document.documentElement.scrollWidth > innerWidth')
    page.screenshot(path=str(OUT/f'inventory-conflict-{width}.png'))
    dialog.get_by_role('button', name='Close inventory editor').click()
    page.goto(BASE+'/#settings')
    page.get_by_role('button', name='Tracked Scholarships', exact=False).click()
    missing = page.get_by_role('button', name='Missing', exact=True)
    if not missing.is_visible(): page.get_by_role('button', name='Toggle Checklist', exact=True).click()
    expect(missing).to_be_visible()
    state['userMode'] = 'hold'
    state['held'] = None
    missing.click()
    expect(page.get_by_role('button', name='Pending', exact=True)).to_have_count(0)
    expect(missing).to_be_disabled()
    assert state['held'] is not None
    state['held'].fulfill(status=503, json={'error': 'Could not confirm save.'})
    expect(missing).to_be_enabled()
    state['userMode'] = 'success'
    missing.click()
    expect(page.get_by_role('button', name='Pending', exact=True)).to_be_visible()
    assert user['appliedScholarships'][0]['requirements'][0]['status'] == 'pending'
    assert not page.evaluate('document.documentElement.scrollWidth > innerWidth')
    page.screenshot(path=str(OUT/f'checklist-confirmed-{width}.png'))
    assert not errors, errors
    context.close()
    print(f'PASS {width}px: delayed save, failed save, retry, reload, persisted redemption key, inventory conflict preserves draft; no JS errors or overflow.', flush=True)


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for width, height in [(390, 844), (1024, 768), (1365, 900)]: check(browser, width, height)
    browser.close()
