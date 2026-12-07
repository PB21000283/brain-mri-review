import test from 'node:test';
import assert from 'node:assert/strict';
import {emptyPayload,validate,exportCSV,escapeHTML,filterQuestions} from '../src/core.js';
const q={question_id:'q1',review_id:'N0001',task_code:'IMI',question_en:'Sequence?',question_zh:'序列？',options_en:{A:'one',B:'two'},answer:'A'};
const good={...emptyPayload(),image_quality:'clear',answer_assessment:'correct',question_quality:'clear',task_match:'match',laterality:'na',translation:'consistent',verdict:'accept'};
test('draft may be incomplete, submitted review must have all dimensions',()=>{
 assert.equal(validate(emptyPayload(),q,'draft'),null);
 assert.match(validate(emptyPayload(),q,'submitted'),/请填写/);
 assert.equal(validate(good,q,'submitted'),null);
});
test('incorrect reference needs a distinct valid correction and rationale',()=>{
 const p={...good,answer_assessment:'incorrect'};
 assert.match(validate(p,q,'submitted'),/建议答案/);
 p.suggested_answer='Z';assert.match(validate(p,q,'submitted'),/不在选项/);
 p.suggested_answer='A';assert.match(validate(p,q,'submitted'),/相同/);
 p.suggested_answer='B';assert.match(validate(p,q,'submitted'),/说明/);
 p.notes='建议修正';assert.equal(validate(p,q,'submitted'),null);
});
test('uncertain is a complete legitimate assessment, not a fabricated correct answer',()=>{
 assert.equal(validate({...good,answer_assessment:'uncertain',verdict:'uncertain'},q,'submitted'),null);
});
test('filters distinguish independent review states and bilingual search',()=>{
 const qs=[q,{...q,question_id:'q2',review_id:'N0002',task_code:'LL'}];
 assert.equal(filterQuestions(qs,{q1:{status:'draft'}},{status:'todo'}).length,1);
 assert.equal(filterQuestions(qs,{}, {task:'LL',search:'n0002'}).length,1);
 assert.equal(filterQuestions(qs,{}, {search:'序列'}).length,2);
});
test('CSV quotes, newlines and spreadsheet formulas are safe; HTML is escaped',()=>{
 const csv=exportCSV([{payload:{notes:'=HYPERLINK("bad")\nnew line'}}]);
 assert.ok(csv.includes('"\'=HYPERLINK(""bad"")\nnew line"'));
 assert.equal(escapeHTML('<img onerror="bad">'),'&lt;img onerror=&quot;bad&quot;&gt;');
});
