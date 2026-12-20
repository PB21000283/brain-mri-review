// Temporary, expiring server-side provisioning bridge. Deactivate after acceptance.
// Service keys stay inside Supabase. Only a SHA256 of the one-time setup token is embedded.
import { createClient } from 'npm:@supabase/supabase-js@2.120.0';
const TOKEN_HASH = '__TOKEN_HASH__';
const EXPIRES_AT = '__EXPIRES_AT__';
const DATASET = '__DATASET__';
const SOURCE_HASH = '__SOURCE_HASH__';
const QUESTION_COUNT = __QUESTION_COUNT__;
const ROW_HASHES:Record<string,string> = __ROW_HASHES__;
const IMAGE_PATHS = new Set<string>(__IMAGE_PATHS__);
const secretKeys = JSON.parse(Deno.env.get('SUPABASE_SECRET_KEYS') || '{}');
const secret = secretKeys.default || Deno.env.get('SUPABASE_SERVICE_ROLE_KEY');
const client = createClient(Deno.env.get('SUPABASE_URL')!, secret!, {auth:{persistSession:false,autoRefreshToken:false}});
const json=(data:unknown,status=200)=>Response.json(data,{status,headers:{'Cache-Control':'no-store'}});
const sha=async(data:ArrayBuffer)=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data))).map(x=>x.toString(16).padStart(2,'0')).join('');
const must=(error:any)=>{if(error)throw new Error(error.message||'Backend operation failed');};

Deno.serve(async req=>{
  if(Date.now()>Date.parse(EXPIRES_AT))return json({error:'Setup expired'},410);
  if(req.method!=='POST')return json({error:'Method not allowed'},405);
  const token=req.headers.get('x-setup-token')||'';
  if(token.length!==64 || await sha(new TextEncoder().encode(token).buffer)!==TOKEN_HASH)return json({error:'Unauthorized'},401);
  try{
    const url=new URL(req.url);
    if(url.searchParams.get('action')==='image'){
      const path=url.searchParams.get('path')||'';
      if(!new RegExp(`^${DATASET}/[a-f0-9]{64}\\.png$`).test(path))return json({error:'Invalid path'},400);
      if(!IMAGE_PATHS.has(path))return json({error:'Image outside frozen manifest'},400);
      const buffer=await req.arrayBuffer();
      if(buffer.byteLength>10*1024*1024)return json({error:'Too large'},413);
      const magic=Array.from(new Uint8Array(buffer.slice(0,8))).join(',');
      if(magic!=='137,80,78,71,13,10,26,10'||await sha(buffer)!==path.split('/')[1].slice(0,-4))return json({error:'Image checksum mismatch'},400);
      const {error}=await client.storage.from('brain-review-private').upload(path,buffer,{contentType:'image/png',upsert:false});
      if(error && !['409','Duplicate'].includes(String(error.statusCode)) && !/already exists/i.test(error.message))throw error;
      return json({ok:true,path});
    }
    const body=await req.json();
    if(body.action==='ping')return json({ok:true,server_key_present:!!secret});
    if(body.action==='dataset'){
      const row=body.dataset;
      if(row.id!==DATASET||row.source_sha256!==SOURCE_HASH||row.question_count!==QUESTION_COUNT)return json({error:'Unexpected dataset'},400);
      const {data,error}=await client.from('datasets').select('source_sha256').eq('id',DATASET).maybeSingle();must(error);
      if(data && data.source_sha256!==SOURCE_HASH)return json({error:'Dataset version conflict'},409);
      const result=await client.from('datasets').upsert(row,{onConflict:'id',ignoreDuplicates:true});must(result.error);
      return json({ok:true});
    }
    if(body.action==='questions'){
      if(!Array.isArray(body.rows)||body.rows.length>100)return json({error:'Invalid batch'},400);
      for(const q of body.rows){
        if(await sha(new TextEncoder().encode(JSON.stringify(q)).buffer)!==ROW_HASHES[q.question_id])return json({error:'Question outside frozen manifest'},400);
        if(q.dataset_id!==DATASET||!/^__REVIEW_PREFIX__-\d{4}$/.test(q.review_id)||!['IMI','ASI','AFU','AS','LL','LFD'].includes(q.task_code)||!q.image_path.startsWith(DATASET+'/'))return json({error:'Invalid question'},400);
        if(Object.keys(q.content).some(k=>!['question_en','question_zh','options_en','options_zh','answer','plane','directions','source_index'].includes(k)))return json({error:'Unexpected display field'},400);
      }
      const {error}=await client.from('questions').upsert(body.rows,{onConflict:'dataset_id,question_id',ignoreDuplicates:true});must(error);
      return json({ok:true,count:body.rows.length});
    }
    return json({error:'Unsupported operation'},400);
  }catch(error){return json({error:String((error as Error).message||'Operation failed')},400);}
});
