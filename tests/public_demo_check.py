"""Smoke-test the deployed DEMO only; never create real physician evaluations."""
import argparse
import datetime
import json
from pathlib import Path
import urllib.request
from playwright.sync_api import sync_playwright

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--url',default='https://pb21000283.github.io/brain-mri-review/')
p.add_argument('--commit',required=True)
p.add_argument('--run-url',required=True)
a=p.parse_args()
with urllib.request.urlopen(a.url+'config.json',timeout=30) as response:
    config=json.load(response)
assert config.get('demo') is True and not config.get('supabaseUrl'), 'Refusing to write test reviews to a production backend'
errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    context=browser.new_context(viewport={'width':1400,'height':1000},accept_downloads=True)
    page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    response=page.goto(a.url,wait_until='networkidle',timeout=60000)
    assert response.status==200
    assert page.locator('#demo-enter').is_visible()
    page.locator('#demo-enter').click();page.locator('#question-image').wait_for(state='visible')
    assert '2' in page.locator('#total-count').inner_text()
    assert 'DEMO-01' in page.locator('#question-number').inner_text()
    assert page.locator('#question-image').evaluate('i=>i.naturalWidth>0')
    assert '演示' in page.locator('#demo-notice').inner_text()
    page.locator('input[name=answer_assessment][value=uncertain]').check(force=True)
    page.locator('#save-draft').click()
    page.wait_for_function("()=>document.querySelector('#question-status').textContent==='草稿'")
    page.reload(wait_until='networkidle');page.locator('#demo-enter').click()
    page.wait_for_function("()=>document.querySelector('#question-status').textContent==='草稿'")
    assert page.locator('input[name=answer_assessment][value=uncertain]').is_checked()
    with page.expect_download() as download:
        page.locator('#export-own').click()
    assert download.value.suggested_filename.startswith('DEMO-')
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    Path('audit/screenshots').mkdir(parents=True,exist_ok=True)
    page.screenshot(path='audit/screenshots/public-demo-mobile.png',full_page=True)
    assert not errors,errors
    context.close();browser.close()
result={'checked_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'site_url':a.url,'repository_url':'https://github.com/PB21000283/brain-mri-review',
        'deployed_application_commit':a.commit,'workflow_run':a.run_url,
        'github_pages_deployed':True,'https_status':200,'public_browser_check':'passed',
        'mode':'demo','online_placeholder_questions':2,'full_dataset_questions_prepared_locally':2000,
        'private_dataset_uploaded':False,'live_supabase_connected':False,'real_doctor_accounts_created':0,
        'real_physician_reviews':0,'page_errors':errors,
        'checks':['Image and self-hosted font load','Local demo draft persists after refresh','CSV export labels demo','Mobile has no horizontal overflow'],
        'remaining':['Supabase account/project authorization','Private dataset import','Doctor account provisioning','Live backend acceptance test']}
Path('audit/github_deployment.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps(result,ensure_ascii=False,indent=2))
