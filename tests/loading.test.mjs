import test from 'node:test';
import assert from 'node:assert/strict';
import {allRows,ImageCache} from '../src/loading.js';

const tick=()=>new Promise(resolve=>setTimeout(resolve,0));
function pending(){let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};}

test('counted pagination fetches all authorized rows in order with bounded concurrency, no empty tail request',async()=>{
  for(const count of [0,31,854,866,1732,2000,4100]){
    let running=0,peak=0,requests=0;
    const rows=await allRows(options=>({range:async(from,to)=>{
      running++;peak=Math.max(peak,running);requests++;
      await new Promise(r=>setTimeout(r,from===500?4:1));running--;
      return {data:Array.from({length:Math.max(0,Math.min(to+1,count)-from)},(_,i)=>from+i),count:options?.count?count:null,error:null};
    }}));
    assert.deepEqual(rows,Array.from({length:count},(_,i)=>i));
    assert.equal(requests,Math.max(1,Math.ceil(count/500)));assert.ok(peak<=3);
    if(count===2000)assert.equal(peak,3);
  }
});
test('pagination rejects a failed page rather than presenting an incomplete dataset',async()=>{
  await assert.rejects(()=>allRows(options=>({range:async(from)=>from===1000?{error:new Error('network failure')}:{data:Array.from({length:500},(_,i)=>from+i),count:options?.count?2000:null}})),/network failure/);
});
test('prefetch deduplicates shared images and reserves capacity for the visible image',async()=>{
  const gates=new Map(),started=[],revoked=[];
  const cache=new ImageCache(q=>{started.push(q.image_path);const gate=pending();gates.set(q.image_path,gate);return gate.promise;},{revoke:u=>revoked.push(u)});
  const a=cache.get({image_path:'a'},{prefetch:true}),b=cache.get({image_path:'b'},{prefetch:true}),c=cache.get({image_path:'c'},{prefetch:true});
  await tick();assert.deepEqual(started,['a','b']);
  const visible=cache.get({image_path:'c'});assert.equal(visible,c);
  await tick();assert.deepEqual(started,['a','b','c']);
  gates.get('c').resolve('blob:c');assert.equal(await visible,'blob:c');
  gates.get('a').resolve('blob:a');gates.get('b').resolve('blob:b');await Promise.all([a,b]);
  assert.equal(await cache.get({image_path:'a'}),'blob:a');assert.equal(started.length,3);
  cache.clear();assert.deepEqual(new Set(revoked),new Set(['blob:a','blob:b','blob:c']));
});
test('logout clears cached and queued data; a late response cannot enter a new session',async()=>{
  const gates=[],revoked=[];
  const cache=new ImageCache(()=>{const gate=pending();gates.push(gate);return gate.promise;},{revoke:u=>revoked.push(u)});
  const old=[cache.get({image_path:'a'},{prefetch:true}),cache.get({image_path:'b'},{prefetch:true}),cache.get({image_path:'c'},{prefetch:true})];
  const settled=Promise.allSettled(old);await tick();assert.equal(gates.length,2);
  cache.clear();gates[0].resolve('blob:old-a');gates[1].resolve('blob:old-b');
  assert.ok((await settled).every(r=>r.status==='rejected'));assert.equal(cache.entries.size,0);
  assert.deepEqual(revoked,['blob:old-a','blob:old-b']);
  const fresh=cache.get({image_path:'a'});await tick();gates[2].resolve('blob:new-a');assert.equal(await fresh,'blob:new-a');
});
test('LRU eviction keeps the active image alive, and a failed preload can be retried',async()=>{
  const revoked=[];let fail=true;
  const cache=new ImageCache(async q=>{if(q.image_path==='bad'&&fail){fail=false;throw new Error('temporary failure');}return 'blob:'+q.image_path;},{limit:2,revoke:u=>revoked.push(u)});
  cache.setActive('a');await cache.get({image_path:'a'});await cache.get({image_path:'b'});await cache.get({image_path:'c'});
  assert.ok(cache.entries.has('a'));assert.deepEqual(revoked,['blob:b']);
  await assert.rejects(()=>cache.get({image_path:'bad'},{prefetch:true}),/temporary failure/);
  assert.equal(await cache.get({image_path:'bad'}),'blob:bad');
});
