import { createClient } from 'npm:@supabase/supabase-js@2.120.0';
const URL = Deno.env.get('SUPABASE_URL')!;
const keys=JSON.parse(Deno.env.get('SUPABASE_SECRET_KEYS')||'{}');
const client=createClient(URL,keys.default||Deno.env.get('SUPABASE_SERVICE_ROLE_KEY')!,{auth:{persistSession:false,autoRefreshToken:false}});
const ORIGIN='https://pb21000283.github.io';
const TASKS=['IMI','ASI','AFU','AS','LL','LFD'];
const DATASET='brain-mri-external866-v8';
const headers={'Access-Control-Allow-Origin':ORIGIN,'Access-Control-Allow-Headers':'authorization,apikey,content-type,x-client-info','Access-Control-Allow-Methods':'POST,OPTIONS','Cache-Control':'no-store','Vary':'Origin'};
const reply=(data:unknown,status=200)=>Response.json(data,{status,headers});
Deno.serve(async req=>{
  if(req.method==='OPTIONS')return new Response('ok',{headers});
  if(req.method!=='POST')return reply({error:'Method not allowed'},405);
  const token=req.headers.get('Authorization')?.replace(/^Bearer\s+/i,'');
  if(!token)return reply({error:'请先登录'},401);
  const {data:user,error:authError}=await client.auth.getUser(token);
  if(authError||!user.user)return reply({error:'登录已失效'},401);
  const {data:profile,error:profileError}=await client.from('profiles').select('role,active').eq('id',user.user.id).single();
  if(profileError||!profile?.active||profile.role!=='admin')return reply({error:'仅管理员可开通账号'},403);
  try{
    const body=await req.json();
    if(body.action!=='create_doctor')return reply({error:'不支持的操作'},400);
    const login=String(body.login||'').trim().toLowerCase(),name=String(body.name||'').trim();
    const tasks=body.tasks||TASKS;
    if(!/^[a-z][a-z0-9_-]{2,31}$/.test(login)||login==='admin'||login.startsWith('qatest'))return reply({error:'账号需为 3–32 位小写字母、数字、下划线或连字符'},400);
    if(!name||name.length>100||!Array.isArray(tasks)||!tasks.length||tasks.some(t=>!TASKS.includes(t)))return reply({error:'姓名或任务分配无效'},400);
    const password=btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(18)))).replace(/\+/g,'-').replace(/\//g,'_');
    const email=login+'@brain-review.invalid';
    const created=await client.auth.admin.createUser({email,password,email_confirm:true});
    if(created.error)return reply({error:created.error.code==='email_exists'?'此账号已存在':created.error.message},400);
    const id=created.data.user.id;
    const p=await client.from('profiles').insert({id,display_name:name,role:'doctor',active:true});
    if(p.error){await client.auth.admin.deleteUser(id);return reply({error:'账号初始化失败，请重试'},500);}
    const assigned=await client.from('assignments').insert({doctor_id:id,dataset_id:DATASET,task_codes:[...new Set(tasks)]});
    if(assigned.error){
      await client.from('profiles').delete().eq('id',id);await client.auth.admin.deleteUser(id);
      return reply({error:'任务分配失败，请重试'},500);
    }
    return reply({id,login,name,initial_password:password,tasks,notice:'请单独交付给该医生，首次登录后修改密码。此页面关闭后不再显示初始密码。'});
  }catch{return reply({error:'请求格式无效'},400);}
});
