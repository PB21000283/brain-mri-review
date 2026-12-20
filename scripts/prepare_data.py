"""Produce a sanitized, immutable import bundle; never change original questions."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

TASKS = {'IMI', 'ASI', 'AFU', 'AS', 'LL', 'LFD'}
DISPLAY = ('question_en','question_zh','options_en','options_zh','answer','plane','directions')

def select_external(release, selection):
    """Freeze the ordered subset by checking both the original row number and stable ID."""
    upstream = (release/'styled_questions.jsonl').read_bytes()
    digest = hashlib.sha256(upstream).hexdigest()
    if digest != json.loads((release/'verification.json').read_text())['styled_hash']:
        raise ValueError('Unexpected upstream snapshot')
    lines = upstream.splitlines()
    source = [json.loads(line) for line in lines]
    keys = [json.loads(line) for line in (release/'answer_key.jsonl').read_bytes().splitlines()]
    table = selection.read_bytes()
    entries = re.findall(r'(?m)^\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*\x60([a-f0-9]{24})\x60\s*\|[ \t\r]*$', table.decode())
    if not (len(keys) == len(lines) == len({q['question_id'] for q in source}) == 1000
            and len(entries) == len({e[2] for e in entries}) == 866):
        raise ValueError('Expected 866 distinct selected IDs from the 1000-row release')
    selected, selected_bytes, previous = [], [], 0
    for index, (seq, ordinal, uid) in enumerate(entries, 1):
        pos = int(ordinal)
        if int(seq) != index or not previous < pos <= len(source):
            raise ValueError(f'Invalid numbering at selected item {index}')
        q, key = source[pos-1], keys[pos-1]
        if q['question_id'] != uid:
            raise ValueError(f'ID mismatch at selected item {index}')
        if (key['id'],key['answer'],key['task']) != (q['review_id'],q['answer'],q['task_code']):
            raise ValueError(f'Answer key mismatch at source line {pos}')
        for lang in ('zh','en'):
            choices = q['options_'+lang]
            if (list(choices) != list('ABCDE') or not all(s.strip() for s in choices.values())
                    or not q['question_'+lang].strip() or q['answer'] not in choices):
                raise ValueError(f'Invalid question at source line {pos}')
        selected.append({**q, 'review_id':f'QC-{index:04d}', 'source_index':pos})
        selected_bytes.append(lines[pos-1])
        previous = pos
    return selected, b'\n'.join(selected_bytes)+b'\n', {
        'selection_sha256':hashlib.sha256(table).hexdigest(), 'upstream_sha256':digest,
        'source_file':'styled_questions.jsonl', 'source_count':len(source)}

def prepare(release, output, dataset, selection=None):
    metadata = {}
    if selection:
        source, raw, metadata = select_external(release, selection)
    else:
        raw = (release / 'questions.jsonl').read_bytes()
        source = [json.loads(line) for line in raw.splitlines() if line.strip()]
    rows, images, ids, review_ids = [], {}, set(), set()
    for q in source:
        assert q['question_id'] not in ids and q['review_id'] not in review_ids, 'Duplicate ID'
        ids.add(q['question_id']); review_ids.add(q['review_id'])
        assert q['task_code'] in TASKS
        assert all(k in q for k in DISPLAY)
        assert q['answer'] in q['options_en'] and q['answer'] in q['options_zh']
        assert set(q['options_en']) == set(q['options_zh'])
        path = (release / q['image']).resolve()
        assert path.is_relative_to(release.resolve()), 'Unsafe image path'
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest == q['image_sha256'], f'Image checksum mismatch: {q["review_id"]}'
        remote_path = f'{dataset}/{digest}.png'
        images[remote_path] = {'path': str(path), 'sha256': digest}
        rows.append({'dataset_id': dataset, 'question_id': q['question_id'], 'review_id': q['review_id'],
                     'task_code': q['task_code'], 'image_path': remote_path,
                     'content': {key:q[key] for key in (DISPLAY+('source_index',) if selection else DISPLAY)}})
    manifest = {'dataset': {'id':dataset, 'title':f'脑影像 {len(rows)} 题 · 中英双语 · {dataset.rsplit("-", 1)[-1]}',
                           'source_sha256':hashlib.sha256(raw).hexdigest(), 'question_count':len(rows)},
                'task_counts':dict(Counter(q['task_code'] for q in rows)), 'image_count':len(images),
                'source':str(release.resolve()), 'images':images, **metadata}
    output.mkdir(parents=True, exist_ok=True)
    destination = output / 'questions.json'
    if destination.exists() and json.loads(destination.read_text()) != rows:
        raise SystemExit('Output already contains different data; use a new directory/dataset version.')
    destination.write_text(json.dumps(rows,ensure_ascii=False), encoding='utf-8')
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    # Local-only preview: image paths point to source images served under .local.
    preview = [{**q['content'],**{k:v for k,v in q.items() if k!='content'},
                'image_path':images[q['image_path']]['path'].split('/images/')[-1]} for q in rows]
    (output/'preview.json').write_text(json.dumps(preview,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in manifest.items() if k not in ('images','source')},ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--release',type=Path,required=True)
    p.add_argument('--output',type=Path,default=Path('.local/import'))
    p.add_argument('--selection',type=Path,help='Final external 866-question Markdown inclusion table')
    p.add_argument('--dataset',default='brain-mri-external866-v8')
    a=p.parse_args()
    assert a.dataset.replace('-','').replace('_','').isalnum(), 'Dataset ID must be alphanumeric/dash/underscore'
    prepare(a.release,a.output,a.dataset,a.selection)
