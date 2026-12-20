export const TASKS = {
  IMI: ['序列识别', 'Imaging Modality Identification'],
  ASI: ['解剖结构识别', 'Anatomical Structure Identification'],
  AFU: ['解剖功能理解', 'Anatomical Function Understanding'],
  AS: ['异常筛查', 'Abnormality Screening'],
  LL: ['病灶定位', 'Lesion Localization'],
  LFD: ['病灶特征描述', 'Lesion Feature Description'],
};
export const FIELDS = [
  ['answer_assessment', '参考答案是否正确？', [['correct','正确'],['incorrect','错误'],['uncertain','无法确定']]],
];
export function emptyPayload() {
  return {answer_assessment:''};
}
export function validate(payload, question, status) {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) return '评价格式无效';
  if (!['draft','submitted'].includes(status)) return '保存状态无效';
  for (const [id,label,options] of FIELDS) {
    const value = payload[id];
    if (value !== undefined && (typeof value !== 'string' || (value && !options.some(([v])=>v===value)))) return `${label} 选项无效`;
    if (status === 'submitted' && !value) return `请填写：${label}`;
  }
  return null;
}
export function assessmentCounts(rows) {
  const counts={correct:0,incorrect:0,uncertain:0};
  for(const row of rows){const answer=row.payload?.answer_assessment;if(row.status==='submitted'&&Object.hasOwn(counts,answer))counts[answer]++;}
  return counts;
}
// One row per question, using current reviews only. Never infer the pair from who submitted first.
const assessmentLabels = new Map(FIELDS[0][2]);
export function dualReview(questions, {profiles,assignments=[],reviews}) {
  if (!questions.length) return null;
  const full = new Set();
  for (const a of assignments) {
    const ids = a.question_ids===null ? null : new Set(a.question_ids);
    if (questions.every(q=>a.task_codes.includes(q.task_code) && (!ids || ids.has(q.question_id)))) full.add(a.doctor_id);
  }
  const doctors = profiles.filter(p=>p.active && p.role==='doctor' && full.has(p.id))
    .sort((a,b)=>a.display_name.localeCompare(b.display_name,'zh-CN') || a.id.localeCompare(b.id));
  if (doctors.length!==2) return null;
  const answers = doctors.map(p=>new Map(reviews
    .filter(r=>r.doctor_id===p.id && r.status==='submitted' && assessmentLabels.has(r.payload?.answer_assessment))
    .map(r=>[r.question_id, r.payload.answer_assessment])));
  const counts={none:0,single:0,agree:0,differ:0};
  const rows=questions.map(q=>{
    const [a,b]=answers.map(m=>m.get(q.question_id));
    const status=a && b ? (a===b?'agree':'differ') : (a || b?'single':'none');
    counts[status]++;
    return {q,a,b,status};
  });
  return {doctors,counts,rows};
}
export function dualReviewCSV({doctors,rows}) {
  const labels={none:'均未提交',single:'仅一人提交',agree:'两人判断一致',differ:'两人判断不同'};
  const header=['质控题号','原题号','题目 ID','任务',...doctors.map(d=>d.display_name+' 的判断'),'双审状态'];
  const lines=rows.map(({q,a,b,status})=>[q.review_id,q.source_index,q.question_id,q.task_code,
    assessmentLabels.get(a)??'未提交',assessmentLabels.get(b)??'未提交',labels[status]]);
  return '\ufeff'+[header,...lines].map(line=>line.map(csvCell).join(',')).join('\r\n');
}
export function escapeHTML(value) {
  return String(value ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
export function statusOf(review) { return review?.status || 'todo'; }
export function filterQuestions(questions, reviews, filters) {
  const term = (filters.search || '').trim().toLowerCase();
  const number = /^#?\d{1,4}$/.test(term) ? Number(term.replace('#','')) : null;
  const source = term.match(/^(?:原|上游|原题)\s*(\d{1,4})$/);
  function matches(q) {
    if (!term) return true;
    if (source) return q.source_index === Number(source[1]);
    if (number !== null && q.review_id.startsWith('QC-')) return Number(q.review_id.slice(3)) === number;
    return [q.review_id,q.question_id,q.question_en,q.question_zh].some(s=>s?.toLowerCase().includes(term));
  }
  return questions.filter(q => (!filters.task || q.task_code === filters.task)
    && (!filters.status || statusOf(reviews[q.question_id]) === filters.status)
    && matches(q));
}
export function csvCell(value) {
  let s = String(value ?? '');
  // Avoid executing physician-entered formulas when CSV is opened in Excel.
  if (/^[\s]*[=+@-]/.test(s)) s = "'" + s;
  return '"'+s.replace(/"/g,'""')+'"';
}
export function exportCSV(rows) {
  // Retain old optional columns only when exporting records that actually contain them.
  const legacy=['image_quality','question_quality','task_match','laterality','translation','verdict','suggested_answer','notes'].filter(key=>rows.some(r=>Object.hasOwn(r.payload||{},key)));
  const fields = ['dataset_id','question_id','review_id',...(rows.some(r=>r.source_index!=null)?['source_index']:[]),'task_code','doctor_id','doctor_name','status','revision','updated_at','answer_assessment',...legacy];
  return '\ufeff' + [fields.map(csvCell).join(','), ...rows.map(r=>fields.map(f=>csvCell(r[f] ?? r.payload?.[f])).join(','))].join('\r\n');
}
