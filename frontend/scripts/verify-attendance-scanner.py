"""Fixture-only scanner checks: real QR decoding, orientation, camera lifecycle and layout."""
import base64
import json
from pathlib import Path
import subprocess

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'output' / 'attendance-scanner'
OUTPUT.mkdir(parents=True, exist_ok=True)
svg = subprocess.check_output([
    'node', '--input-type=module', '-e',
    "import React from 'react';import {renderToStaticMarkup} from 'react-dom/server';"
    "import {QRCodeSVG} from 'qrcode.react';console.log(renderToStaticMarkup(React.createElement(QRCodeSVG,{xmlns:'http://www.w3.org/2000/svg',value:'volunteer@example.com',size:240,marginSize:4})));"
], cwd=ROOT / 'frontend').strip()
QR = 'data:image/svg+xml;base64,' + base64.b64encode(svg).decode()
CAMERA = r"""
localStorage.setItem('shore_user',JSON.stringify({email:'admin@example.com',role:'admin',name:'Admin'}));
localStorage.setItem('shore_token','fixture-token');
window.__cameraCalls=[];window.__streams=[];window.__cameraMode='blank';
window.__makeStream=async()=>{
  const canvas=document.createElement('canvas');canvas.width=640;canvas.height=480;
  const ctx=canvas.getContext('2d');ctx.fillStyle='#dbeafe';ctx.fillRect(0,0,640,480);
  ctx.fillStyle='#0f172a';ctx.font='24px sans-serif';ctx.fillText('LEFT',20,40);ctx.fillText('RIGHT',540,40);
  window.__showQR=async(mirrored=false)=>{const img=new Image();img.src=QR_DATA;await img.decode();ctx.save();if(mirrored){ctx.translate(640,0);ctx.scale(-1,1);}ctx.drawImage(img,200,120,240,240);ctx.restore();};
  const stream=canvas.captureStream(10);window.__streams.push(stream);return stream;
};
Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:async options=>{
  window.__cameraCalls.push(options);
  if(window.__cameraMode==='denied')throw new DOMException('Denied','NotAllowedError');
  if(window.__cameraMode==='missing')throw new DOMException('Missing','NotFoundError');
  if(window.__cameraMode==='unreadable')throw new DOMException('Camera busy','NotReadableError');
  if(window.__cameraMode==='fallback' && options.video.facingMode.exact)throw new DOMException('Facing mode unavailable','OverconstrainedError');
  if(window.__cameraMode==='pending')await new Promise(resolve=>window.__releaseCamera=resolve);
  return window.__makeStream();
}}});
""".replace('QR_DATA', json.dumps(QR))


