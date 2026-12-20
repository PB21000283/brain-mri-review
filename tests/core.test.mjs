import test from 'node:test';
import assert from 'node:assert/strict';
import {emptyPayload,validate,exportCSV,escapeHTML,filterQuestions,assessmentCounts} from '../src/core.js';
const q={question_id:'q1',review_id:'N0001',task_code:'IMI',question_en:'Sequence?',question_zh:'序列？',options_en:{A:'one',B:'two'},answer:'A'};
const good={answer_assessment:'correct'};
test('draft may be incomplete; submission needs only the answer judgment',()=>{
 assert.equal(validate(emptyPayload(),q,'draft'),null);
 assert.match(validate(emptyPayload(),q,'submitted'),/请填写/);
 assert.equal(validate(good,q,'submitted'),null);
});
test('all three judgments submit without correction, rationale or fabricated dimensions',()=>{
 for(const value of ['correct','incorrect','uncertain'])assert.equal(validate({answer_assessment:value},q,'submitted'),null);
 assert.deepEqual(emptyPayload(),{answer_assessment:''});
});
test('invalid judgment values and types are rejected',()=>{
 for(const value of ['wrong',null,0,false,[],{}])assert.match(validate({answer_assessment:value},q,'submitted'),/选项无效/);
 assert.match(validate({},q,'submitted'),/请填写/);
});
test('summary counts submitted judgments, independent of old verdict fields',()=>{
 const rows=[{status:'submitted',payload:{answer_assessment:'correct',verdict:'exclude'}},{status:'submitted',payload:{answer_assessment:'incorrect',verdict:'accept'}},{status:'submitted',payload:{answer_assessment:'uncertain'}},{status:'draft',payload:{answer_assessment:'incorrect'}}];
 assert.deepEqual(assessmentCounts(rows),{correct:1,incorrect:1,uncertain:1});
});
test('filters distinguish independent review states and bilingual search',()=>{
 const qs=[q,{...q,question_id:'q2',review_id:'N0002',task_code:'LL'}];
 assert.equal(filterQuestions(qs,{q1:{status:'draft'}},{status:'todo'}).length,1);
 assert.equal(filterQuestions(qs,{}, {task:'LL',search:'n0002'}).length,1);
 assert.equal(filterQuestions(qs,{}, {search:'序列'}).length,2);
});
test('final review numbers, source line references and stable IDs are independent',()=>{
 const items=[{...q,review_id:'QC-0015',question_id:'abc001xyz',source_index:16},
              {...q,review_id:'QC-0016',question_id:'bcd002xyz',source_index:17},
              {...q,review_id:'QC-0160',question_id:'cde003xyz',source_index:170}];
 for(const [search,index] of [['16',1],['#0016',1],['原16',0],['原题 17',1],['上游 170',2],['ABC001xyz',0],['qc-0160',2]]){
   assert.deepEqual(filterQuestions(items,{}, {search}), [items[index]]);
 }
 assert.deepEqual(filterQuestions(items,{}, {search:'原15'}),[]);
 assert.match(exportCSV(items),/"review_id","source_index","task_code"/);
});
test('CSV quotes, newlines and spreadsheet formulas are safe; HTML is escaped',()=>{
 const csv=exportCSV([{payload:{notes:'=HYPERLINK("bad")\nnew line'}}]);
 assert.ok(csv.includes('"\'=HYPERLINK(""bad"")\nnew line"'));
 assert.equal(escapeHTML('<img onerror="bad">'),'&lt;img onerror=&quot;bad&quot;&gt;');
 const simple=exportCSV([{payload:{answer_assessment:'incorrect'}}]);
 assert.ok(simple.includes('"answer_assessment"'));assert.ok(simple.includes('"incorrect"'));
 assert.ok(!simple.includes('"notes"'));assert.ok(!simple.includes('"verdict"'));
});
