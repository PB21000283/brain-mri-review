"""Optional regeneration. Requires fonttools, a Noto Sans SC TTF and its OFL.txt."""
from pathlib import Path
import json
import shutil
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

source=Path('.local/font/NotoSansSC.ttf')
font=TTFont(source)
if 'fvar' in font:font=instantiateVariableFont(font,{'wght':400},inplace=True)
text=''.join(p.read_text() for p in Path('src').glob('*') if p.suffix in ('.js','.html','.css'))
for bundle in Path('.local').glob('import*/preview.json'):
    text+=bundle.read_text()
text+=''.join(chr(i) for i in range(32,127))
options=subset.Options();options.flavor='woff';options.name_IDs=['*'];options.name_legacy=True;options.name_languages=['*']
subsetter=subset.Subsetter(options=options);subsetter.populate(text=text);subsetter.subset(font)
for name in font['name'].names:
    replacement={1:'NotoPortal',2:'Regular',3:'NotoPortal-Regular',4:'NotoPortal Regular',6:'NotoPortal-Regular',16:'NotoPortal',17:'Regular'}.get(name.nameID)
    if replacement:name.string=replacement.encode(name.getEncoding())
font.flavor='woff';font.save('assets/NotoPortal.woff')
Path('assets/OFL.txt').write_text('\n'.join(x.rstrip() for x in Path('.local/font/OFL.txt').read_text().splitlines())+'\n')
print(json.dumps({'font':'NotoPortal.woff','bytes':Path('assets/NotoPortal.woff').stat().st_size,'unique_source_characters':len(set(text))}))
