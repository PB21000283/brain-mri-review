"""Live QA against isolated temporary QA accounts; no physician evaluations are fabricated."""
import concurrent.futures
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import secrets
import time
import urllib.request
import urllib.error

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('bootstrap_client',ROOT/'scripts/bootstrap_client.py')
setup=importlib.util.module_from_spec(spec);spec.loader.exec_module(setup)
config=json.loads((ROOT/'config.local.json').read_text())
BASE=config['supabaseUrl'];KEY=config['supabasePublishableKey']
checks=[]

def api(method,path,body=None,token=None,binary=False):
    headers={'apikey':KEY,'Content-Type':'application/json'}
    if token:headers['Authorization']='Bearer '+token
    raw=json.dumps(body).encode() if body is not None else None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE+path,data=raw,headers=headers,method=method),timeout=60) as r:
                data=r.read();return r.status,data if binary else json.loads(data) if data else None
        except urllib.error.HTTPError as e:
            if e.code in [429,500,502,503,504] and attempt<2:time.sleep(2**attempt);continue
            raw=e.read()
            try:data=json.loads(raw)
            except ValueError:data={'error':'Non-JSON HTTP failure'}
            return e.code,data
        except (urllib.error.URLError,TimeoutError):
            if attempt==2:raise RuntimeError('Network failure during live check') from None
            time.sleep(2**attempt)

setup.request({'action':'cleanup_tests'})
users=[{'login':f'qatest0{i}','email':f'qatest0{i}@brain-review.invalid','name':f'自动测试{i}（非医生）','password':secrets.token_urlsafe(18),**extra} for i,extra in [(1,{}),(2,{'tasks':['IMI']}),(3,{'assigned':False})]]
created=setup.request({'action':'users','users':users})
for u in users:u['id']=next(x['id'] for x in created['users'] if x['email']==u['email'])
path=ROOT/'.local/qa-accounts.json';fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
with os.fdopen(fd,'w') as f:json.dump(users,f,ensure_ascii=False,indent=2)
tokens=[]
for u in users:
    status,data=api('POST','/auth/v1/token?grant_type=password',{'email':u['email'],'password':u['password']})
    assert status==200,('QA login failed',status)
    tokens.append(data['access_token'])

status,data=api('GET','/rest/v1/questions?select=question_id&limit=1');assert status in [401,403]
checks.append('Anonymous clients cannot read the question table')
cloud=[]
for offset in range(0,2500,500):
    status,data=api('GET',f'/rest/v1/questions?select=*&dataset_id=eq.brain-mri-2000-v3&order=review_id&limit=500&offset={offset}',token=tokens[0]);assert status==200
    cloud.extend(data)
    if len(data)<500:break
local=json.loads((ROOT/'.local/import/questions.json').read_text())
assert sorted(cloud,key=lambda x:x['question_id'])==sorted(local,key=lambda x:x['question_id'])
checks.append('All 2000 remote question records exactly match sanitized local source')
status,data=api('GET','/rest/v1/questions?select=task_code&limit=1000',token=tokens[1]);assert status==200 and len(data)==854 and all(q['task_code']=='IMI' for q in data)
status,data=api('GET','/rest/v1/questions?select=question_id',token=tokens[2]);assert status==200 and data==[]
checks.append('Task assignments enforced: IMI-only account sees 854; unassigned account sees zero')
question=next(q for q in cloud if q['review_id']=='N0001')
payload={'image_quality':'clear','answer_assessment':'correct','question_quality':'clear','task_match':'match','laterality':'na','translation':'consistent','verdict':'accept','suggested_answer':'','notes':'AUTOMATED QA ONLY; WILL BE REMOVED'}
body={'p_dataset_id':'brain-mri-2000-v3','p_question_id':question['question_id'],'p_payload':payload,'p_status':'submitted','p_expected_revision':0}
status,data=api('POST','/rest/v1/rpc/save_review',body,tokens[0]);assert status==200 and data['revision']==1
status,data=api('POST','/rest/v1/rpc/save_review',body,tokens[0]);assert status>=400 and 'REVIEW_CONFLICT' in data.get('message','')
body['p_expected_revision']=1
status,data=api('POST','/rest/v1/rpc/save_review',body,tokens[0]);assert status==200 and data['revision']==2
status,data=api('GET','/rest/v1/reviews?select=*',token=tokens[1]);assert status==200 and data==[]
status,data=api('PATCH',f'/rest/v1/profiles?id=eq.{users[0]["id"]}',{'role':'admin'},tokens[0]);assert status in [401,403]
status,data=api('PATCH',f'/rest/v1/reviews?doctor_id=eq.{users[0]["id"]}',{'status':'draft'},tokens[1]);assert status in [401,403]
checks.append('Real saves persist and version; conflicting updates rejected; another doctor cannot read/write reviews or promote role')
status,data=api('POST','/functions/v1/review-admin',{'action':'create_doctor','login':'should_not_exist','name':'blocked'},tokens[0]);assert status==403
status,data=api('POST','/functions/v1/review-admin',{'action':'create_doctor'});assert status==401
checks.append('Account provisioning endpoint rejects doctors and anonymous callers')
status,data=api('GET','/storage/v1/object/authenticated/brain-review-private/'+question['image_path'],token=tokens[2],binary=True);assert status>=400
status,data=api('GET','/storage/v1/object/public/brain-review-private/'+question['image_path'],binary=True);assert status>=400
checks.append('Unassigned users and public storage URLs cannot read private images')
manifest=json.loads((ROOT/'.local/import/manifest.json').read_text())
def verify_image(item):
    remote,info=item;status,raw=api('GET','/storage/v1/object/authenticated/brain-review-private/'+remote,token=tokens[0],binary=True)
    if status!=200 or hashlib.sha256(raw).hexdigest()!=info['sha256']:raise AssertionError('Remote image checksum mismatch: '+remote)
    return len(raw)
verified=0;total_bytes=0
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    for n in pool.map(verify_image,manifest['images'].items()):
        verified+=1;total_bytes+=n
        if verified%100==0:print(f'Cloud image hashes verified: {verified}/1144',flush=True)
assert verified==1144
checks.append('All 1144 private images downloaded with a valid user session and SHA256 matched')
result={'checked_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'passed','live_backend_tested':True,
        'question_count':len(cloud),'image_count':verified,'image_bytes_verified':total_bytes,'checks':checks,
        'qa_accounts_are_temporary':True,'qa_cleanup_pending':True,'real_physician_reviews_created':0}
(ROOT/'audit/live_backend_check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps(result,ensure_ascii=False,indent=2))
