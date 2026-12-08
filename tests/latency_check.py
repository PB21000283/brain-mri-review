"""Read-only browser latency measurements; never submit a physician review.

Uses a fresh browser context and an existing local account. A short, identical
reading interval is used before each sequential navigation in before/after runs.
"""
import argparse
import datetime
import json
from pathlib import Path
import statistics
import time
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--url',default='https://pb21000283.github.io/brain-mri-review/')
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--label',required=True)
parser.add_argument('--think-ms',type=int,default=1500)
parser.add_argument('--steps',type=int,default=8)
parser.add_argument('--account-file',type=Path)
args=parser.parse_args()
account=json.loads(args.account_file.read_text()) if args.account_file else next(a for a in json.loads((ROOT/'.local/physician-accounts.json').read_text())['accounts'] if a['login']=='doctor01')
requests=[];errors=[]

def ready(page,number=None):
    page.wait_for_function("n=>{const i=document.querySelector('#question-image');return (!n||document.querySelector('#question-number').textContent===n)&&!i.hidden&&i.complete&&i.naturalWidth>0}",arg=number,timeout=90000)

with sync_playwright() as p:
    browser=p.chromium.launch(headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    context=browser.new_context(viewport={'width':1440,'height':1080})
    page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    def finished(request):
        path=urlparse(request.url).path
        category=next((name for prefix,name in [('/auth/v1/token','login'),('/rest/v1/questions','questions'),('/rest/v1/profiles','profile'),('/rest/v1/reviews','reviews'),('/storage/v1/object/','image')] if path.startswith(prefix)),None)
        if category:
            duration=round(request.timing['responseEnd'],2)
            requests.append({'category':category,'duration_ms':duration})
            if category!='image':print(f'{args.label}: {category} request {duration:.0f} ms',flush=True)
    page.on('requestfinished',finished)
    started=time.perf_counter()
    print(f'{args.label}: opening website',flush=True)
    page.goto(args.url,wait_until='load',timeout=90000)
    page.locator('#email').wait_for(state='visible')
    login_page_ms=(time.perf_counter()-started)*1000
    page.locator('#email').fill(account['login']);page.locator('#password').fill(account['password'])
    started=time.perf_counter();page.locator('#login-submit').click()
    page.wait_for_function("()=>!document.querySelector('#workspace').hidden||document.querySelector('#login-error').textContent",timeout=90000)
    assert not page.locator('#login-error').text_content(), 'Measurement login failed: '+page.locator('#login-error').text_content()
    print(f'{args.label}: question text ready',flush=True)
    ready(page)
    first_image_ms=(time.perf_counter()-started)*1000
    assert '2000' in page.locator('#total-count').inner_text()
    initial_number=page.locator('#question-number').inner_text()
    initial_questions=sum(r['category']=='questions' for r in requests)
    print(f'{args.label}: login to first image {first_image_ms:.0f} ms; question requests {initial_questions}',flush=True)
    navigation=[]
    for _ in range(args.steps):
        page.wait_for_timeout(args.think_ms)
        current=page.locator('#question-number').inner_text();expected=f'N{int(current[1:])+1:04d}'
        images_before=sum(r['category']=='image' for r in requests)
        started=time.perf_counter();page.locator('#next-question').click();ready(page,expected)
        elapsed=(time.perf_counter()-started)*1000
        navigation.append({'milliseconds':round(elapsed,2),'images_completed_during_wait':sum(r['category']=='image' for r in requests)-images_before})
        print(f'{args.label}: next image {len(navigation)} {elapsed:.0f} ms',flush=True)
    started=time.perf_counter();page.locator('#search').fill('N1200');ready(page,'N1200')
    random_jump_ms=(time.perf_counter()-started)*1000
    dom_buttons=page.locator('#question-list button').count()
    awaitable_images=sum(r['category']=='image' for r in requests)
    page.locator('#logout').click();page.locator('#login-screen').wait_for(state='visible')
    assert not errors,errors
    context.close();browser.close()

durations=[x['milliseconds'] for x in navigation]
result={'checked_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'label':args.label,'url':args.url,'measurement_location':'Linux project server; not a measurement from the physician network',
        'real_network':True,'network_throttling':False,'question_count':2000,'reading_interval_ms':args.think_ms,
        'login_page_ms':round(login_page_ms,2),'login_to_first_image_ms':round(first_image_ms,2),
        'initial_question_requests':initial_questions,'initial_question':initial_number,
        'next_image_median_ms':round(statistics.median(durations),2),'next_image_max_ms':max(durations),
        'navigation':navigation,'random_jump_including_search_debounce_ms':round(random_jump_ms,2),
        'request_durations':requests,'image_requests_completed':awaitable_images,'filtered_question_buttons':dom_buttons,
        'page_errors':errors,'physician_reviews_written':0}
args.output.parent.mkdir(parents=True,exist_ok=True)
args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:result[k] for k in ['label','login_to_first_image_ms','next_image_median_ms','next_image_max_ms','random_jump_including_search_debounce_ms','initial_question_requests']},ensure_ascii=False))
