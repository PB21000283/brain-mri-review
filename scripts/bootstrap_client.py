"""Use the temporary setup endpoint without ever exporting the Supabase service key."""
import argparse
import concurrent.futures
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import time
import urllib.request
import urllib.error
import urllib.parse

ROOT=Path(__file__).resolve().parents[1]
LOCAL=ROOT/'.local'
SETUP_PATH=LOCAL/'cloud-setup.json'
def read_setup():return json.loads(SETUP_PATH.read_text())
def request(body=None,*,image=None,path=None,authorized=True):
    setup=read_setup();url=setup['url']
    headers={'Content-Type':'application/json'}
    if authorized:headers['x-setup-token']=setup['token']
    raw=json.dumps(body).encode() if body is not None else image
    if image is not None:
        url+='?'+urllib.parse.urlencode({'action':'image','path':path});headers['Content-Type']='image/png'
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,data=raw,headers=headers,method='POST'),timeout=75) as r:return json.load(r)
        except urllib.error.HTTPError as e:
            message=e.read().decode(errors='replace')[:600]
            if e.code not in [429,500,502,503,504] or attempt==3:raise RuntimeError(f'HTTP {e.code}: {message}') from None
        except (urllib.error.URLError,TimeoutError,http.client.RemoteDisconnected,ConnectionResetError):
            if attempt==3:raise RuntimeError('Network failure after limited retries') from None
        time.sleep(2**attempt)

def import_data(bundle=None,progress=None):
    bundle=bundle or LOCAL/'import';manifest=json.loads((bundle/'manifest.json').read_text());rows=json.loads((bundle/'questions.json').read_text())
    request({'action':'dataset','dataset':manifest['dataset']})
    for start in range(0,len(rows),100):request({'action':'questions','rows':rows[start:start+100]})
    print(f'{len(rows)} question rows imported',flush=True)
    progress=progress or LOCAL/'cloud-image-progress.json'
    done=set(json.loads(progress.read_text())) if progress.exists() else set()
    jobs=[(path,info) for path,info in manifest['images'].items() if path not in done]
    def upload(item):
        path,info=item;raw=Path(info['path']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=info['sha256']:raise RuntimeError('Local image checksum mismatch')
        request(image=raw,path=path);return path
    failed=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures={pool.submit(upload,j):j[0] for j in jobs}
        for f in concurrent.futures.as_completed(futures):
            try:done.add(f.result())
            except Exception as e:failed.append({'path':futures[f],'error':str(e)})
            tmp=progress.with_suffix('.tmp');tmp.write_text(json.dumps(sorted(done)));tmp.replace(progress)
            if len(done)%100==0:print(f'Images: {len(done)}/{len(manifest["images"])}',flush=True)
    print(json.dumps({'questions':len(rows),'uploaded_images':len(done),'failures':failed},ensure_ascii=False),flush=True)
    if failed:raise SystemExit(1)

def accounts():
    destination=LOCAL/'physician-accounts.json'
    if destination.exists():data=json.loads(destination.read_text())
    else:
        data={'site':'https://pb21000283.github.io/brain-mri-review/','accounts':[
          {'login':login,'email':login+'@brain-review.invalid','name':name,'password':secrets.token_urlsafe(18),'role':role}
          for login,name,role in [('admin','项目管理员','admin'),('doctor01','医生01','doctor'),('doctor02','医生02','doctor')]]}
        fd=os.open(destination,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:json.dump(data,f,ensure_ascii=False,indent=2)
    result=request({'action':'users','users':data['accounts']})
    for user in result['users']:
        next(x for x in data['accounts'] if x['email']==user['email'])['id']=user['id']
    destination.write_text(json.dumps(data,ensure_ascii=False,indent=2));destination.chmod(0o600)
    print(json.dumps({'created_or_reused':len(data['accounts']),'doctors':2,'admins':1,'credentials_file':str(destination)},ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['ping','import','accounts','cleanup-tests'])
    parser.add_argument('--setup',type=Path,default=SETUP_PATH);parser.add_argument('--bundle',type=Path);parser.add_argument('--progress',type=Path);a=parser.parse_args()
    SETUP_PATH=a.setup
    if a.action=='ping':print(json.dumps(request({'action':'ping'})))
    elif a.action=='import':import_data(a.bundle,a.progress)
    elif a.action=='accounts':accounts()
    else:print(json.dumps(request({'action':'cleanup_tests'})))
