export const TASKS = {
  IMI: ['序列识别', 'Imaging Modality Identification'],
  ASI: ['解剖结构识别', 'Anatomical Structure Identification'],
  AS: ['异常筛查', 'Abnormality Screening'],
  LL: ['病灶定位', 'Lesion Localization'],
  LFD: ['病灶特征描述', 'Lesion Feature Description'],
};
export const FIELDS = [
  ['image_quality', '图像是否足以判断？', [['clear','清晰可判读'],['limited','有限，但可判断'],['unusable','无法判读']]],
  ['answer_assessment', '参考答案是否正确？', [['correct','正确'],['incorrect','有误'],['uncertain','无法确定']]],
  ['question_quality', '题干和选项是否清楚？', [['clear','清楚'],['needs_edit','需要修改'],['invalid','题目不成立']]],
  ['task_match', '题型分类是否合适？', [['match','合适'],['mismatch','不合适'],['uncertain','无法确定']]],
  ['laterality', '左右与方位描述是否一致？', [['consistent','一致'],['inconsistent','不一致'],['na','不涉及'],['uncertain','无法确定']]],
  ['translation', '中英文含义是否一致？', [['consistent','一致'],['needs_edit','需要修改'],['uncertain','无法确定']]],
  ['verdict', '综合处理建议', [['accept','可保留'],['revise','修改后保留'],['exclude','建议剔除'],['uncertain','需会诊']]],
];
export function emptyPayload() {
  return Object.fromEntries([...FIELDS.map(([id])=>[id,'']),['suggested_answer',''],['notes','']]);
}
export function validate(payload, question, status) {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) return '评价格式无效';
  if (!['draft','submitted'].includes(status)) return '保存状态无效';
  for (const [id,label,options] of FIELDS) {
    const value = payload[id];
    if (value && !options.some(([v])=>v===value)) return `${label} 选项无效`;
    if (status === 'submitted' && !value) return `请填写：${label}`;
  }
  if (typeof payload.notes !== 'string' || payload.notes.length > 6000) return '备注最多 6000 字';
  if (payload.suggested_answer && ![...Object.keys(question.options_en), 'uncertain'].includes(payload.suggested_answer)) return '建议答案不在选项中';
  if (status === 'submitted') {
    if (payload.answer_assessment === 'incorrect' && !payload.suggested_answer) return '请给出建议答案，或选择无法确定';
    if (payload.answer_assessment === 'incorrect' && payload.suggested_answer === question.answer) return '建议答案与当前参考答案相同，请重新核对';
    if ((payload.answer_assessment === 'incorrect' || ['revise','exclude'].includes(payload.verdict)) && !payload.notes.trim()) return '请简要说明问题或修改建议';
  }
  return null;
}
export function escapeHTML(value) {
  return String(value ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
export function statusOf(review) { return review?.status || 'todo'; }
export function filterQuestions(questions, reviews, filters) {
  const term = (filters.search || '').trim().toLowerCase();
  return questions.filter(q => (!filters.task || q.task_code === filters.task)
    && (!filters.status || statusOf(reviews[q.question_id]) === filters.status)
    && (!term || [q.review_id,q.question_en,q.question_zh].some(s=>s.toLowerCase().includes(term))));
}
export function csvCell(value) {
  let s = String(value ?? '');
  // Avoid executing physician-entered formulas when CSV is opened in Excel.
  if (/^[\s]*[=+@-]/.test(s)) s = "'" + s;
  return '"'+s.replace(/"/g,'""')+'"';
}
export function exportCSV(rows) {
  const fields = ['dataset_id','question_id','review_id','task_code','doctor_id','doctor_name','status','revision','updated_at',...FIELDS.map(([id])=>id),'suggested_answer','notes'];
  return '\ufeff' + [fields.map(csvCell).join(','), ...rows.map(r=>fields.map(f=>csvCell(r[f] ?? r.payload?.[f])).join(','))].join('\r\n');
}
