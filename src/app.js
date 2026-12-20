import { TASKS,FIELDS,emptyPayload,validate,escapeHTML as h,filterQuestions,exportCSV,statusOf,assessmentCounts,dualReview,dualReviewCSV } from './core.js';
import { Backend,DemoBackend } from './api.js';
import { ImageCache } from './loading.js';
const $=id=>document.getElementById(id);
const state={questions:[],reviews:{},filtered:[],current:null,dirty:false,busy:false,filters:{task:'',status:'',search:''},imageToken:0,questionById:new Map(),listButtons:new Map(),listKey:null,sidebarSignature:null,highlighted:null,reviewVersion:0,loadToken:0,zoom:100,overview:null};
let api,config,toastTimer,imageCache;
const statusLabels={todo:'待评价',draft:'草稿',submitted:'已提交'};
function toast(message){$('toast').textContent=message;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,4500);}
function errorText(error){
  const message=String(error?.message||'操作失败');
  if(message.includes('QUESTION_NOT_ASSIGNED'))return '此题不在当前账号的任务中，评价未保存。请刷新页面查看最新分配。';
  if(message.includes('REVIEW_CONFLICT'))return '此题已在其他窗口更新。当前填写内容仍保留，请记下当前选择，再刷新页面核对最新版本。';
  if(/Invalid login credentials/i.test(message))return '账号或密码不正确。';
  if(/fetch|network|timeout/i.test(message))return '连接失败，内容尚未保存。请检查网络后重试。';
  return message;
}
function current(){return state.questionById.get(state.current);}
function canLeave(){return !state.busy && (!state.dirty || window.confirm('此题有尚未保存的评价。离开将丢弃这些修改，是否继续？'));}
function payload(){const p=emptyPayload();for(const [key]of FIELDS)p[key]=$('review-form').querySelector(`input[name="${key}"]:checked`)?.value||'';return p;}
function savedText(){const r=state.reviews[state.current];return r?`${api.demo?'本地演示已保存':'服务器已保存'} · ${new Date(r.updated_at).toLocaleString('zh-CN')} · 第 ${r.revision} 版`:'尚未保存评价';}
function setDirty(value){state.dirty=value;$('save-state').textContent=value?'有未保存的修改，请保存草稿或提交':savedText();$('save-state').classList.toggle('dirty',value);}
function download(name,content,type){const url=URL.createObjectURL(new Blob([content],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
function enriched(rows,profiles=[state.profile]){return rows.map(r=>{const q=state.questionById.get(r.question_id);return {...r,review_id:q?.review_id,source_index:q?.source_index,task_code:q?.task_code,doctor_name:profiles.find(p=>p.id===r.doctor_id)?.display_name};});}
function filename(type){return `${api.demo?'DEMO-':''}${config.datasetId}-reviews-${new Date().toISOString().slice(0,10)}.${type}`;}
function exportRows(rows,type,profiles){const data=enriched(rows,profiles);download(filename(type),type==='csv'?exportCSV(data):JSON.stringify({demo:api.demo,dataset_id:config.datasetId,exported_at:new Date().toISOString(),records:data},null,2),type==='csv'?'text/csv;charset=utf-8':'application/json');}
function renderSidebar(){
  const signature=JSON.stringify([state.reviewVersion,state.questions.length,state.filters]);
  if(signature!==state.sidebarSignature){
    const reviews=state.questions.map(q=>state.reviews[q.question_id]);
    const submitted=reviews.filter(r=>r?.status==='submitted').length,draft=reviews.filter(r=>r?.status==='draft').length;
    $('completed-count').textContent=submitted;$('total-count').textContent=` / ${state.questions.length} 题`;
    $('progress-fill').style.width=`${state.questions.length?submitted/state.questions.length*100:0}%`;
    $('progress-label').textContent=`已提交 ${submitted} · 草稿 ${draft} · 待评 ${state.questions.length-submitted-draft}`;
    $('task-nav').innerHTML=[['','全部任务'],...Object.entries(TASKS).map(([k,v])=>[k,v[0]])].map(([key,label])=>`<button type="button" data-task="${key}" class="${state.filters.task===key?'active':''}" aria-pressed="${state.filters.task===key}"><span>${label}</span><small>${state.questions.filter(q=>!key||q.task_code===key).length}</small></button>`).join('');
    state.filtered=filterQuestions(state.questions,state.reviews,state.filters);
    $('filtered-count').textContent=`${state.filtered.length} 题`;
    const listKey=JSON.stringify(state.filtered.map(q=>q.question_id));
    if(listKey!==state.listKey){
      $('question-list').innerHTML=state.filtered.map(q=>`<button type="button" data-id="${h(q.question_id)}"><span>${h(q.review_id)}</span><i class="status-dot ${statusOf(state.reviews[q.question_id])}"></i></button>`).join('');
      state.listButtons=new Map([...$('question-list').children].map(button=>[button.dataset.id,button]));
      state.listKey=listKey;state.highlighted=null;
      for(const q of state.filtered)updateListButton(q.question_id);
    }
    state.sidebarSignature=signature;
  }
  if(state.highlighted!==state.current){
    const previous=state.highlighted;state.highlighted=state.current;
    updateListButton(previous);updateListButton(state.current);
  }
  const index=state.filtered.findIndex(q=>q.question_id===state.current);
  $('position-label').textContent=index>=0?`当前筛选 ${index+1} / ${state.filtered.length}`:'当前题已不在筛选结果中';
  $('prev-question').disabled=index<=0||state.busy;$('next-question').disabled=!state.filtered.length||index===state.filtered.length-1||state.busy;
}
function updateListButton(id){
  const button=state.listButtons.get(id),q=state.questionById.get(id);if(!button||!q)return;
  const status=statusOf(state.reviews[id]),active=id===state.current;
  button.classList.toggle('active',active);button.setAttribute('aria-current',String(active));
  button.setAttribute('aria-label',`${q.review_id} ${statusLabels[status]}`);button.querySelector('i').className=`status-dot ${status}`;
}

function applyImageTransform(){const img=$('question-image');img.style.width=`${state.zoom}%`;img.style.height=`${state.zoom}%`;img.style.filter=`brightness(${$('brightness').value}%)`;$('zoom-label').textContent=`${state.zoom}%`;}
async function renderImage(q){
  const token=++state.imageToken;imageCache.setActive(q.image_path);
  $('image-loading').hidden=false;$('image-retry').hidden=true;
  $('question-image').hidden=true;$('question-image').removeAttribute('src');$('image-message').hidden=false;$('image-message').textContent='正在加载题图…';$('image-expand').disabled=true;
  try{
    const url=await imageCache.get(q);if(token!==state.imageToken)return;
    const img=$('question-image');img.src=url;await img.decode();if(token!==state.imageToken)return;
    img.hidden=false;$('image-loading').hidden=true;$('image-message').hidden=true;$('image-expand').disabled=false;
    const index=state.filtered.findIndex(item=>item.question_id===q.question_id);
    // Prefetch only nearby questions while the doctor reads the current one.
    for(const next of state.filtered.slice(index+1,index+4))imageCache.get(next,{prefetch:true}).catch(()=>{});
  }catch(e){if(token===state.imageToken){$('image-message').textContent='题图加载失败，请检查网络后重试。';$('image-message').hidden=false;$('image-retry').hidden=false;}}
}

function showQuestion(id){
  state.current=id;setDirty(false);$('form-error').textContent='';renderSidebar();const q=current();
  $('empty-state').hidden=!!q;$('question-workspace').hidden=!q;if(!q)return;
  try{localStorage.setItem(`brain-review:last:${config.datasetId}:${state.user.id}`,id);}catch{/* Optional position memory; does not affect saving. */}
  $('question-number').textContent=q.review_id;$('question-task').textContent=TASKS[q.task_code]?.[0]||q.task_code;
  $('source-index').textContent=q.source_index?'原序号 '+q.source_index:'';
  $('question-content').scrollTop=0;
  const list=$('question-list'), button=state.listButtons.get(id);
  if(button && list.clientHeight){
    const y=button.getBoundingClientRect().top-list.getBoundingClientRect().top;
    if(y<0 || y+button.offsetHeight>list.clientHeight)list.scrollTop+=y-list.clientHeight/2;
  }
  const status=statusOf(state.reviews[id]);$('question-status').textContent=statusLabels[status];$('question-status').className=`pill ${status}`;
  $('plane-label').textContent=({axial:'轴位 · Axial',coronal:'冠状位 · Coronal',sagittal:'矢状位 · Sagittal'}[q.plane]||q.plane||'');
  $('question-content').innerHTML=['zh','en'].map(lang=>`<div class="language-block" lang="${lang==='zh'?'zh-CN':'en'}"><div class="language-label">${lang==='en'?'ENGLISH':'简体中文'}</div><p class="question-text">${h(q[`question_${lang}`])}</p><ol class="question-options">${Object.entries(q[`options_${lang}`]).map(([key,text])=>`<li class="${key===q.answer?'reference':''}"><span class="option-letter">${h(key)}</span><span>${h(text)}</span>${key===q.answer?`<span class="answer-tag">${lang==='en'?'Reference':'参考答案'}</span>`:''}</li>`).join('')}</ol></div>`).join('');
  $('rating-fields').innerHTML=FIELDS.map(([key,label,options])=>`<fieldset class="rating-field"><legend>${h(label)}</legend><div class="rating-options">${options.map(([v,t])=>`<label><input type="radio" name="${key}" value="${v}"><span>${t}</span></label>`).join('')}</div></fieldset>`).join('');
  const p={...emptyPayload(),...state.reviews[id]?.payload};
  for(const [key]of FIELDS){const input=[...$('review-form').querySelectorAll(`input[name="${key}"]`)].find(i=>i.value===p[key]);if(input)input.checked=true;}
  setDirty(false);state.zoom=100;$('brightness').value=100;applyImageTransform();renderImage(q);
}
function changeFilter(){if(!state.filtered.some(q=>q.question_id===state.current)){showQuestion(state.filtered[0]?.question_id||null);}else renderSidebar();}
function advance(id){
  showQuestion(id);
  if($('question-workspace').getBoundingClientRect().top<0)$('question-workspace').scrollIntoView({block:'start'});
}
function navigate(step){if(!canLeave())return;const index=state.filtered.findIndex(q=>q.question_id===state.current);const next=state.filtered[index+step]||(!state.current?state.filtered[0]:null);if(next)advance(next.question_id);}
async function save(status){
  if(state.busy||!current())return;
  const p=payload(),q=current(),error=validate(p,q,status);$('form-error').textContent=error||'';if(error){$('form-error').scrollIntoView({block:'center',behavior:'smooth'});return;}
  const index=state.filtered.findIndex(item=>item.question_id===q.question_id);const nextId=state.filtered[index+1]?.question_id;
  state.busy=true;for(const e of $('review-form').elements)e.disabled=true;$('save-state').textContent='正在保存…';
  try{
    const record=await api.save(q,p,status,state.reviews[q.question_id]?.revision||0);state.reviews[q.question_id]=record;state.reviewVersion++;updateListButton(q.question_id);setDirty(false);renderSidebar();
    $('question-status').textContent=statusLabels[status];$('question-status').className=`pill ${status}`;
    toast(status==='submitted'?'评价已提交':'草稿已保存');
    if(status==='submitted'&&nextId)advance(nextId);
    else if(status==='submitted'&&!state.filtered.some(q=>q.question_id===state.current)&&state.filtered.length)advance(state.filtered[0].question_id);
    else if(status==='submitted')toast('评价已提交，已到当前列表末尾');
  }catch(e){$('form-error').textContent=errorText(e);setDirty(true);}
  finally{state.busy=false;for(const e of $('review-form').elements)e.disabled=false;renderSidebar();}
}
async function enter(user){
  const loadToken=++state.loadToken;
  const {profile,questions,reviews}=await api.load(user);if(loadToken!==state.loadToken)return;
  imageCache.clear();++state.imageToken;state.sidebarSignature=null;state.listKey=null;state.questionById=new Map(questions.map(q=>[q.question_id,q]));
  state.user=user;state.profile=profile;state.questions=questions;state.reviews=Object.fromEntries(reviews.map(r=>[r.question_id,r]));
  $('login-screen').hidden=true;$('workspace').hidden=false;$('admin-screen').hidden=true;$('doctor-name').textContent=profile.display_name;
  $('logout').hidden=false;$('password-btn').hidden=api.demo;$('create-doctor').hidden=api.demo||profile.role!=='admin';$('admin-btn').hidden=profile.role!=='admin';$('demo-notice').hidden=!api.demo;
  const external=!api.demo && config.datasetId==='brain-mri-external866-v8';
  const scoped=external && profile.role==='doctor' && questions.length<866;
  $('dataset-label').textContent=scoped ? '我的 '+questions.length+' 题 · 全库 866 题' : (external?'外部 866 题':config.datasetId);
  $('search').placeholder=scoped?'查找已分配的题号或关键词':'输入题号 15、原16 或关键词';
  $('admin-dataset').textContent=$('dataset-label').textContent;
  let last;try{last=localStorage.getItem(`brain-review:last:${config.datasetId}:${user.id}`);}catch{}
  const first=questions.find(q=>q.question_id===last)||questions.find(q=>state.reviews[q.question_id]?.status!=='submitted')||questions[0];showQuestion(first?.question_id||null);
}
function clearSession(){
  ++state.loadToken;++state.imageToken;imageCache.clear();state.questionById.clear();state.listButtons.clear();state.listKey=null;state.sidebarSignature=null;state.highlighted=null;
  state.questions=[];state.reviews={};state.current=null;state.dirty=false;state.overview=null;state.filters={task:'',status:'',search:''};$('search').value='';$('status-filter').value='';
  $('workspace').hidden=true;$('admin-screen').hidden=true;$('login-screen').hidden=false;$('doctor-name').textContent='';
  $('password').value='';$('question-content').replaceChildren();$('rating-fields').replaceChildren();$('question-image').removeAttribute('src');$('large-image').removeAttribute('src');$('image-dialog').close();
  $('question-list').replaceChildren();$('admin-content').replaceChildren();$('password-form').reset();$('password-dialog').close();$('create-doctor-form').reset();$('doctor-credentials').textContent='';$('create-doctor-dialog').close();state.user=null;state.profile=null;
  for(const id of ['logout','admin-btn','password-btn'])$(id).hidden=true;
}
function showDualReview(overview){
  const pair=dualReview(state.questions,overview);
  if(!pair)return;
  const {none,single,agree,differ}=pair.counts;
  const stats=[[agree+differ,'已完成双审'],[single,'仅一人提交'],[none,'均未提交'],[differ,'双审中判断不同']];
  const panel=document.createElement('section');
  panel.id='dual-summary';
  panel.innerHTML=`<div class="section-head"><h2>双重质检 · 共 ${pair.rows.length} 题</h2><button class="secondary" id="dual-csv">导出双审对照 CSV</button></div>
    <div class="stat-grid">${stats.map(([v,l])=>`<div class="stat-box"><strong>${v}</strong><span>${l}</span></div>`).join('')}</div>
    <p>${pair.doctors.map(d=>h(d.display_name)).join(' 和 ')} 均提交后才计入双审。判断一致 ${agree} 题，判断不同 ${differ} 题。草稿不计入，无法确定也算一次判断。</p>`;
  panel.querySelector('button').addEventListener('click',()=>download(filename('csv').replace('-reviews-','-dual-'),dualReviewCSV(pair),'text/csv;charset=utf-8'));
  $('admin-content').prepend(panel);
}
async function showAdmin(){
  const userId=state.user?.id;
  $('admin-btn').disabled=true;
  try{
    const overview=await api.overview();if(!userId||state.user?.id!==userId)return;state.overview=overview;$('workspace').hidden=true;$('admin-screen').hidden=false;
    const rows=overview.reviews,submitted=rows.filter(r=>r.status==='submitted'),unique=new Set(submitted.map(r=>r.question_id));
    const counts=assessmentCounts(rows);
    $('admin-content').innerHTML=`<div class="stat-grid">${[[rows.length,'已保存评价（含草稿）'],[submitted.length,'已提交评价'],[unique.size,'已覆盖题目'],[counts.incorrect,'参考答案判为错误']].map(([v,l])=>`<div class="stat-box"><strong>${v}</strong><span>${l}</span></div>`).join('')}</div><div class="table-wrap"><table><thead><tr><th>医生</th><th>已提交</th><th>草稿</th><th>正确</th><th>错误</th><th>无法确定</th></tr></thead><tbody>${overview.profiles.map(p=>{const mine=rows.filter(r=>r.doctor_id===p.id),done=mine.filter(r=>r.status==='submitted');return `<tr><td>${h(p.display_name)}</td><td>${done.length}</td><td>${mine.length-done.length}</td>${['correct','incorrect','uncertain'].map(v=>`<td>${assessmentCounts(mine)[v]}</td>`).join('')}</tr>`;}).join('')}</tbody></table></div><p class="subtle">“已提交评价”按医生 × 题目计数；“已覆盖题目”按独立题目去重。此处是医生质检记录，不是模型实验指标。</p>`;
    if(!api.demo && state.profile.role==='admin')showDualReview(overview);
  }catch(e){toast(errorText(e));}finally{$('admin-btn').disabled=false;}
}
$('login-form').addEventListener('submit',async e=>{e.preventDefault();$('login-error').textContent='';$('login-submit').disabled=true;try{$('login-submit').textContent='正在登录…';const user=await api.login($('email').value.trim(),$('password').value);$('login-submit').textContent='正在加载题目…';await enter(user);$('password').value='';}catch(error){$('login-error').textContent=errorText(error);}finally{$('login-submit').disabled=false;$('login-submit').textContent='登录工作台 →';}});
$('demo-enter').addEventListener('click',async()=>{try{await enter(await api.login());}catch(e){$('login-error').textContent=errorText(e);}});
$('logout').addEventListener('click',async()=>{if(!canLeave())return;try{await api.logout();clearSession();}catch(e){toast(errorText(e));}});
$('task-nav').addEventListener('click',e=>{const b=e.target.closest('button[data-task]');if(!b||!canLeave())return;state.filters.task=b.dataset.task;renderSidebar();changeFilter();});
$('question-list').addEventListener('click',e=>{const b=e.target.closest('button[data-id]');if(b&&canLeave())showQuestion(b.dataset.id);});
$('status-filter').addEventListener('change',()=>{if(!canLeave()){$('status-filter').value=state.filters.status;return;}state.filters.status=$('status-filter').value;renderSidebar();changeFilter();});
let searchTimer;$('search').addEventListener('input',()=>{clearTimeout(searchTimer);searchTimer=setTimeout(()=>{if(!canLeave()){$('search').value=state.filters.search;return;}state.filters.search=$('search').value;renderSidebar();changeFilter();},150);});
$('reset-filters').addEventListener('click',()=>{state.filters={task:'',status:'',search:''};$('search').value='';$('status-filter').value='';renderSidebar();changeFilter();});
$('review-form').addEventListener('input',()=>setDirty(true));$('review-form').addEventListener('change',()=>setDirty(true));
$('review-form').addEventListener('submit',e=>{e.preventDefault();save('submitted');});$('save-draft').addEventListener('click',()=>save('draft'));
$('prev-question').addEventListener('click',()=>navigate(-1));$('next-question').addEventListener('click',()=>navigate(1));
$('zoom-in').addEventListener('click',()=>{state.zoom=Math.min(300,state.zoom+25);applyImageTransform();});$('zoom-out').addEventListener('click',()=>{state.zoom=Math.max(50,state.zoom-25);applyImageTransform();});$('brightness').addEventListener('input',applyImageTransform);$('image-reset').addEventListener('click',()=>{state.zoom=100;$('brightness').value=100;applyImageTransform();});
$('image-expand').addEventListener('click',()=>{$('large-image').src=$('question-image').src;$('image-dialog').showModal();});$('image-close').addEventListener('click',()=>$('image-dialog').close());
$('export-own').addEventListener('click',()=>exportRows(Object.values(state.reviews),'csv'));
$('image-retry').addEventListener('click',()=>{if(current())renderImage(current());});
$('admin-btn').addEventListener('click',showAdmin);$('back-review').addEventListener('click',()=>{$('admin-screen').hidden=true;$('workspace').hidden=false;});
$('admin-csv').addEventListener('click',()=>state.overview&&exportRows(state.overview.reviews,'csv',state.overview.profiles));$('admin-json').addEventListener('click',()=>state.overview&&exportRows(state.overview.reviews,'json',state.overview.profiles));
$('create-doctor').addEventListener('click',()=>{$('create-doctor-form').reset();$('doctor-credentials').textContent='';$('doctor-credentials').hidden=true;$('doctor-error').textContent='';$('doctor-create-submit').disabled=false;$('create-doctor-dialog').showModal();});
$('doctor-close').addEventListener('click',()=>{$('doctor-credentials').textContent='';$('create-doctor-dialog').close();});
$('create-doctor-form').addEventListener('submit',async e=>{e.preventDefault();$('doctor-create-submit').disabled=true;$('doctor-error').textContent='';try{const r=await api.createDoctor($('doctor-login').value,$('new-doctor-name').value);$('doctor-credentials').textContent=`账号：${r.login}\n初始密码：${r.initial_password}\n\n${r.notice}`;$('doctor-credentials').hidden=false;showAdmin();}catch(error){$('doctor-error').textContent=errorText(error);$('doctor-create-submit').disabled=false;}});
$('password-btn').addEventListener('click',()=>{$('password-error').textContent='';$('password-form').reset();$('password-dialog').showModal();});$('password-close').addEventListener('click',()=>$('password-dialog').close());
$('password-form').addEventListener('submit',async e=>{e.preventDefault();if($('new-password').value!==$('confirm-password').value){$('password-error').textContent='两次输入的密码不一致';return;}const b=e.submitter;b.disabled=true;try{await api.password($('new-password').value);$('password-dialog').close();$('password-form').reset();toast('密码已更新');}catch(error){$('password-error').textContent=errorText(error);}finally{b.disabled=false;}});
window.addEventListener('beforeunload',e=>{if(state.dirty||state.busy){e.preventDefault();e.returnValue='';}});
document.addEventListener('keydown',e=>{if($('workspace').hidden||document.querySelector('dialog[open]'))return;if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();save('submitted');}else if(!['INPUT','TEXTAREA','SELECT','BUTTON'].includes(e.target.tagName)){if(e.key==='ArrowRight')navigate(1);if(e.key==='ArrowLeft')navigate(-1);}});
try{
  const response=await fetch(__PORTAL_CONFIG_URL__,{cache:'no-store'});if(!response.ok)throw new Error('无法读取网站配置');config=await response.json();
  if(!config.demo && config.datasetId==='brain-mri-external866-v8'){
    $('release-summary').textContent='外部 866 题 · 6 类任务 · 两位医生独立全量质检';
    $('search').placeholder='输入题号 15、原16 或关键词';
    document.title='外部 866 题 · Brain Review 医生质控';
  }
  api=config.demo?new DemoBackend(config):new Backend(config);imageCache=new ImageCache(q=>api.image(q));$('mode-badge').textContent=api.demo?'本地演示':'医生质检';
  $('login-form').hidden=api.demo;$('demo-enter').hidden=!api.demo;
  if(api.demo){$('login-help').textContent='体验影像查看与评价流程。演示评价仅保存在当前浏览器。';$('account-help').textContent='演示无需账号；正式医生账号由管理员创建。';}
  else{
    api.client.auth.onAuthStateChange(event=>{if(event==='SIGNED_OUT')setTimeout(()=>{if(state.dirty){$('form-error').textContent='登录已失效，未保存的选择仍在此处，请记下后重新登录。';toast('登录已失效，请先保留未保存内容，再退出重新登录。');}else clearSession();},0);});
    const user=await api.session();if(user)await enter(user);
  }
}catch(e){$('login-error').textContent=errorText(e);$('mode-badge').textContent='配置待检查';}
