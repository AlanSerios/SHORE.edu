"""Browser interaction and responsive checks with fixture-only API responses."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output'/'ui'; OUT.mkdir(parents=True,exist_ok=True)
USERS=[{'email':'admin@example.com','name':'Admin','role':'admin'},
       {'email':'volunteer@example.com','name':'Vera Volunteer','role':'volunteer'},
       {'email':'long@example.com','name':'Mary Margareth Magdalena de los Santos Plenos','role':'volunteer'},
       {'email':'recorded@example.com','name':'Already Recorded Volunteer','role':'volunteer'},
       {'email':'student@example.com','name':'Ana Student','role':'student'}]

with sync_playwright() as p:
 browser=p.chromium.launch(headless=True)
 for label,width,height in [('desktop',1440,1000),('laptop',1280,800),('phone',390,844)]:
  ctx=browser.new_context(viewport={'width':width,'height':height},reduced_motion='no-preference' if label == 'desktop' else 'reduce',service_workers='block')
  page=ctx.new_page(); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.add_init_script("localStorage.setItem('shore_user', JSON.stringify({email:'admin@example.com',role:'admin',name:'Admin'}));localStorage.setItem('shore_token','fixture-token');")
  logs=[{'id':'recorded','email':'recorded@example.com','event':'Onboarding','session':'Morning','type':'Time In','timestamp':'2026-11-29T09:00:00+08:00'},
        {'id':'older','email':'volunteer@example.com','event':'Onboarding','session':'Morning','type':'Time In','timestamp':'2026-11-28T09:00:00+08:00'}]
  attempts=[]
  def api(route):
   req=route.request;path=req.url.split('/api/',1)[-1].split('?',1)[0]
   if path=='users':route.fulfill(json={'users':USERS})
   elif path=='attendance' and req.method=='GET':route.fulfill(json={'attendance':logs})
   elif path=='attendance/delete-batch':
    body=req.post_data_json
    assert body['date']=='2026-11-29'
    assert 'older' not in body['ids']
    logs[:]=[log for log in logs if log['id'] not in body['ids']]
    route.fulfill(json={'success':True})
   elif path=='attendance/checklist':
    body=req.post_data_json;attempts.append(body)
    if len(attempts)==1:route.fulfill(status=503,json={'error':'Checklist could not be saved. Please retry.'})
    else:
     for email in body['emails']:logs.append({'id':email,'email':email,'event':body['event'],'session':body['session'],'type':'Time In','timestamp':body['timestamp']})
     route.fulfill(json={'success':True,'savedCount':len(body['emails']),'alreadyRecordedCount':0})
   elif path=='tracker_data':route.fulfill(json={'pre':{},'post':{}})
   elif path=='unread_counts':route.fulfill(json={'announcements':0})
   else:route.fulfill(json={})
  ctx.route('**/api/**',api)
  page.goto('http://127.0.0.1:5173/#attendance');page.wait_for_load_state('networkidle')
  page.get_by_role('tab',name='Checklist',exact=True).click()
  expect(page.get_by_role('heading',name='Mark Attendance')).to_be_visible()
  page.get_by_role('radio',name='Morning',exact=True).focus()
  page.get_by_role('radio',name='Morning',exact=True).press('ArrowRight')
  expect(page.get_by_role('radio',name='Afternoon',exact=True)).to_be_checked()
  page.get_by_role('radio',name='Afternoon',exact=True).press('ArrowLeft')
  expect(page.get_by_role('radio',name='Morning',exact=True)).to_be_checked()
  expect(page.get_by_role('button',name='Attendance date',exact=True)).to_contain_text('Nov 29')
  page.locator('.shore-page-content').evaluate('(el) => { el.parentElement.scrollTop = 0; }')
  page.screenshot(path=str(OUT/f'attendance-date-picker-{label}.png'),full_page=True)
  page.get_by_role('button',name='Attendance date',exact=True).click()
  calendar=page.get_by_role('dialog',name='Attendance date',exact=True)
  expect(calendar).to_have_css('opacity','1')
  expect(page.get_by_role('button',name='Choose 2026-12-01',exact=True)).to_be_disabled()
  page.screenshot(path=str(OUT/f'attendance-calendar-open-{label}.png'),full_page=True)
  calendar.press('Escape')
  expect(page.get_by_role('button',name='Attendance date',exact=True)).to_be_focused()
  page.get_by_role('button',name='Previous attendance day',exact=True).click()
  expect(page.get_by_label('Present: Vera Volunteer',exact=True)).to_be_checked()
  expect(page.get_by_label('Present: Already Recorded Volunteer',exact=True)).not_to_be_checked()
  page.get_by_role('button',name='Next attendance day',exact=True).click()
  page.get_by_role('button',name='Actual Time In',exact=True).click()
  timepicker=page.get_by_role('dialog',name='Actual Time In',exact=True)
  expect(timepicker).to_have_css('opacity','1')
  page.get_by_role('button',name='Hour 12',exact=True).click()
  page.get_by_role('button',name='PM',exact=True).click()
  page.get_by_role('button',name='Minute 15',exact=True).click()
  page.get_by_role('button',name='Set Time',exact=True).click()
  expect(page.get_by_role('button',name='Actual Time In',exact=True)).to_contain_text('12:15 PM')
  page.get_by_role('button',name='Actual Time In',exact=True).click()
  expect(timepicker).to_have_css('opacity','1')
  page.get_by_role('button',name='Hour 9',exact=True).click()
  page.get_by_role('button',name='AM',exact=True).click()
  page.get_by_label('Minute',exact=True).fill('99')
  expect(page.get_by_role('button',name='Set Time',exact=True)).to_be_disabled()
  page.get_by_role('button',name='Minute 00',exact=True).click()
  bounds=timepicker.bounding_box()
  assert bounds['x']>=0 and bounds['x']+bounds['width']<=width and bounds['y']>=0 and bounds['y']+bounds['height']<=height,(label,bounds)
  page.screenshot(path=str(OUT/f'attendance-time-open-{label}.png'),full_page=True)
  page.get_by_role('button',name='Set Time',exact=True).click()
  expect(page.get_by_label('Roster role')).to_have_value('volunteer')
  expect(page.get_by_label('Present: Already Recorded Volunteer',exact=True)).to_be_checked()
  expect(page.get_by_label('Present: Already Recorded Volunteer',exact=True)).to_be_disabled()
  expect(page.get_by_label('Present: Ana Student',exact=True)).to_have_count(0)
  page.get_by_label('Present: Vera Volunteer',exact=True).check()
  page.get_by_label('Present: Mary Margareth Magdalena de los Santos Plenos',exact=True).check()
  assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),label
  page.screenshot(path=str(OUT/f'attendance-checklist-{label}.png'),full_page=True)
  page.get_by_role('button',name='Save Selected (2)',exact=True).click()
  expect(page.get_by_role('alert').filter(has_text='Checklist could not be saved')).to_be_visible()
  expect(page.get_by_label('Present: Vera Volunteer',exact=True)).to_be_checked()
  page.get_by_role('button',name='Save Selected (2)',exact=True).click()
  expect(page.get_by_text('2 saved.',exact=True)).to_be_visible()
  expect(page.get_by_label('Present: Vera Volunteer',exact=True)).to_be_disabled()
  assert attempts[1]['emails']==['volunteer@example.com','long@example.com']
  assert attempts[1]['timestamp'].endswith('T09:00:00+08:00')
  page.get_by_label('Search attendance roster').fill('missing')
  expect(page.get_by_text('No names match your search.',exact=True)).to_be_visible()
  page.get_by_label('Search attendance roster').fill('')
  page.get_by_label('Roster role').select_option('student')
  expect(page.get_by_label('Present: Ana Student',exact=True)).to_be_visible()
  page.get_by_role('tab',name='Session Sheet',exact=True).click()
  delete=page.get_by_role('button',name='Delete attendance records for Vera Volunteer').filter(visible=True)
  page.once('dialog',lambda dialog:dialog.dismiss())
  delete.click()
  assert any(log['id']=='volunteer@example.com' for log in logs)
  def confirm(dialog):
   assert 'Nov 29' in dialog.message
   dialog.accept()
  page.once('dialog',confirm)
  delete.click()
  expect(delete).to_have_count(0)
  assert any(log['id']=='older' for log in logs)
  page.get_by_role('tab',name='Checklist',exact=True).click()
  expect(page.get_by_role('button',name='Attendance date',exact=True)).to_contain_text('Nov 29')
  expect(page.get_by_label('Present: Vera Volunteer',exact=True)).not_to_be_checked()
  page.get_by_role('button',name='Attendance date',exact=True).click()
  page.get_by_role('button',name='Choose 2026-11-28',exact=True).click()
  expect(page.get_by_label('Present: Vera Volunteer',exact=True)).to_be_checked()
  assert not errors,(label,errors)
  print(label,'PASS: recorded-date defaults, day navigation, saved checks, retry, scoped deletion/cancel, cross-tab date, search, no overflow')
  ctx.close()
 browser.close()
