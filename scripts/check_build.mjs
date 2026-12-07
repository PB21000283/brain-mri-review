// Build guard checks use synthetic credentials only; no remote requests.
import {readFile,writeFile,mkdir,stat} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import assert from 'node:assert/strict';
await mkdir('.local/build-check',{recursive:true});
const cases=[
  {name:'secret-key-rejected',config:{demo:false,supabaseUrl:'https://example.supabase.co',supabasePublishableKey:'sb_secret_SYNTHETIC'},ok:false},
  {name:'service-role-jwt-rejected',config:{demo:false,supabaseUrl:'https://example.supabase.co',supabasePublishableKey:'e30.'+Buffer.from(JSON.stringify({role:'service_role'})).toString('base64url')+'.signature'},ok:false},
  {name:'missing-key-rejected',config:{demo:false,supabaseUrl:'https://example.supabase.co',supabasePublishableKey:''},ok:false},
  {name:'production-no-demo-data',config:{demo:false,supabaseUrl:'https://example.supabase.co',supabasePublishableKey:'sb_publishable_SYNTHETIC',datasetId:'brain-mri-2000-v3'},ok:true},
  {name:'default-demo-build',config:JSON.parse(await readFile('config.example.json','utf8')),ok:true},
];
const results=[];
for(const item of cases){
  const path='.local/build-check/config.json';await writeFile(path,JSON.stringify(item.config));
  const env={...process.env,PORTAL_CONFIG:path};delete env.PORTAL_SUPABASE_URL;delete env.PORTAL_SUPABASE_PUBLISHABLE_KEY;
  const result=spawnSync(process.execPath,['scripts/build.mjs'],{env,encoding:'utf8'});
  assert.equal(result.status===0,item.ok,item.name);
  if(item.name==='production-no-demo-data'){
    for(const name of ['demo','local-data','.local'])await assert.rejects(()=>stat('dist/'+name));
    assert.ok((await readFile('dist/index.html','utf8')).includes('./app.js'));
  }
  results.push({name:item.name,passed:true});
}
await mkdir('audit',{recursive:true});
await writeFile('audit/build_check.json',JSON.stringify({status:'passed',checks:results,live_backend_tested:false},null,2));
console.log(JSON.stringify(results,null,2));
