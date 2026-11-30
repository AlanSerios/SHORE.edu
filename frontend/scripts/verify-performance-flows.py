"""Compiled-app regression checks. All APIs intercepted; no production access."""
import base64
import collections
import copy
import io
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image
from playwright.sync_api import expect, sync_playwright
from verify_tracker_dashboard_flow import BLUEPRINT

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output/performance-2026-11-30/after/screenshots'
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get('SHORE_TEST_URL','http://127.0.0.1:5179')
image = io.BytesIO()
Image.new('RGB',(40,40),'#2563eb').save(image,'WEBP')
AVATAR = '/api/avatars/'+'f'*64
USER = {'name':'Audit Admin','email':'admin@example.test','role':'admin','profilePicture':AVATAR,'hasPassword':True,'hasPin':True,'appliedScholarships':[]}
STUDENT = {'name':'Audit Student','email':'student@example.test','role':'student','profilePicture':AVATAR,'hasPassword':True,'hasPin':False}
TOPICS = {domain:{name:{'score':maximum,'max':maximum} for name,maximum in specs} for domain,specs in BLUEPRINT.items()}
RECORD = {'name':STUDENT['name'],'email':STUDENT['email'],'total':160,'totalMax':160,'subjects':{domain:sum(maximum for _,maximum in specs) for domain,specs in BLUEPRINT.items()},'subjectMax':{domain:sum(maximum for _,maximum in specs) for domain,specs in BLUEPRINT.items()},'subtopics':TOPICS}
LISTING = {'id':'audit-sm','title':'Audit College Scholarship','provider':'Audit Foundation','kind':'scholarship','verified':True,'registrationVerified':True,'registrationUrl':'https://example.test/apply','applyLink':'https://example.test/apply','deadline':'2027-01-31','description':'Test scholarship with an official application portal.','requirements':['Report card'],'benefits':'Test tuition coverage','location':'Cagayan de Oro'}

def capture(page, filename):
    page.wait_for_load_state('networkidle')
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT/filename))

