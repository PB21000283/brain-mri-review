"""Produce a sanitized, immutable import bundle; never change original questions."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

TASKS = {'IMI', 'ASI', 'AS', 'LL', 'LFD'}
DISPLAY = ('question_en','question_zh','options_en','options_zh','answer','plane','directions')

def prepare(release, output, dataset):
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
                     'content': {key:q[key] for key in DISPLAY}})
    manifest = {'dataset': {'id':dataset, 'title':f'脑影像 {len(rows)} 题 · 中英双语 · {dataset.rsplit("-", 1)[-1]}',
                           'source_sha256':hashlib.sha256(raw).hexdigest(), 'question_count':len(rows)},
                'task_counts':dict(Counter(q['task_code'] for q in rows)), 'image_count':len(images),
                'source':str(release.resolve()), 'images':images}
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
    p.add_argument('--dataset',default='brain-mri-balanced-v4')
    a=p.parse_args()
    assert a.dataset.replace('-','').replace('_','').isalnum(), 'Dataset ID must be alphanumeric/dash/underscore'
    prepare(a.release,a.output,a.dataset)
