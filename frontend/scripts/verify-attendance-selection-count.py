"""Regression: six selected volunteers must stay six after saving and role filtering."""
from playwright.sync_api import sync_playwright, expect

users=[{'email':email,'name':f'Volunteer {i+1}','role':'volunteer'} for i,email in enumerate(
    ['First@Example.com',' Second@example.com ','third@example.com','fourth@example.com','fifth@example.com','sixth@example.com'])]
users.append({'email':'student@example.com','name':'Student Fixture','role':'student'})
logs=[{'id':'student','email':'student@example.com','event':'Onboarding','session':'Morning','type':'Time In','timestamp':'2026-11-29T09:00:00+08:00'}]
submitted=[]
with sync_playwright() as p:
 browser=p.chromium.launch(headless=True)
 context=browser.new_context(viewport={'width':1440,'height':1000},reduced_motion='reduce',service_workers='block')
 page=context.new_page()
 page.add_init_script("localStorage.setItem('shore_user', JSON.stringify({email:'admin@example.com',role:'admin',name:'Admin'}));localStorage.setItem('shore_token','fixture-token');")
 def api(route):
  req=route.request;path=req.url.split('/api/',1)[-1].split('?',1)[0]
  if path=='users':route.fulfill(json={'users':users})
  elif path=='attendance' and req.method=='GET':route.fulfill(json={'attendance':logs})
  elif path=='attendance/checklist':
   body=req.post_data_json;submitted.extend(body['emails'])
   for email in body['emails']:logs.append({'id':email,'email':email,'event':body['event'],'session':body['session'],'type':'Time In','timestamp':body['timestamp']})
   route.fulfill(json={'success':True,'savedCount':len(body['emails']),'alreadyRecordedCount':0})
  elif path=='tracker_data':route.fulfill(json={'pre':{},'post':{}})
  elif path=='unread_counts':route.fulfill(json={'announcements':0})
  else:route.fulfill(json={})
 context.route('**/api/**',api)
 page.goto('http://127.0.0.1:5173/#attendance');page.wait_for_load_state('networkidle')
 page.get_by_role('tab',name='Checklist',exact=True).click()
 page.get_by_role('button',name='Actual Time In',exact=True).click()
 page.get_by_role('button',name='Set Time',exact=True).click()
 page.get_by_role('button',name='Select Visible',exact=True).click()
 expect(page.get_by_role('button',name='Save Selected (6)',exact=True)).to_be_enabled()
 page.get_by_role('button',name='Save Selected (6)',exact=True).click()
 expect(page.get_by_text('6 saved.',exact=True)).to_be_visible()
 assert len(set(submitted))==6,submitted
 expect(page.get_by_role('checkbox',checked=True)).to_have_count(6)
 page.reload();page.wait_for_load_state('networkidle')
 page.get_by_role('tab',name='Session Sheet',exact=True).click()
 page.get_by_label('Filter by role',exact=True).select_option('Volunteer')
 table=page.get_by_role('table')
 expect(table.get_by_role('row')).to_have_count(7) # header and all six volunteers
 for i in range(6):expect(table.get_by_text(f'Volunteer {i+1}',exact=True)).to_be_visible()
 page.get_by_role('tab',name='Checklist',exact=True).click()
 expect(page.get_by_role('checkbox',checked=True)).to_have_count(6)
 browser.close()
print('PASS: 6 selected -> 6 submitted -> 6 saved -> 6 volunteer rows -> 6 checked after reload, including mixed-case/space emails')
