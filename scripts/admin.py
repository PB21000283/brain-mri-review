"""Server-only account/import CLI. Credentials are never printed or bundled."""
import argparse
import getpass
import json
import os
from pathlib import Path
import secrets
import urllib.request
import urllib.error
import urllib.parse

def request(method,path,body=None,mime='application/json',extra=None):
    url=os.environ.get('SUPABASE_URL','').rstrip('/')
    key=os.environ.get('SUPABASE_SERVICE_ROLE_KEY','')
    if not url.startswith('https://') or not key:
        raise SystemExit('缺少 SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY；只在本机管理员环境配置。')
    raw=body if isinstance(body,bytes) else json.dumps(body).encode() if body is not None else None
    headers={'apikey':key,'Content-Type':mime, **(extra or {})}
    if not key.startswith('sb_secret_'): headers['Authorization']='Bearer '+key
    req=urllib.request.Request(url+path, data=raw, headers=headers,method=method)
    try:
        with urllib.request.urlopen(req,timeout=60) as r:
            data=r.read();return json.loads(data) if data else None
    except urllib.error.HTTPError as e:
        # Do not dump headers or auth response bodies to terminal logs.
        raise SystemExit(f'后端请求失败 HTTP {e.code} ({method} {path.split("?")[0]})。检查配置及后台日志。') from None

def rest(table,query=''):
    return '/rest/v1/'+table+query

def import_data(a):
    m=json.loads((a.bundle/'manifest.json').read_text());rows=json.loads((a.bundle/'questions.json').read_text())
    dataset=m['dataset']; did=urllib.parse.quote(dataset['id'],safe='')
    old=request('GET',rest('datasets',f'?id=eq.{did}'))
    if old and old[0]['source_sha256']!=dataset['source_sha256']:
        raise SystemExit('同一 dataset_id 已有不同题库；请创建新版本，禁止覆盖医生已评的题目。')
    if not old: request('POST',rest('datasets'),dataset)
    for i,(remote,info) in enumerate(m['images'].items(),1):
        # POST with upsert is safe only for content-addressed paths.
        raw=Path(info['path']).read_bytes()
        import hashlib
        if hashlib.sha256(raw).hexdigest()!=info['sha256']: raise SystemExit('图像已变化，停止导入')
        request('POST','/storage/v1/object/brain-review-private/'+remote,raw,'image/png',{'x-upsert':'true'})
        if i%100==0 or i==len(m['images']): print(f'图像 {i}/{len(m["images"])}',flush=True)
    for start in range(0,len(rows),100):
        request('POST',rest('questions'),rows[start:start+100],extra={'Prefer':'resolution=ignore-duplicates'})
    verified=[]
    for offset in range(0,len(rows)+500,500):
        page=request('GET',rest('questions',f'?dataset_id=eq.{did}&order=review_id&limit=500&offset={offset}'))
        verified.extend(page)
        if len(page)<500: break
    if sorted(verified,key=lambda q:q['question_id'])!=sorted(rows,key=lambda q:q['question_id']):
        raise SystemExit('导入后逐条核对未通过；请检查已有数据，不要启动医生质检。')
    print(f'导入完成：{len(rows)} 道题，{len(m["images"])} 张图。原始文件未修改。')

def create_user(a):
    # Reserve owner-only output before creating the remote account.
    a.credentials.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(a.credentials,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    password=secrets.token_urlsafe(18)
    try:
        user=request('POST','/auth/v1/admin/users',{'email':a.email,'password':password,'email_confirm':True})
        uid=user['id']
        with os.fdopen(fd,'w') as f:
            json.dump({'id':uid,'email':a.email,'initial_password':password,'display_name':a.name},f,ensure_ascii=False,indent=2)
        request('POST',rest('profiles'),{'id':uid,'display_name':a.name,'role':a.role})
        request('POST',rest('assignments'),{'doctor_id':uid,'dataset_id':a.dataset,'task_codes':a.tasks.split(',')})
        print(f'账号已创建；初始凭据写入 {a.credentials}（0600）。请通过约定渠道单独交付，首次登录后修改密码。')
    except BaseException:
        # If remote provisioning partially succeeded, credentials file lets the admin recover.
        print('如账号已创建但分配失败，可在 Supabase 后台核对 profiles / assignments；不要重复创建。')
        raise

def assign(a):
    request('POST',rest('assignments'),{'doctor_id':a.user,'dataset_id':a.dataset,'task_codes':a.tasks.split(',')},extra={'Prefer':'resolution=merge-duplicates'})
    print('任务分配已保存。')

def reset_password(a):
    password=getpass.getpass('新密码（不显示）：')
    if len(password)<12:raise SystemExit('密码至少 12 位')
    request('PUT','/auth/v1/admin/users/'+a.user,{'password':password})
    print('密码已更新。')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    imp=sub.add_parser('import');imp.add_argument('--bundle',type=Path,default=Path('.local/import'));imp.set_defaults(func=import_data)
    user=sub.add_parser('create-user');user.add_argument('--email',required=True);user.add_argument('--name',required=True);user.add_argument('--role',choices=['doctor','admin'],default='doctor');user.add_argument('--credentials',type=Path,required=True);user.set_defaults(func=create_user)
    task=sub.add_parser('assign');task.add_argument('--user',required=True);task.set_defaults(func=assign)
    for parser in [user,task]:
        parser.add_argument('--dataset',default='brain-mri-external866-v8');parser.add_argument('--tasks',default='IMI,ASI,AFU,AS,LL,LFD')
    reset=sub.add_parser('reset-password');reset.add_argument('--user',required=True);reset.set_defaults(func=reset_password)
    args=p.parse_args()
    if hasattr(args,'tasks') and not set(args.tasks.split(',')) <= {'IMI','ASI','AFU','AS','LL','LFD'}:p.error('未知任务代码')
    args.func(args)
