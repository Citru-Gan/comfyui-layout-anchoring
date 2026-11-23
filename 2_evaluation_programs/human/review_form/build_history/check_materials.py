from pathlib import Path
import hashlib,json,zipfile
from PIL import Image

import argparse
parser=argparse.ArgumentParser(description="Verify a private material package; no evaluation or statistics.")
parser.add_argument("--materials-root",type=Path,required=True)
args=parser.parse_args()
ROOT=args.materials_root.resolve()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
audit=read(ROOT/'provenance/audit.json');assert audit['status']=='passed' and not audit['issues']
maps=read(ROOT/'researcher_private/public_task_map.json')
src={t['task_key']:t for t in read(ROOT/'provenance/task_sources.json')['tasks']}
checks=0
for p,h in audit['sources'].items():assert sha(p)==h,p;checks+=1
for p,h in read(ROOT/'researcher_private/rule_source_hashes.json').items():assert sha(p)==h,p;checks+=1
seen={};details={}
allowed={'id','profile','scope','image','image_sha256','reference_image','reference_sha256','reference_image_sha256','geometry'}
for rid in ['R1','R2']:
    folder=ROOT/f'Reviewer_{rid}';data=read(folder/'data.json');manifest=read(folder/'MATERIALS_MANIFEST.json')
    assert data['reviewer_id']==rid and len(data['tasks'])==47
    assert manifest['records_prepopulated'] is False and manifest['evaluation_started'] is False
    assert len({t['id'] for t in data['tasks']})==47
    assert sum(t['scope']=='full' for t in data['tasks'])==41
    assert sum(t['scope']=='leakage_only' for t in data['tasks'])==6
    assert all(set(t).issubset(allowed) for t in data['tasks'])
    mapping={m['public_id']:m for m in maps[rid]};references=0
    for task in data['tasks']:
        m=mapping[task['id']];source=src[m['task_key']]
        assert task['scope']==source['scope'] and task['profile']==source['profile']
        assert sha(folder/task['image'])==source['jpeg_sha256']==task['image_sha256']
        with Image.open(folder/task['image']) as im:assert im.mode=='RGB' and im.size==(512,512) and im.format=='JPEG'
        if 'reference_image' in task:
            assert task['profile'].startswith('C2_')
            assert sha(folder/task['reference_image'])==source['reference_png_sha256']==task['reference_sha256']
            with Image.open(folder/task['reference_image']) as im:assert im.mode=='RGB' and im.size==(512,512) and im.format=='PNG'
            references+=1
        else:assert not task['profile'].startswith('C2_')
        if task['scope']=='leakage_only':assert source['side']=='native'
        else:assert source['side']=='method'
        checks+=1
    assert references==12
    for rel,h in manifest['files'].items():assert sha(folder/rel)==h,rel;checks+=1
    assert not any(x in data for x in ['records','answers','source_records','mapping_private'])
    files={str(p.relative_to(folder)).replace('\\','/') for p in folder.rglob('*') if p.is_file()}
    with zipfile.ZipFile(ROOT/f'Reviewer_{rid}.zip') as archive:
        assert {n.removeprefix(folder.name+'/') for n in archive.namelist()}==files
        assert not any(x in n.lower() for n in archive.namelist() for x in ['private','provenance','results','answers'])
        for name in archive.namelist():
            assert hashlib.sha256(archive.read(name)).hexdigest()==sha(ROOT/name)
    # A package may provide questions and protocol examples, never observed labels.
    assert all('master_row' not in t and 'side' not in t and 'seed' not in t and 'condition' not in t for t in data['tasks'])
    seen[rid]=[m['task_key'] for m in maps[rid]]
    details[rid]={'tasks':47,'full':41,'leakage_only':6,'reference_copies':12,'files':len(files),'zip_sha256':sha(ROOT/f'Reviewer_{rid}.zip')}
assert set(seen['R1'])==set(seen['R2']) and seen['R1']!=seen['R2']
receipt={'status':'passed','checks':checks,'source_hashes_unchanged':True,'details':details,
         'initial_answers':'not_present','private_mapping_excluded_from_zips':True,'images_reencoded':False,
         'sampling_performed':False,'new_image_judgments':False,'formal_statistics':False}
(ROOT/'materials_check.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False))
