"""Read-only provenance join. No visual judgment, endpoint derivation or statistics."""
from pathlib import Path
import csv, hashlib, json
from collections import Counter

import argparse

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--config", type=Path, required=True,
                    help="Private JSON input bindings; never publish this file.")
parser.add_argument("--output-root", type=Path, required=True,
                    help="Private provenance output directory, separate from the repository.")
args = parser.parse_args()
CONFIG = json.loads(args.config.read_text(encoding="utf-8-sig"))
ROOT = args.output_root.resolve()
H70 = Path(CONFIG["h70_root"]).resolve()
C1 = Path(CONFIG["c1_root"]).resolve()
MASTER = Path(CONFIG["master_csv"]).resolve()
REFERENCE_ROOT = Path(CONFIG["reference_root"]).resolve()
assert len(CONFIG["h70_answers"]) == len(CONFIG["c1_answers"]) == 2
assert len(CONFIG["c1_proof_markers"]) == 2 and all(CONFIG["c1_proof_markers"])
assert set(CONFIG["source_filter"]) == {"field", "value"}
FILES = {}

def read_bytes(p):
    p = Path(p)
    b = p.read_bytes()
    h = hashlib.sha256(b).hexdigest()
    if str(p) in FILES:
        assert FILES[str(p)] == h, f'Concurrent source modification: {p}'
    FILES[str(p)] = h
    return b

def load(p): return json.loads(read_bytes(p).decode('utf-8-sig'))
def sha(p): return hashlib.sha256(read_bytes(p)).hexdigest()
def check_jpeg(p, expected): assert sha(p).lower() == expected.lower(), f'JPEG mismatch: {p}'

def bound_record(doc, record, source_path, external_reviewer):
    assert record['status'] == 'complete' and record['image_status'] == 'ready'
    assert record.get('confirmed_at') and record.get('observation')
    return {'external_reviewer_id': external_reviewer,
            'source_reviewer_id_unchanged': doc.get('reviewer_id'),
            'source_path': str(source_path), 'source_file_sha256': FILES[str(source_path)],
            'source_record_selector': {'records.image_id': record['image_id']},
            'source_document_header': {k:v for k,v in doc.items() if k!='records'},
            'original_record': record}

def reference_for(row):
    ref=REFERENCE_ROOT/row['condition']/row['side']/(row['image_key']+'.png')
    rp=Path(str(ref)+'.json'); receipt=load(rp); digest=sha(ref)
    assert digest==receipt['output_png_sha256']
    assert receipt['source_jpeg_sha256']==row['eval_jpeg_sha256']
    assert Path(receipt['source_jpeg']).resolve()==Path(row['eval_jpeg_path']).resolve()
    assert Path(receipt['output_png']).resolve()==ref.resolve()
    assert receipt['outside_stroke_pixels_unchanged'] is True and receipt['size']==[512,512]
    task=row['condition'].removesuffix('_WAI'); assert receipt['task']==task
    offset={'C2_25':192,'C2_50':128,'C2_75':64}[task]
    boxes=[x['box_x0_x1_y0_y1'] for x in receipt['draw_order']]
    assert boxes==[[0,256,0,512],[offset,offset+256,0,512]],boxes
    return {'reference_png_path':str(ref),'reference_png_sha256':digest,
            'reference_receipt_path':str(rp),'reference_receipt_sha256':FILES[str(rp)],
            'reference_task':task,'reference_geometry':boxes,
            'reference_drawing_parameters':receipt['drawing_parameters'],
            'reference_source_jpeg_sha256':receipt['source_jpeg_sha256'],
            'reference_outside_strokes_unchanged_per_receipt':True}

def task(row,scope,native_key):
    check_jpeg(row['eval_jpeg_path'],row['eval_jpeg_sha256'])
    proto=row['protocol']; profile='XY' if proto=='A' else proto
    if row['condition'].startswith('C2_'): profile=row['condition'].removesuffix('_WAI')
    out={'task_key':'HR41-'+hashlib.sha256((scope+'|'+row['image_key']).encode()).hexdigest()[:18],
         'image_key':row['image_key'],'scope':scope,'profile':profile,'protocol':proto,
         'condition':row['condition'],'side':row['side'],'pair_id':row['pair_id'],
         'item':int(row['item']),'seed':row['seed'],'native_reuse_image_key':native_key,
         'jpeg_path':row['eval_jpeg_path'],'jpeg_sha256':row['eval_jpeg_sha256'],
         'reference_png_path':None,'reference_png_sha256':None,
         'reference_receipt_path':None,'reference_receipt_sha256':None,'master_row':row}
    if row['condition'].startswith('C2_'):out.update(reference_for(row))
    return out

