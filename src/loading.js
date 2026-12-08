// Stable, RLS-filtered pagination. Only the first request asks for a total count.
export async function allRows(makeQuery) {
  const first=await makeQuery({count:'exact'}).range(0,499);
  if(first.error)throw first.error;
  const rows=[...first.data];
  if(!rows.length)return rows;
  if(Number.isInteger(first.count)){
    const size=Math.min(500,rows.length);
    for(let offset=size;offset<first.count;offset+=size*3){
      const pages=await Promise.all(Array.from({length:Math.min(3,Math.ceil((first.count-offset)/size))},(_,i)=>makeQuery().range(offset+i*size,offset+(i+1)*size-1)));
      for(const page of pages){if(page.error)throw page.error;rows.push(...page.data);}
    }
    return rows;
  }
  // Compatibility with servers that omit Content-Range/count.
  if(rows.length<500)return rows;
  for(let offset=500;;offset+=500){
    const {data,error}=await makeQuery().range(offset,offset+499);
    if(error)throw error;
    rows.push(...data);if(data.length<500)return rows;
  }
}

// In-memory private-image cache: deduplicate requests, prioritize the current
// image, reserve a request slot for it, and discard all data on logout.
export class ImageCache {
  constructor(load,{limit=18,revoke=url=>{if(url.startsWith('blob:'))URL.revokeObjectURL(url);}}={}){
    this.load=load;this.limit=limit;this.revoke=revoke;this.entries=new Map();this.queue=[];this.running=0;this.generation=0;this.active=null;
  }
  setActive(path){this.active=path;}
  get(question,{prefetch=false}={}){
    const key=question.image_path;
    let entry=this.entries.get(key);
    if(entry){
      this.entries.delete(key);this.entries.set(key,entry);
      if(!prefetch&&!entry.started){entry.urgent=true;this.queue=this.queue.filter(e=>e!==entry);this.queue.unshift(entry);this.drain();}
      return entry.promise;
    }
    entry={key,question,urgent:!prefetch,generation:this.generation,started:false,url:null};
    entry.promise=new Promise((resolve,reject)=>Object.assign(entry,{resolve,reject}));
    this.entries.set(key,entry);
    if(prefetch)this.queue.push(entry);else this.queue.unshift(entry);
    this.drain();return entry.promise;
  }
  drain(){
    while(this.queue.length&&this.running<3){
      const index=this.queue.findIndex(e=>e.urgent||this.running<2);
      if(index<0)return;
      const [entry]=this.queue.splice(index,1);entry.started=true;this.running++;
      Promise.resolve().then(()=>this.load(entry.question)).then(url=>{
        if(entry.generation!==this.generation){this.revoke(url);throw new Error('Image session ended');}
        entry.url=url;this.trim();entry.resolve(url);
      }).catch(error=>{if(this.entries.get(entry.key)===entry)this.entries.delete(entry.key);entry.reject(error);})
        .finally(()=>{this.running--;this.drain();});
    }
  }
  trim(){
    for(const [key,entry]of this.entries){
      if(this.entries.size<=this.limit)break;
      if(entry.url&&key!==this.active){this.entries.delete(key);this.revoke(entry.url);}
    }
  }
  clear(){
    this.generation++;this.active=null;
    for(const entry of this.entries.values())if(entry.url)this.revoke(entry.url);
    for(const entry of this.queue)entry.reject(new Error('Image session ended'));
    this.queue=[];this.entries.clear();
  }
}
