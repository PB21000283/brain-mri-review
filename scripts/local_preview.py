"""Build a local-only full dataset preview (ignored by Git). No cloud requests."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--bundle',type=Path,default=Path('.local/import'))
a=p.parse_args()
subprocess.run(['npm','run','build'],check=True)
manifest=json.loads((a.bundle/'manifest.json').read_text())
local=Path('dist/local-data');local.mkdir(exist_ok=True)
shutil.copy2(a.bundle/'preview.json',local/'questions.json')
(local/'images').symlink_to(Path(manifest['source'])/'images',target_is_directory=True)
config={'demo':True,'supabaseUrl':'','supabasePublishableKey':'','datasetId':manifest['dataset']['id'],
        'demoDataUrl':'./local-data/questions.json','demoImagesUrl':'./local-data/'}
# The prepared preview uses only image basenames.
config['demoImagesUrl']='./local-data/images/'
Path('dist/config.json').write_text(json.dumps(config),encoding='utf-8')
print(f"完整 {manifest['dataset']['question_count']} 题本地预览已生成；这是演示，不会提交真实评价。运行 npm run preview。")
