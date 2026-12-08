"""Live acceptance for the simplified review form, using one disposable QA account.

Requires the existing local administrator credential file. Does not modify doctor
reviews. After running, delete only the QA identity and records identified in the
owner-only .local/disease-v5-qa.json file; do not reopen the import endpoint.
"""
import argparse
import csv
import datetime
import io
import json
import os
from pathlib import Path
import secrets
import urllib.error
import urllib.request
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--count',type=int,default=220)
parser.add_argument('--id-prefix',default='V5-')
parser.add_argument('--qa-file',type=Path,default=ROOT/'.local/disease-v5-qa.json')
parser.add_argument('--output',type=Path,default=ROOT/'audit/disease_v5_browser_check.json')
parser.add_argument('--url',default='https://pb21000283.github.io/brain-mri-review/')
args=parser.parse_args()
config=json.loads((ROOT/'config.local.json').read_text())
admin=next(a for a in json.loads((ROOT/'.local/physician-accounts.json').read_text())['accounts'] if a['role']=='admin')
qa_path=args.qa_file
assert not qa_path.exists(), 'Inspect and clean up the prior disposable QA account before starting another run'

def private_save(data):
    fd=os.open(qa_path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w') as f:json.dump(data,f,ensure_ascii=False,indent=2)

def post(path,body,token=None):
    headers={'apikey':config['supabasePublishableKey'],'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    req=urllib.request.Request(config['supabaseUrl']+path,data=json.dumps(body).encode(),headers=headers)
    try:
        with urllib.request.urlopen(req,timeout=90) as r:return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'QA prerequisite failed with HTTP {e.code}') from None

session=post('/auth/v1/token?grant_type=password',{'email':admin['email'],'password':admin['password']})
suffix=secrets.token_hex(3)
qa={'login':'reviewqa'+suffix,'name':'QA-'+suffix,'email':'reviewqa'+suffix+'@brain-review.invalid','temporary':True}
private_save(qa)  # Record the exact cleanup target before the creation request.
created=post('/functions/v1/review-admin',{'action':'create_doctor','login':qa['login'],'name':qa['name']},session['access_token'])
qa.update(id=created['id'],password=created['initial_password'])
private_save(qa)
del session,created
print('Disposable QA doctor created; credentials remain in owner-only local file',flush=True)

checks=[];errors=[];payloads=[]
def record(message):checks.append(message);print(message,flush=True)
def login(page,account):
    page.goto(args.url,wait_until='networkidle',timeout=90000)
    page.locator('#email').fill(account['login']);page.locator('#password').fill(account['password'])
    page.locator('#login-submit').click()
    page.locator('#workspace').wait_for(state='visible',timeout=90000)

with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    context=browser.new_context(viewport={'width':1440,'height':1080},accept_downloads=True)
    page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:payloads.append(r.post_data_json['p_payload']) if '/rest/v1/rpc/save_review' in r.url and r.method=='POST' else None)
    login(page,qa)
    assert str(args.count) in page.locator('#total-count').inner_text()
    assert [page.locator('.language-block').nth(i).get_attribute('lang') for i in range(2)]==['zh-CN','en']
    assert page.locator('#review-form fieldset').count()==1
    assert page.locator('#review-form input[type=radio]').count()==3
    assert page.locator('.rating-options label>span').all_text_contents()==['正确','错误','无法确定']
    assert page.locator('#notes,#suggested-answer').count()==0
    page.locator('#submit-review').click()
    assert '请填写' in page.locator('#form-error').inner_text()
    page.wait_for_function("()=>document.querySelector('#question-image').naturalWidth>0",timeout=60000)
    (ROOT/'audit/screenshots').mkdir(exist_ok=True)
    page.screenshot(path=str(ROOT/f'audit/screenshots/{args.id_prefix.lower()}answer-only-desktop.png'),full_page=True)
    record(f'All {args.count} questions remain accessible; Chinese precedes English; only correct/incorrect/uncertain choices are shown')

    page.locator('input[name=answer_assessment][value=correct]').check(force=True)
    page.locator('#save-draft').click()
    page.wait_for_function("()=>document.querySelector('#question-status').textContent==='草稿'")
    page.reload(wait_until='networkidle')
    page.locator('#workspace').wait_for(state='visible',timeout=90000)
    assert page.locator('input[name=answer_assessment][value=correct]').is_checked()
    assert page.locator('#question-status').inner_text()=='草稿'
    record('One-field draft is stored in Supabase and restored after refresh')

    for index,value in enumerate(['correct','incorrect','uncertain'],1):
        assert page.locator('#question-number').inner_text()==f'{args.id_prefix}{index:04d}'
        page.locator(f'input[name=answer_assessment][value={value}]').check(force=True)
        with page.expect_response(lambda r:'/rest/v1/rpc/save_review' in r.url and r.request.method=='POST',timeout=60000) as response:
            page.locator('#submit-review').click()
        result=response.value
        assert result.status==200, ('Save failed',value,result.status)
        assert result.json()['payload']=={'answer_assessment':value}
        page.wait_for_function(f"()=>document.querySelector('#question-number').textContent==='{args.id_prefix}{index+1:04d}'")
    assert page.locator('#completed-count').inner_text()=='3'
    assert all(set(payload)=={'answer_assessment'} for payload in payloads)
    with page.expect_download() as download:page.locator('#export-own').click()
    exported=list(csv.DictReader(io.StringIO(Path(download.value.path()).read_text(encoding='utf-8-sig'))))
    assert len(exported)==3
    assert {r['answer_assessment'] for r in exported}=={'correct','incorrect','uncertain'}
    assert 'verdict' not in exported[0] and 'notes' not in exported[0]
    record('All three judgments submit without additional fields or correction text; cloud responses and CSV contain the exact single-field choices')

    page.locator('#search').fill(args.id_prefix+'0003')
    page.wait_for_function("n=>document.querySelector('#question-number').textContent===n",arg=args.id_prefix+"0003")
    assert page.locator('input[name=answer_assessment][value=uncertain]').is_checked()
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.screenshot(path=str(ROOT/f'audit/screenshots/{args.id_prefix.lower()}answer-only-mobile.png'),full_page=True)
    page.locator('#logout').click();page.locator('#login-screen').wait_for(state='visible')
    record('Saved choices can be reopened; mobile layout and logout pass')
    context.close()

    context=browser.new_context(viewport={'width':1440,'height':1080},accept_downloads=True)
    page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    login(page,admin)
    page.locator('#admin-btn').click();page.locator('#admin-content table').wait_for()
    row=page.locator('#admin-content tbody tr').filter(has_text=qa['name'])
    assert row.locator('td').all_text_contents()==[qa['name'],'3','0','1','1','1']
    with page.expect_download() as download:page.locator('#admin-json').click()
    records=json.loads(Path(download.value.path()).read_text())['records']
    mine=[r for r in records if r['doctor_id']==qa['id']]
    assert len(mine)==3
    assert {r['payload']['answer_assessment'] for r in mine}=={'correct','incorrect','uncertain'}
    record('Administrator summary and JSON export use correct/incorrect/uncertain, with one submitted QA record in each category')
    assert not errors,errors
    context.close();browser.close()

result={'checked_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'passed',
        'url':args.url,'live_supabase':True,'mock_http':False,'question_count':args.count,
        'checks':checks,'page_errors':errors,'qa_cleanup_pending':True,
        'real_physician_reviews_written':0,'temporary_review_count':3}
args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(result,ensure_ascii=False,indent=2))