def fixture(browser, width, height, mobile=False):
    context = browser.new_context(viewport={'width': width, 'height': height}, is_mobile=mobile,
                                  has_touch=mobile, reduced_motion='reduce', service_workers='block')
    page = context.new_page()
    page.add_init_script(CAMERA)
    logs, posts, errors = [], [], []
    page.on('pageerror', lambda error: errors.append(str(error)))

    def api(route):
        request = route.request
        path = request.url.split('/api/', 1)[-1].split('?', 1)[0]
        if path == 'attendance' and request.method == 'POST':
            body = request.post_data_json
            posts.append(body)
            logs.append({**body, 'id': 'scan-fixture'})
            route.fulfill(json={'success': True, 'log': logs[-1]})
        elif path == 'attendance':
            route.fulfill(json={'attendance': logs})
        elif path == 'users':
            route.fulfill(json={'users': [{'email': 'Volunteer@Example.com', 'name': 'Vera Volunteer', 'role': 'volunteer'}]})
        elif path == 'tracker_data':
            route.fulfill(json={'pre': {}, 'post': {}})
        else:
            route.fulfill(json={})

    context.route('**/api/**', api)
    page.goto('http://127.0.0.1:5173/#attendance')
    page.wait_for_load_state('networkidle')
    return context, page, posts, errors


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for label, width, height, mobile in [('desktop', 1440, 1000, False), ('laptop', 1024, 800, False), ('phone', 390, 844, True), ('small-phone', 320, 740, True), ('phone-landscape', 844, 390, True)]:
        context, page, posts, errors = fixture(browser, width, height, mobile)
        scanner = page.get_by_role('region', name='Attendance scanner', exact=True)
        assert page.get_by_role('textbox').count() == 0
        assert page.evaluate('window.__cameraCalls.length') == 0
        page.get_by_role('button', name='Start Scanner', exact=True).evaluate('(el)=>el.scrollIntoView({block:"center",behavior:"instant"})')
        assert page.get_by_role('button', name='Start Scanner', exact=True).evaluate('(el)=>{const r=el.getBoundingClientRect();return el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));}')
        scanner.screenshot(path=str(OUTPUT / f'{label}-idle.png'))
        page.get_by_role('button', name='Start Scanner', exact=True).click()
        expect(scanner.get_by_role('status')).to_have_text('Scanning')
        video = page.get_by_label('Camera preview', exact=True)
        assert video.evaluate('(v)=>getComputedStyle(v).transform') == 'none'
        assert video.evaluate('(v)=>v.playsInline && v.muted')
        flip = scanner.get_by_role('button', name='Flip Preview', exact=True)
        flip.click()
        expect(flip).to_have_attribute('aria-pressed', 'true')
        assert video.evaluate('(v)=>getComputedStyle(v).transform') == 'matrix(-1, 0, 0, 1, 0, 0)'
        flip.click()
        assert video.evaluate('(v)=>getComputedStyle(v).transform') == 'none'
        assert page.evaluate('window.__cameraCalls[0]') == {'audio': False, 'video': {'facingMode': {'exact': 'environment'}}}
        if mobile:
            expect(page.get_by_role('button', name='Back Camera', exact=True)).to_have_attribute('aria-pressed', 'true')
            page.get_by_role('button', name='Front Camera', exact=True).click()
            page.wait_for_function('window.__cameraCalls.length===2 && window.__streams.length===2')
            expect(scanner.get_by_role('status')).to_have_text('Scanning')
            assert page.evaluate('window.__cameraCalls[1].video.facingMode.exact') == 'user'
            assert page.evaluate('window.__streams[0].getTracks().every(t=>t.readyState==="ended")')
            page.get_by_role('button', name='Back Camera', exact=True).click()
            page.wait_for_function('window.__cameraCalls.length===3 && window.__streams.length===3')
            expect(scanner.get_by_role('status')).to_have_text('Scanning')
            assert page.evaluate('window.__cameraCalls[2].video.facingMode.exact') == 'environment'
            assert page.evaluate('window.__streams[1].getTracks().every(t=>t.readyState==="ended")')
        else:
            expect(page.get_by_role('button', name='Back Camera', exact=True)).not_to_be_visible()
        assert scanner.evaluate('(el)=>el.getBoundingClientRect().right<=innerWidth')
        assert scanner.evaluate('(el)=>[...el.querySelectorAll("button")].filter(b=>b.getClientRects().length).every(b=>b.getBoundingClientRect().height>=44)')
        scanner.screenshot(path=str(OUTPUT / f'{label}-active.png'))
        page.evaluate('window.__showQR()')
        expect(page.get_by_text('Attendance Logged', exact=False)).to_be_visible()
        assert len(posts) == 1, posts
        assert {key: posts[0][key] for key in ('email', 'event', 'session', 'type')} == {
            'email': 'volunteer@example.com', 'event': 'Onboarding', 'session': 'Morning', 'type': 'Time In'}
        page.get_by_role('button', name='Stop Scanner', exact=True).click()
        expect(scanner.get_by_role('status')).to_have_text('Camera Off')
        assert page.evaluate('window.__streams.every(s=>s.getTracks().every(t=>t.readyState==="ended"))')
        page.get_by_role('tab', name='Session Sheet', exact=True).click()
        page.get_by_label('Filter by role', exact=True).select_option('Volunteer')
        expect(page.get_by_role('tabpanel').get_by_text('Vera Volunteer', exact=True).filter(visible=True)).to_be_visible()
        assert not errors, errors
        print(label, 'PASS: no manual form; rear-camera request; unmirrored preview; QR decoded and saved; stop releases camera; no overflow')
        context.close()

    context, page, posts, errors = fixture(browser, 390, 844, True)
    scanner = page.get_by_role('region', name='Attendance scanner', exact=True)
    page.evaluate("window.__cameraMode='denied'")
    page.get_by_role('button', name='Start Scanner', exact=True).click()
    expect(scanner.get_by_role('alert')).to_contain_text('Camera access denied')
    scanner.screenshot(path=str(OUTPUT / 'phone-denied.png'))
    page.evaluate("window.__cameraMode='missing'")
    page.get_by_role('button', name='Try Again', exact=True).click()
    expect(scanner.get_by_role('alert')).to_have_text('No camera found on your device.')
    page.evaluate("window.__cameraMode='unreadable'")
    page.get_by_role('button', name='Try Again', exact=True).click()
    expect(scanner.get_by_role('alert')).to_have_text('Could not start the camera. Please try again.')
    page.get_by_role('button', name='Try Again', exact=True).evaluate('(el)=>el.scrollIntoView({block:"center",behavior:"instant"})')
    scanner.screenshot(path=str(OUTPUT / 'phone-camera-error.png'))
    page.set_viewport_size({'width': 320, 'height': 740})
    page.get_by_role('button', name='Try Again', exact=True).evaluate('(el)=>el.scrollIntoView({block:"center",behavior:"instant"})')
    scanner.screenshot(path=str(OUTPUT / 'small-phone-camera-error.png'))
    page.set_viewport_size({'width': 1024, 'height': 800})
    scanner.screenshot(path=str(OUTPUT / 'laptop-camera-error.png'))
    page.set_viewport_size({'width': 390, 'height': 844})
    page.evaluate("window.__cameraMode='pending'")
    page.get_by_role('button', name='Try Again', exact=True).click()
    expect(scanner.get_by_role('status')).to_have_text('Starting Camera…')
    page.get_by_role('button', name='Stop Scanner', exact=True).click()
    page.evaluate('window.__releaseCamera()')
    page.wait_for_function('window.__streams.length===1 && window.__streams[0].getTracks().every(t=>t.readyState==="ended")')
    page.evaluate("window.__cameraMode='blank'")
    page.get_by_role('button', name='Start Scanner', exact=True).click()
    expect(scanner.get_by_role('status')).to_have_text('Scanning')
    page.get_by_role('tab', name='Checklist', exact=True).click()
    page.wait_for_function('window.__streams.every(s=>s.getTracks().every(t=>t.readyState==="ended"))')
    assert not posts and not errors, (posts, errors)
    context.close()
    context, page, posts, errors = fixture(browser, 1280, 800)
    page.evaluate("window.__cameraMode='fallback'")
    page.get_by_role('button', name='Start Scanner', exact=True).click()
    expect(page.get_by_role('region', name='Attendance scanner').get_by_role('status')).to_have_text('Scanning')
    assert page.evaluate('window.__cameraCalls[1].video.facingMode.ideal') == 'environment'
    assert page.get_by_label('Camera preview').evaluate('(v)=>getComputedStyle(v).transform') == 'none'
    page.get_by_role('button', name='Flip Preview', exact=True).click()
    page.evaluate('window.__showQR(true)')
    expect(page.get_by_text('Attendance Logged', exact=False)).to_be_visible()
    assert len(posts) == 1 and posts[0]['email'] == 'volunteer@example.com'
    page.get_by_role('button', name='Stop Scanner', exact=True).click()
    page.reload()
    page.get_by_role('button', name='Start Scanner', exact=True).click()
    expect(page.get_by_role('button', name='Flip Preview', exact=True)).to_have_attribute('aria-pressed', 'true')
    assert page.get_by_label('Camera preview').evaluate('(v)=>getComputedStyle(v).transform') == 'matrix(-1, 0, 0, 1, 0, 0)'
    page.get_by_role('button', name='Stop Scanner', exact=True).click()
    assert not errors, errors
    context.close()
    browser.close()
print('PASS: preview flip/persistence, mirrored QR decoding, phone front/back switching, laptop fallback, denied/no-camera recovery, cancellation and cleanup. No production data changed.')
