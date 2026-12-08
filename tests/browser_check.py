"""Browser integration checks. Cloud responses are MOCKED; no real accounts/calls."""
import argparse
import base64
import hashlib
from PIL import Image
import json
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote
from playwright.sync_api import sync_playwright

p=argparse.ArgumentParser()
p.add_argument('--url',default='http://127.0.0.1:4173')
p.add_argument('--bundle',type=Path,default=Path('.local/import'))
p.add_argument('--audit',type=Path,default=Path('audit'))
a=p.parse_args()
a.audit.mkdir(exist_ok=True);shots=a.audit/'screenshots';shots.mkdir(exist_ok=True)
rows=json.loads((a.bundle/'questions.json').read_text())
manifest=json.loads((a.bundle/'manifest.json').read_text())
checks=[]

def fill_good(page):
    for key,value in {'answer_assessment':'correct'}.items():
        page.locator(f'input[name="{key}"][value="{value}"]').check(force=True)

with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    context=browser.new_context(viewport={'width':1480,'height':1100},accept_downloads=True)
    page=context.new_page();errors=[];external=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:external.append(r.url) if not r.url.startswith(a.url) else None)
    page.goto(a.url,wait_until='networkidle')
    page.screenshot(path=str(shots/'login.png'),full_page=True)
    page.locator('#demo-enter').click();page.locator('#question-image').wait_for(state='visible')
    assert '2000' in page.locator('#total-count').inner_text()
    assert page.locator('#question-number').inner_text()=='N0001'
    assert page.locator('#task-nav button').count()==6
    assert page.locator('.language-block').first.get_attribute('lang')=='zh-CN'
    assert page.locator('.answer-tag').count()==2
    page.screenshot(path=str(shots/'desktop.png'),full_page=True)
    checks.append('Full 2000-question dataset and five task categories; Chinese precedes English; only three answer judgments')
    page.locator('#submit-review').click()
    assert '请填写' in page.locator('#form-error').inner_text()
    fill_good(page)
    assert page.locator('#review-form input[type=radio]').count()==3
    assert page.locator('#notes, #suggested-answer').count()==0
    page.locator('#save-draft').click();page.wait_for_function("()=>document.querySelector('#question-status').textContent==='草稿'")
    page.reload(wait_until='networkidle');page.locator('#demo-enter').click()
    page.wait_for_function("()=>document.querySelector('#question-status').textContent==='草稿'")
    assert page.locator('input[name=answer_assessment][value=correct]').is_checked()
    page.locator('#submit-review').click();page.wait_for_function("()=>document.querySelector('#question-number').textContent==='N0002'")
    assert page.locator('#completed-count').inner_text()=='1'
    checks.append('Validation, draft persistence after reload, submit-and-next, independent completed count')
    page.locator('input[name=answer_assessment][value=incorrect]').check(force=True)
    page.once('dialog',lambda d:d.dismiss())
    page.locator('#next-question').click();assert page.locator('#question-number').inner_text()=='N0002'
    page.once('dialog',lambda d:d.accept())
    page.locator('#next-question').click();page.wait_for_function("()=>document.querySelector('#question-number').textContent==='N0003'")
    page.locator('#search').fill('N2000');page.wait_for_function("()=>document.querySelector('#question-number').textContent==='N2000'")
    page.locator('#question-image').wait_for(state='visible');assert page.locator('#question-image').evaluate('i=>i.naturalWidth>0')
    page.locator('#zoom-in').click();assert page.locator('#zoom-label').inner_text()=='125%'
    page.locator('#image-reset').click();assert page.locator('#zoom-label').inner_text()=='100%'
    page.locator('#image-expand').click();assert page.locator('#image-dialog').is_visible();page.locator('#image-close').click()
    with page.expect_download() as download:
        page.locator('#export-own').click()
    downloaded=Path(download.value.path()).read_text(encoding='utf-8-sig')
    assert 'correct' in downloaded and 'submitted' in downloaded and 'verdict' not in downloaded
    checks.append('Unsaved-edit guard, N2000 search, original image decoding, zoom, large view, CSV export')
    page.locator('#admin-btn').click();page.locator('#admin-content table').wait_for();page.screenshot(path=str(shots/'overview.png'),full_page=True)
    page.locator('#back-review').click();page.locator('#search').fill('');page.wait_for_timeout(450)
    page.locator('button[data-task="LL"]').click();page.locator('#question-image').wait_for(state='visible')
    page.set_viewport_size({'width':390,'height':844});page.screenshot(path=str(shots/'mobile.png'),full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    assert page.locator('#review-form').is_visible()
    checks.append('Administrator overview and mobile layout without horizontal overflow')
    assert not errors,errors
    assert not external,external
    context.close()

    # Exercise actual Supabase SDK/auth/storage/RPC adapter with intercepted HTTP.
    # PostgreSQL RLS is tested separately against PGlite, not simulated here.
    mock={"reviews":{},"fail_save":True,"profile_reads":0,"question_pages":0,"password_changed":False}
    user={'id':'00000000-0000-0000-0000-000000000001','email':'test@example.invalid','aud':'authenticated','role':'authenticated','app_metadata':{},'user_metadata':{},'created_at':'2026-12-08T00:00:00Z'}
    def b64(value):return base64.urlsafe_b64encode(json.dumps(value).encode()).decode().rstrip('=')
    jwt=b64({'alg':'HS256','typ':'JWT'})+'.'+b64({'sub':user['id'],'aud':'authenticated','role':'authenticated','exp':int(time.time())+3600})+'.test-signature'
    def route_api(route):
        req=route.request;url=urlparse(req.url);path=unquote(url.path);qs=parse_qs(url.query)
        headers={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'*','Content-Type':'application/json','Access-Control-Expose-Headers':'Content-Range'}
        def reply(data,status=200):route.fulfill(status=status,headers=headers,body=json.dumps(data))
        if req.method=='OPTIONS':reply({});return
        if path=='/auth/v1/token':
            if req.post_data_json.get('password')=='wrong-password':reply({'msg':'Invalid login credentials','error_code':'invalid_credentials'},400);return
            reply({'access_token':jwt,'refresh_token':'synthetic-refresh-token','token_type':'bearer','expires_in':3600,'expires_at':int(time.time())+3600,'user':user});return
        if path=='/auth/v1/user':
            if req.method=='PUT':mock['password_changed']=True
            reply(user);return
        if path=='/auth/v1/logout':reply({});return
        if path=='/rest/v1/profiles':
            mock['profile_reads']+=1
            reply({'id':user['id'],'display_name':'接口测试医生','role':'doctor','active':True});return
        if path=='/rest/v1/questions':
            mock['question_pages']+=1
            offset=int(qs.get('offset',['0'])[0]);limit=int(qs.get('limit',['500'])[0]);headers['Content-Range']=f'{offset}-{min(offset+limit,len(rows))-1}/{len(rows)}';reply(rows[offset:offset+limit]);return
        if path=='/rest/v1/reviews':reply(list(mock['reviews'].values()));return
        if path=='/rest/v1/rpc/save_review':
            if mock['fail_save']:mock['fail_save']=False;reply({'message':'simulated network failure'},503);return
            data=req.post_data_json;old=mock['reviews'].get(data['p_question_id']);revision=old['revision'] if old else 0
            if revision!=data['p_expected_revision']:reply({'message':'REVIEW_CONFLICT'},409);return
            record={'doctor_id':user['id'],'dataset_id':data['p_dataset_id'],'question_id':data['p_question_id'],'payload':data['p_payload'],'status':data['p_status'],'revision':revision+1,'updated_at':'2026-12-08T12:00:00Z'}
            mock['reviews'][data['p_question_id']]=record;reply(record);return
        if '/storage/v1/object/' in path:
            remote=path.split('brain-review-private/',1)[1]
            route.fulfill(status=200,content_type='image/png',body=Path(manifest['images'][remote]['path']).read_bytes());return
        raise AssertionError('Unexpected mocked API path: '+path)
    context=browser.new_context(viewport={'width':1360,'height':1000})
    context.route('**/config.json',lambda r:r.fulfill(content_type='application/json',body=json.dumps({'demo':False,'supabaseUrl':'https://mock.supabase.co','supabasePublishableKey':'sb_publishable_SYNTHETIC_TEST_ONLY','datasetId':'brain-mri-2000-v3'})))
    context.route('https://mock.supabase.co/**',route_api)
    page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(a.url,wait_until='networkidle');page.locator('#email').fill(user['email']);page.locator('#password').fill('wrong-password');page.locator('#login-submit').click()
    page.wait_for_function("()=>document.querySelector('#login-error').textContent.includes('不正确')")
    page.locator('#password').fill('synthetic-password');page.locator('#login-submit').click();page.locator('#question-image').wait_for(state='visible')
    assert '2000' in page.locator('#total-count').inner_text()
    assert page.locator('#admin-btn').is_hidden()
    assert mock['question_pages']==4, mock
    first_button=page.locator('#question-list button').first.element_handle()
    page.locator('#next-question').click()
    page.wait_for_function("()=>document.querySelector('#question-number').textContent==='N0002'&&!document.querySelector('#question-image').hidden")
    assert first_button.evaluate('node=>node.isConnected'), 'Ordinary navigation rebuilt the question list'
    page.locator('#prev-question').click()
    page.wait_for_function("()=>document.querySelector('#question-number').textContent==='N0001'&&!document.querySelector('#question-image').hidden")
    page.evaluate("()=>{for(let i=0;i<3;i++)document.querySelector('#next-question').click();for(let i=0;i<3;i++)document.querySelector('#prev-question').click()}")
    page.wait_for_function("()=>document.querySelector('#question-number').textContent==='N0001'&&!document.querySelector('#question-image').hidden")
    actual=page.locator('#question-image').evaluate("async img=>{const canvas=document.createElement('canvas');canvas.width=img.naturalWidth;canvas.height=img.naturalHeight;const ctx=canvas.getContext('2d');ctx.drawImage(img,0,0);const raw=ctx.getImageData(0,0,canvas.width,canvas.height).data;return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',raw))).map(v=>v.toString(16).padStart(2,'0')).join('')}")
    expected=hashlib.sha256(Image.open(manifest['images'][rows[0]['image_path']]['path']).convert('RGBA').tobytes()).hexdigest()
    assert actual==expected, 'Rapid navigation displayed a mismatched image'
    checks.append('Adjacent-image prefetch, preserved sidebar DOM and correct image hash after rapid forward/back navigation')
    fill_good(page);page.locator('#save-draft').click()
    page.wait_for_function("()=>document.querySelector('#form-error').textContent.includes('连接失败')")
    assert page.locator('input[name=answer_assessment][value=correct]').is_checked()
    assert not mock['reviews']
    page.locator('#save-draft').click();page.wait_for_function("()=>document.querySelector('#question-status').textContent==='草稿'")
    page.reload(wait_until='networkidle');page.wait_for_function("()=>document.querySelector('#question-status').textContent==='草稿'")
    assert page.locator('input[name=answer_assessment][value=correct]').is_checked()
    mock['reviews'][rows[0]['question_id']]['revision']=2
    page.locator('input[name=answer_assessment][value=incorrect]').check(force=True);page.locator('#save-draft').click()
    page.wait_for_function("()=>document.querySelector('#form-error').textContent.includes('其他窗口')")
    assert page.locator('input[name=answer_assessment][value=incorrect]').is_checked()
    page.locator('#password-btn').click();page.locator('#new-password').fill('new-synthetic-password');page.locator('#confirm-password').fill('new-synthetic-password');page.locator('#password-form button[type="submit"]').click();page.locator('#password-dialog').wait_for(state='hidden')
    assert mock['password_changed']
    page.once('dialog',lambda d:d.accept());page.locator('#logout').click();page.locator('#login-screen').wait_for(state='visible')
    assert page.locator('#rating-fields input').count()==0
    assert not errors, errors
    checks.append('Mocked cloud: login error, SDK session restoration, 2000-row pagination, private image download, server failure preserves input, retry, revision conflict, password change, logout cleanup')
    context.close();browser.close()

result={'status':'passed','question_count':len(rows),'image_count':manifest['image_count'],'checks':checks,'page_errors':errors,'live_backend_tested':False,'real_doctor_reviews':0,'mock_http_tests':True}
(a.audit/'browser_check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps(result,ensure_ascii=False,indent=2))
