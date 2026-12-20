"""Read-only production checks. Credentials stay in local owner-only files."""
import argparse
import concurrent.futures
import datetime
import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.request
import time

ROOT=Path(__file__).resolve().parents[1]
config=json.loads((ROOT/'config.local.json').read_text())
parser=argparse.ArgumentParser()
parser.add_argument('--bundle',type=Path,default=ROOT/'.local/import-v5')
parser.add_argument('--output',type=Path,default=ROOT/'audit/disease_v5_backend_check.json')
parser.add_argument('--all-images',action='store_true')
parser.add_argument('--assignment-plan',type=Path,help='Private JSON mapping each login to its assigned question IDs')
args=parser.parse_args()
bundle=args.bundle
manifest=json.loads((bundle/'manifest.json').read_text())
expected=json.loads((bundle/'questions.json').read_text())
assert manifest['dataset']['id']==config['datasetId'] and len(expected)==manifest['dataset']['question_count']
accounts=json.loads((ROOT/'.local/physician-accounts.json').read_text())['accounts']
plan=json.loads(args.assignment_plan.read_text()) if args.assignment_plan else None
if plan is not None:
    assert set(plan)=={'doctor01','doctor02'}
    assert len(plan['doctor01'])==len(plan['doctor02'])==len(expected)//2
    assert set(plan['doctor01']).isdisjoint(plan['doctor02'])
    assert set(plan['doctor01']+plan['doctor02'])=={q['question_id'] for q in expected}

def request(path,token=None,body=None):
    headers={'apikey':config['supabasePublishableKey']}
    if token:headers['Authorization']='Bearer '+token
    if body is not None:headers['Content-Type']='application/json'
    req=urllib.request.Request(config['supabaseUrl']+path,headers=headers,
      data=json.dumps(body).encode() if body is not None else None)
    try:
        with urllib.request.urlopen(req,timeout=90) as response:return response.status,response.read()
    except urllib.error.HTTPError as e:return e.code,e.read()

result={'checked_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'dataset_id':config['datasetId'],'real_physician_reviews_written':0,'checks':[]}
query='/rest/v1/questions?select=dataset_id,question_id,review_id,task_code,image_path,content&dataset_id=eq.'+config['datasetId']+'&order=review_id&limit=1000'
status,data=request(query)
assert status in (200,401,403) and (status!=200 or json.loads(data)==[])
result['checks'].append('Anonymous access does not expose question rows')
image_access={}
credentials={}
result['assigned_counts']={}
for account in accounts:
    if account['login'] not in ('doctor01','doctor02'):continue
    status,data=request('/auth/v1/token?grant_type=password',body={'email':account['email'],'password':account['password']})
    assert status==200,'Physician login failed'
    token=json.loads(data)['access_token']
    status,data=request(query,token)
    login=account['login']
    assigned=set(plan[login]) if plan else {q['question_id'] for q in expected}
    visible=sorted((q for q in expected if q['question_id'] in assigned),key=lambda q:q['review_id'])
    assert status==200 and json.loads(data)==visible
    result['assigned_counts'][login]=len(visible)
    credentials[login]=token
    for q in visible:image_access[q['image_path']]=token
    result['checks'].append(login+f': {len(visible)} assigned questions exactly match sanitized source')
    if plan:
        allowed={q['image_path'] for q in visible}
        blocked=sorted(set(manifest['images'])-allowed)
        if blocked:
            status,_=request('/storage/v1/object/authenticated/brain-review-private/'+blocked[0],token)
            assert status in (400,401,403,404),'Out-of-scope image was accessible'
            result['checks'].append(login+': out-of-scope image denied')
assert set(credentials)=={'doctor01','doctor02'} and set(image_access)==set(manifest['images'])

# Sample one item for every task/modality cell, without exposing source metadata online.
source=[json.loads(s) for s in (Path(manifest['source'])/manifest.get('source_file','questions.jsonl')).read_text().splitlines()]
by_id={q['question_id']:q for q in expected};seen=set();paths=set()
for q in source:
    if q['question_id'] not in by_id:continue
    pair=q['task_code'],q['effective_sequence']
    if pair not in seen:seen.add(pair);paths.add(by_id[q['question_id']]['image_path'])
if args.all_images:paths=set(manifest['images'])
def inspect(path):
    for attempt in range(4):
        try:
            status,data=request('/storage/v1/object/authenticated/brain-review-private/'+path,image_access[path])
            if status==200:
                assert hashlib.sha256(data).hexdigest()==manifest['images'][path]['sha256']
                return path
            if status not in (429,500,502,503,504):raise AssertionError(f'Storage read failed: {status}')
        except (urllib.error.URLError,TimeoutError,ConnectionError):
            if attempt==3:raise
        time.sleep(2**attempt)
    raise RuntimeError('Image verification failed after bounded retries')
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    for n,_ in enumerate(pool.map(inspect,sorted(paths)),1):
        if n%100==0:print(f'Verified {n}/{len(paths)}',flush=True)
result['checks'].append('Private image downloads match the source SHA256 for all sampled task/modality cells')
result['sampled_task_modality_cells']=len(seen);result['unique_remote_images_sampled']=len(paths)
result['verified_all_images']=len(paths)==len(manifest['images'])
path=next(iter(paths));status,_=request('/storage/v1/object/brain-review-private/'+path)
assert status in (400,401,403,404),'Unauthenticated image endpoint unexpectedly allowed download'
status,_=request('/functions/v1/brain-review-setup',body={'action':'ping'})
assert status==410,'Temporary importer is not closed'
result['checks'].append('Private images reject anonymous download; temporary import endpoint returns 410')
for session in credentials.values():
    status,_=request('/auth/v1/logout?scope=local',session,{})
    assert status in (200,204)
result['status']='passed'
args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(result,ensure_ascii=False,indent=2))