def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    master=list(csv.DictReader(read_bytes(MASTER).decode('utf-8-sig').splitlines()))
    assert len(master)==1400
    native={r['eval_jpeg_sha256'].lower():r for r in master if r['side']=='native'}
    methods={(r['condition'],r['seed']):r for r in master if r['side']=='method'}
    assert len(native)==len(methods)==700
    hpaths=[Path(p).resolve() for p in CONFIG['h70_answers']]
    hdocs=[load(p) for p in hpaths];hmaps=[{r['image_id']:r for r in d['records']} for d in hdocs]
    assert all(len(m)==70 for m in hmaps) and hmaps[0].keys()==hmaps[1].keys()
    manifest=load(H70/'researcher/sample_manifest.json');groups={}
    for g in manifest['groups']:
        for image_id,source_id in zip(g['selected_image_ids'],g['selected_source_image_ids']):
            groups[image_id]={'group':g,'historical_image_id':source_id}
    reused=[]
    for image_id,a in hmaps[0].items():
        h=a['image_sha256'].lower()
        if h not in native:continue
        row=native[h];b=hmaps[1][image_id]
        assert b['image_sha256'].lower()==h
        assert row['historical_image_id']==groups[image_id]['historical_image_id'] and row[CONFIG['source_filter']['field']]==CONFIG['source_filter']['value']
        check_jpeg(row['eval_jpeg_path'],h)
        for reviewer in ['Reviewer_R1','Reviewer_R2']:check_jpeg(H70/reviewer/'assets'/(image_id+'.jpg'),h)
        source_scope=groups[image_id]['group']['source_scope']
        reused.append({'native_image_key':row['image_key'],'native_master_row':row,'historical_human_image_id':image_id,
            'historical_selection':groups[image_id]['group'],
            'historical_selection_manifest_path':str(H70/'researcher/sample_manifest.json'),
            'historical_selection_manifest_sha256':FILES[str(H70/'researcher/sample_manifest.json')],
            'selection_note':'Fixed deterministic sample; not reselected for this material package.'+(' Only two of three retained native images were available for this historical sample.' if source_scope!='complete_50' else ''),
            'human_records':[bound_record(hdocs[0],a,hpaths[0],'R1'),bound_record(hdocs[1],b,hpaths[1],'R2')]})
    assert len(reused)==26

    cpaths=[Path(p).resolve() for p in CONFIG['c1_answers']]
    cdocs=[load(p) for p in cpaths];cmaps=[{r['image_id']:r for r in d['records']} for d in cdocs]
    assert all(len(m)==30 for m in cmaps)
    selection=load(C1/'researcher/selection.json');read_bytes(C1/'README.md')
    proof=Path(CONFIG['c1_proof_file']).resolve()
    proof_text=read_bytes(proof).decode('utf-8-sig')
    assert all(marker in proof_text for marker in CONFIG['c1_proof_markers'])
    c1items=[]
    for selected in selection['items']:
        if selected['condition']!='COUPLE':continue
        h=selected['image_sha256'].lower();row=native[h]
        assert row['condition']=='C1_WAI' and row['historical_image_id']==selected['image_id']
        assert int(row['item'])==selected['seed_list_item']
        check_jpeg(row['eval_jpeg_path'],h);check_jpeg(C1/'Reviewer_R1'/selected['image'],h)
        a=cmaps[0][selected['image_id']];b=cmaps[1][selected['image_id']]
        assert a['image_sha256'].lower()==b['image_sha256'].lower()==h
        assert cdocs[0]['protocol_version']==cdocs[1]['protocol_version']=='common-rules-v0.4'
        for r in [a,b]:
            assert all(k in r['form'] for k in ['Character_Count','Foreign_Figure_Present','X_assignment','Y_assignment','Spatial_Relationship','Background_Between'])
            assert len([k for k in r['form'] if k.startswith('Set_')])==8
        c1items.append(int(row['item']))
        reused.append({'native_image_key':row['image_key'],'native_master_row':row,'historical_human_image_id':selected['image_id'],
            'historical_selection':selected,'historical_selection_manifest_path':str(C1/'researcher/selection.json'),
            'historical_selection_manifest_sha256':FILES[str(C1/'researcher/selection.json')],
            'selection_note':'Historical fixed C1 sample participated in trial completion and rule discussion; not a newly randomized or unseen test sample.',
            'selection_note_source_path':str(C1/'README.md'),'selection_note_source_sha256':FILES[str(C1/'README.md')],
            'reviewer_identity_mapping_note':'Source reviewer bindings are established by the supplied private proof; raw source is unchanged.',
            'reviewer_identity_mapping_source_path':str(proof),'reviewer_identity_mapping_source_sha256':FILES[str(proof)],
            'human_records':[bound_record(cdocs[0],a,cpaths[0],'R1'),bound_record(cdocs[1],b,cpaths[1],'R2')]})
    assert sorted(c1items)==[5,7,10,13,18,19,23,26,28,31,33,35,36,46,48]
    assert len(reused)==len({r['native_image_key'] for r in reused})==41
    reused.sort(key=lambda r:(r['native_master_row']['condition'],int(r['native_master_row']['item'])))
    tasks=[]
    for rec in reused:
        row=rec['native_master_row'];method=methods[(row['condition'],row['seed'])]
        assert row['item']==method['item'] and row['pair_id']==method['pair_id']
        rec['method_master_row']=method;rec['reuse_scope']='Original complete human R1 observation, unchanged'
        tasks.append(task(method,'full',row['image_key']))
        if row['condition'].startswith('C2_'):
            rec['supplement_scope']='Eight reference-assisted leakage fields only. Original unlined leakage and all original non-leakage observations remain unchanged.'
            tasks.append(task(row,'leakage_only',row['image_key']))
    assert len(tasks)==47 and Counter(t['scope'] for t in tasks)=={'full':41,'leakage_only':6}
    assert sum(t['reference_png_path'] is not None for t in tasks)==12
    assert len({t['task_key'] for t in tasks})==len({t['jpeg_sha256'] for t in tasks})==47
    header={'package_version':'human-review41-private-v1','stage':'materials_preparation_only',
            'evaluation_started':False,'statistics_computed':False,'image_content_judged':False,'private_researcher_material':True,
            'not_for_reviewer_distribution':'Contains conditions, sides, seed mapping, historical human records or VLM fields. Build reviewer materials only through an explicit whitelist.'}
    private={**header,'reused_native_images':41,'reused_original_human_records':82,'records':reused}
    source={**header,'tasks_per_reviewer':47,'full_tasks':41,'leakage_only_tasks':6,'tasks':tasks}
    for p,h in FILES.items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,f'Source changed: {p}'
    audit={**header,'status':'passed','issues':[],'master_rows':1400,'native_reuse_images':41,'complete_human_records':82,
           'condition_counts':dict(sorted(Counter(r['native_master_row']['condition'] for r in reused).items())),
           'scope_counts':dict(Counter(t['scope'] for t in tasks)),'reference_copies_checked':12,
           'source_files_checked':len(FILES),'sources_unchanged':True,'sources':FILES,
           'notes':['No endpoint derivation or formal statistics executed.',
                    'The 41 pairs use fixed samples rather than a new sampling seed.',
                    'B5/B7 Illustrious human samples come from the three retained historical images.',
                    'C1 historical sample participated in trial completion and rule discussion.',
                    'Reference receipts retain frozen candidate version strings; receipt source/output hashes checked.',
                    'C1 source reviewer bindings use the supplied private proof; source identity fields remain unchanged.']}
    for name,data in [('private_records.json',private),('task_sources.json',source),('audit.json',audit)]:
        (ROOT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
    print(json.dumps({k:audit[k] for k in ['status','native_reuse_images','complete_human_records','condition_counts','scope_counts','reference_copies_checked','source_files_checked','sources_unchanged']},ensure_ascii=False))

if __name__=='__main__':main()