def check(browser,width,height):
    user=copy.deepcopy(USER)
    counts=collections.Counter()
    state={'failure':False,'writes':[]}
    context=browser.new_context(viewport={'width':width,'height':height},service_workers='block',reduced_motion='reduce')
    context.add_init_script('localStorage.setItem("shore_user",'+json.dumps(json.dumps(user))+');localStorage.setItem("shore_token","fixture");')
    def api(route):
        path=urlsplit(route.request.url).path
        counts[(route.request.method,path)]+=1
        if path==AVATAR:
            return route.fulfill(body=image.getvalue(),content_type='image/webp')
        if route.request.method in ('PUT','POST') and path not in ('/api/unread_counts','/api/register-device'):
            payload=route.request.post_data_json
            state['writes'].append((path,payload))
            if path=='/api/inventory/purchase':
                return route.fulfill(json={'success':True,'purchase':{'id':'fixture-receipt','itemId':payload['itemId']},'user':user})
            if path.startswith('/api/users/'):
                user.update(payload)
                return route.fulfill(json={'success':True,'user':user})
        if state['failure'] and path in ('/api/tracker_data','/api/inventory'):
            return route.fulfill(status=503,json={'error':'Fixture outage'})
        payloads={
            '/api/health':{'status':'ok','commit':'fixture'},
            '/api/tracker_data':{'schemaVersion':2,'assessmentId':'shore-pretest-160-v2','pre':{STUDENT['name']:RECORD},'post':{},'revision':'fixture'},
            '/api/users':{'users':[user,STUDENT]},'/api/users/me':{'user':user},
            '/api/attendance':{'attendance':[]},'/api/recitations':{'recitations':[]},'/api/purchases':{'purchases':[]},
            '/api/inventory':{'inventory':[{'id':1,'name':'Audit Paper','price':10,'stock':5,'imageUrl':'/paper.jpg','iconType':'StickyNote'}]},
            '/api/scholarships':{'scholarships':[LISTING],'sync':{'status':'manual','lastSuccessAt':'2026-11-30T01:00:00Z'}},
            '/api/allowed_students':{'students':[STUDENT['name']]},'/api/allowed_volunteers':{'volunteers':[]},
            '/api/unread_counts':{'announcements':0},
        }
        route.fulfill(json=payloads.get(path,{}))
    context.route('**/api/**',api)
    page=context.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(BASE+'/#shop')
    page.get_by_role('heading',name='Rewards Shop',exact=True).wait_for()
    assert counts[('GET','/api/users')]==0 and counts[('GET','/api/tracker_data')]==0,counts
    assert counts[('GET','/api/users/me')]==1,counts
    expect(page.locator('img[src*="/rewards/paper-"]').first).to_have_js_property('complete',True)
    expect(page.locator('img[src*="/rewards/paper-"]').first).to_have_attribute('loading','eager')
    assert page.locator('img[src*="/rewards/paper-"]').first.evaluate('(e)=>e.naturalWidth')>0
    page.get_by_role('button',name='View reward').first.click()
    expect(page.get_by_role('dialog')).to_be_visible()
    page.get_by_role('button',name='Redeem as admin').click()
    page.get_by_role('heading',name='Reward redeemed',exact=True).wait_for()
    assert any(path=='/api/inventory/purchase' for path,_ in state['writes'])
    page.get_by_role('button',name='Done',exact=True).click()
    assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
    capture(page,f'shop-{width}.png')
    state['failure']=True
    page.reload()
    page.get_by_role('heading',name='Rewards are unavailable',exact=True).wait_for()
    state['failure']=False
    page.get_by_role('button',name='Try again',exact=True).click()
    page.get_by_role('heading',name='Rewards Shop',exact=True).wait_for()
    page.goto(BASE+'/#scholarships')
    page.get_by_role('heading',name='Audit College Scholarship',exact=True).wait_for()
    page.get_by_role('button',name='Track',exact=True).click()
    page.get_by_role('button',name='Tracked',exact=True).wait_for()
    assert user['appliedScholarships'][0]['id']=='audit-sm'
    assert counts[('GET','/api/users')]==0,counts
    page.reload()
    page.get_by_role('button',name='Tracked',exact=True).wait_for()
    assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
    capture(page,f'scholarships-{width}.png')
    page.goto(BASE+'/#accounts')
    page.get_by_role('heading',name='Account Management',exact=True).wait_for()
    page.get_by_role('button',name=re.compile('Audit Student')).first.wait_for()
    page.wait_for_function('''()=>[...document.images].filter(i=>i.src.includes('/api/avatars/')&&i.complete&&i.naturalWidth>0).length>=3''')
    page.get_by_role('button',name=re.compile('Audit Student')).first.click()
    dialog=page.get_by_role('dialog',name='Audit Student',exact=True)
    expect(dialog).to_be_visible()
    expect(dialog.get_by_alt_text('Audit Student profile picture')).to_have_js_property('complete',True)
    assert dialog.get_by_alt_text('Audit Student profile picture').evaluate('(e)=>e.naturalWidth')>0
    bounds=dialog.bounding_box()
    assert bounds['x']>=0 and bounds['x']+bounds['width']<=width and bounds['y']>=0,bounds
    dialog.get_by_role('button',name='Close profile').click()
    assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
    capture(page,f'accounts-{width}.png')
    state['failure']=True
    page.goto(BASE+'/#dashboard')
    page.get_by_role('heading',name='Dashboard Data Unavailable').wait_for()
    state['failure']=False
    page.get_by_role('button',name='Try Again',exact=True).click()
    page.get_by_role('button',name=re.compile('Total Score')).wait_for()
    assert not page.evaluate('document.documentElement.scrollWidth>innerWidth')
    capture(page,f'dashboard-{width}.png')
    assert not errors,errors
    context.close()
    print(f'PASS {width}px: optimized images, own-profile fetch, redemption, tracked-scholarship reload, avatars, dashboard outage/retry, no overflow or JS errors.',flush=True)

with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    anonymous=browser.new_context(service_workers='block')
    wake_requests=[]
    def wake(route):
        assert urlsplit(route.request.url).path=='/api/health',route.request.url
        assert route.request.method=='GET'
        wake_requests.append(route)
    anonymous.route('**/api/**',wake)
    login=anonymous.new_page()
    login.goto(BASE+'/',wait_until='domcontentloaded')
    login.get_by_role('heading',name='Welcome Back').wait_for()
    login.get_by_placeholder('email@example.com').fill('audit@example.test')
    assert len(wake_requests)==1
    wake_requests[0].fulfill(json={'enabled':False})
    anonymous.close()
    print('PASS: one read-only API wake-up on login; the form remains usable while it is pending.',flush=True)
    for width,height in [(390,844),(1024,768),(1365,900)]:
        check(browser,width,height)
    browser.close()
