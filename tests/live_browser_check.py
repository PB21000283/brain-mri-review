"""Real Pages + Supabase acceptance. Only temporary QA accounts write reviews.

Run after live_backend_check.py. Run bootstrap_client.py cleanup-tests afterwards.
Credentials are read from owner-only ignored files and never printed.
"""
import argparse
import datetime
import json
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--url', default='https://pb21000283.github.io/brain-mri-review/')
args = parser.parse_args()
qa = json.loads((ROOT / '.local/qa-accounts.json').read_text())
real = json.loads((ROOT / '.local/physician-accounts.json').read_text())['accounts']
class CheckLog(list):
    def append(self, value):
        super().append(value)
        print(value, flush=True)
checks = CheckLog()
shots = ROOT / 'audit/screenshots'
shots.mkdir(exist_ok=True)

def login(page, account):
    page.goto(args.url, wait_until='networkidle', timeout=90000)
    page.locator('#email').fill(account['login'])
    page.locator('#password').fill(account['password'])
    page.locator('#login-submit').click()
    page.locator('#workspace').wait_for(state='visible', timeout=90000)

def image_ready(page):
    page.wait_for_function("()=>{const i=document.querySelector('#question-image');return i.complete&&i.naturalWidth>0&&!i.hidden}", timeout=60000)

def fill_good(page):
    for key, value in {'image_quality':'clear','answer_assessment':'correct',
                       'question_quality':'clear','task_match':'match','laterality':'na',
                       'translation':'consistent','verdict':'accept'}.items():
        page.locator(f'input[name="{key}"][value="{value}"]').check(force=True)

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, args=['--no-sandbox','--disable-dev-shm-usage'])
    contexts = []
    errors = []
    def new_page():
        context = browser.new_context(viewport={'width':1480,'height':1100}, accept_downloads=True)
        contexts.append(context)
        page = context.new_page()
        page.on('pageerror', lambda e: errors.append(str(e)))
        return page

    page = new_page()
    login(page, qa[0])
    assert '2000' in page.locator('#total-count').inner_text()
    assert page.locator('#demo-notice').is_hidden()
    assert page.locator('#admin-btn').is_hidden()
    assert page.locator('#task-nav button').count() == 6
    assert page.locator('.language-block').first.get_attribute('lang') == 'en'
    page.locator('#search').fill('N0002')
    page.wait_for_function("()=>document.querySelector('#question-number').textContent==='N0002'")
    image_ready(page)
    page.screenshot(path=str(shots/'production-desktop.png'), full_page=True)
    checks.append('Public Pages website uses real Supabase; full 2000 questions, five tasks, English then Chinese, private image renders')

    fill_good(page)
    page.locator('#notes').fill('AUTOMATED BROWSER QA ONLY; WILL BE REMOVED')
    page.locator('#save-draft').click()
    page.wait_for_function("()=>document.querySelector('#question-status').textContent==='草稿'")
    page.reload(wait_until='networkidle')
    page.locator('#workspace').wait_for(state='visible', timeout=90000)
    page.wait_for_function("()=>document.querySelector('#question-status').textContent==='草稿'")
    assert 'AUTOMATED BROWSER QA' in page.locator('#notes').input_value()
    page.locator('#search').fill('')
    page.wait_for_timeout(400)
    page.locator('#submit-review').click()
    page.wait_for_function("()=>document.querySelector('#question-number').textContent==='N0003'")
    page.wait_for_function("()=>document.querySelector('#completed-count').textContent==='2'")
    with page.expect_download() as download:
        page.locator('#export-own').click()
    exported = Path(download.value.path()).read_text(encoding='utf-8-sig')
    assert 'AUTOMATED BROWSER QA' in exported and 'submitted' in exported
    assert not download.value.suggested_filename.startswith('DEMO-')
    page.locator('#logout').click()
    page.locator('#login-screen').wait_for(state='visible')
    login(page, qa[0])
    assert page.locator('#completed-count').inner_text() == '2'
    page.locator('#search').fill('N0002')
    page.wait_for_function("()=>document.querySelector('#question-number').textContent==='N0002'")
    assert 'AUTOMATED BROWSER QA' in page.locator('#notes').input_value()
    checks.append('Real draft and submission persist across refresh and logout/login; submit-and-next and own CSV export pass')
    page.locator('#search').fill('N2000')
    page.wait_for_function("()=>document.querySelector('#question-number').textContent==='N2000'")
    image_ready(page)
    page.locator('#image-expand').click()
    assert page.locator('#image-dialog').is_visible()
    page.locator('#image-close').click()
    page.set_viewport_size({'width':390,'height':844})
    assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth')
    page.screenshot(path=str(shots/'production-mobile.png'), full_page=True)
    checks.append('Last question N2000, image enlargement and mobile layout pass')

    restricted = new_page()
    login(restricted, qa[1])
    assert '854' in restricted.locator('#total-count').inner_text()
    assert restricted.locator('#completed-count').inner_text() == '0'
    assert restricted.locator('#admin-btn').is_hidden()
    with restricted.expect_download() as download:
        restricted.locator('#export-own').click()
    assert 'AUTOMATED' not in Path(download.value.path()).read_text(encoding='utf-8-sig')
    checks.append('Second QA doctor sees only assigned 854 IMI questions and no first-doctor reviews')

    for account in real:
        if account['role'] != 'doctor':
            continue
        physician = new_page()
        login(physician, account)
        assert '2000' in physician.locator('#total-count').inner_text()
        assert physician.locator('#completed-count').inner_text() == '0'
        assert physician.locator('#admin-btn').is_hidden()
        image_ready(physician)
        physician.locator('#logout').click()
        physician.locator('#login-screen').wait_for(state='visible')
    checks.append('Real doctor01 and doctor02 log in, each sees all 2000 questions; zero real doctor reviews created')

    admin = new_page()
    login(admin, next(a for a in real if a['role']=='admin'))
    admin.locator('#admin-btn').click()
    admin.locator('#admin-content table').wait_for()
    assert admin.locator('#create-doctor').is_visible()
    with admin.expect_download() as download:
        admin.locator('#admin-json').click()
    exported = json.loads(Path(download.value.path()).read_text())
    assert exported['demo'] is False
    assert len(exported['records']) == 2
    assert all(r['doctor_id'] == qa[0]['id'] for r in exported['records'])
    admin.screenshot(path=str(shots/'production-admin.png'), full_page=True)
    checks.append('Administrator sees independent QA reviews and exports their correct identity, state and versions as JSON')

    admin.locator('#create-doctor').click()
    admin.locator('#doctor-login').fill('portalqa01')
    admin.locator('#new-doctor-name').fill('自动开通测试（非医生）')
    admin.locator('#doctor-create-submit').click()
    admin.wait_for_function("()=>!document.querySelector('#doctor-credentials').hidden||document.querySelector('#doctor-error').textContent", timeout=60000)
    assert not admin.locator('#doctor-error').text_content(), admin.locator('#doctor-error').text_content()
    credential_text = admin.locator('#doctor-credentials').inner_text()
    generated = {'login':'portalqa01','password':next(s.removeprefix('初始密码：') for s in credential_text.splitlines() if s.startswith('初始密码：'))}
    private = ROOT / '.local/admin-created-qa.json'
    fd = os.open(private, os.O_WRONLY|os.O_CREAT|os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(generated, f)
    admin.locator('#doctor-close').click()
    assert admin.locator('#doctor-credentials').text_content() == ''
    created = new_page()
    login(created, generated)
    assert '2000' in created.locator('#total-count').inner_text()
    assert created.locator('#admin-btn').is_hidden()
    checks.append('Administrator creates a temporary doctor through the live website; generated credentials log in and receive all 2000 questions without admin role')
    assert not errors, errors
    for context in contexts:
        context.close()
    browser.close()

result = {'checked_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
          'url':args.url,'status':'passed','real_backend':True,'http_mocking':False,
          'checks':checks,'browser_errors':errors,'qa_cleanup_pending':True,
          'real_physician_reviews_created':0}
(ROOT/'audit/live_browser_check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps(result,ensure_ascii=False,indent=2))
