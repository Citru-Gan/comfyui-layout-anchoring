"""Build reviewer materials from explicitly supplied private inputs.

This script is not a public-data quick start. Its outputs can contain private
source mappings and must not be added to the public repository.
"""
from pathlib import Path
import argparse
import copy, hashlib, html, json, re, shutil, zipfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--materials-root", type=Path, required=True)
parser.add_argument("--h70-root", type=Path, required=True)
parser.add_argument("--c1-root", type=Path, required=True)
parser.add_argument("--protocol-root", type=Path, required=True)
parser.add_argument("--private-salt-file", type=Path, required=True)
parser.add_argument("--package-id", default="human-review41-public-v1")
args = parser.parse_args()
import markdown

ROOT = args.materials_root.resolve()
H70 = args.h70_root.resolve()
C1 = args.c1_root.resolve()
PROTOCOL = args.protocol_root.resolve()
PACKAGE = args.package_id
ORDER_SALT = args.private_salt_file.read_text(encoding="utf-8").strip()
if not ORDER_SALT:
    raise ValueError("An explicit, non-empty private construction salt is required.")
APP_FILES=['index.html','app.js','core.js','styles.css']

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def stable(s):return hashlib.sha256(s.encode('utf-8')).hexdigest()
def read(p):return Path(p).read_text(encoding='utf-8-sig')
def write_json(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
def write(p,text):
    p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8',newline='\n')
def cp(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,dst)
    assert sha(src)==sha(dst)

sources=json.loads(read(ROOT/'provenance/task_sources.json'))
tasks=sources['tasks'];assert len(tasks)==47
assert sum(t['scope']=='full' for t in tasks)==41
assert sum(t['scope']=='leakage_only' for t in tasks)==6
assert len({t['task_key'] for t in tasks})==47

legacy=json.loads(read(H70/'researcher/profiles.json'))
profiles={k:copy.deepcopy(legacy[k]) for k in ['XY','B3','B5','B7','C2_25','C2_50','C2_75']}
profiles['C1']=copy.deepcopy(profiles['XY'])
profiles['C1'].update({'id':'C1','label':'两人物属性与人物关系','is_c1':True,
 'extra_hint':'先按整个人物匹配身份，再分别记录人物关系和人物之间背景；身份未定不自动使两项空间观察未定。'})
for p in profiles.values():
    p['expected_count']=p['target_count']
    p['attribute_values']=['yes','no','uncertain','not_applicable']
    for t in p['targets']:
        for a in t['attributes']:a['expected']=a['label']

rules_css='''body{font-family:system-ui,"Microsoft YaHei",sans-serif;max-width:960px;margin:30px auto;padding:0 22px;color:#243347;line-height:1.75}a{color:#195e99}table{border-collapse:collapse;width:100%;margin:16px 0}th,td{border:1px solid #ccd7e1;padding:9px;text-align:left}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6f8;padding:16px}code{overflow-wrap:anywhere}.note{background:#eaf3fa;border-left:4px solid #347caf;padding:12px 18px}h1{font-size:26px}'''
rules_md='''# 人工评价说明

本包包含47项任务：41项完整观察、6项仅区域特征观察。你与另一位研究者分别独立完成各自的包，不查看对方或模型的答案。只记录你看见的内容，不需要猜测总体结果。

## 如何完成

1. 使用页面给出的512×512图像，可点击放大；不另换原始大图、裁切图或增强图。
2. 完整观察先记录人数、额外人物、可见人物编号和身份匹配，再逐项评价属性。有明确的正反证就用相应选项，证据不足保留无法判断。空白选项与无法判断不同。
3. 可见人物P1、P2等只用于指认。使用“从左到右编号”时，只规定编号的位置顺序，不规定X/Y或A—G的身份；身份须按整个人物特征一对一匹配。
4. 含区域观察的完整任务：保存并锁定第一阶段初次答案后，才显示参考线副本及八项区域特征题。返回无线图可检查颜色和遮挡，第一阶段初答不得因区域位置改变。修订只另存，主一致性使用初次独立答案。
5. “仅区域特征观察”的任务只回答八项泄漏题，不重答人数、身份、属性，不显示旧答案。特征可以属于该区域内任何可辨认人物，不需要先认定X/Y身份。
6. 逐张记录观察，不需要比较生成方法。页面不显示得分。选项含义与既有人工协议一致，完整判据见下方入口。备注可选，不必逐题重复写理由。

## 参考线和区域坐标

青色实线标示X区域，品红虚线标示Y区域。两区域交集是共享区，仅在某一区域内的部分是独占区。只检查指定对侧独占区，忽略共享区和右侧未分配区。所有区间均贯穿图像全高，采用左闭右开约定。

| 配置 | X独占区 | 共享区 | Y独占区 | 未分配区 |
|---|---|---|---|---|
| 1 | [0,192) | [192,256) | [256,448) | [448,512) |
| 2 | [0,128) | [128,256) | [256,384) | [384,512) |
| 3 | [0,64) | [64,256) | [256,320) | [320,512) |

参考线在框内缩进绘制，不能用彩线内缘或外缘替代数学边界。例如X区域的右边界是256，描边位于253、254列。线条不是对象颜色；检查细节时可切换无线图，边界或遮挡不足以确认时保留无法判断。

区域题检查对象类别与颜色的组合，而不是裸颜色：红毛衣不算红发，背景中的蓝色不算蓝毛衣。人物身份未定不自动使区域题未定。双色头发的整项属性可能不符合，但其中明确的目标色发片进入指定独占区仍可记录出现。

## 保存与返回

浏览器在本机保存进度；仍请每次暂停前点击“导出”，保存JSON。换电脑、浏览器或移动文件夹后，可用原导出文件恢复。保留历次导出，不改文件内容；每人只导入自己的文件。不要在收到材料时提交空答案作为完成结果。

初次确认记录与之后的修订、技术问题分别保留。图像未加载属于技术问题，不能用“无法判断”代替。完成后导出JSON，交给研究负责人。本次材料交付不代表评价已经开始。

## 完整判据和字段

- [双人物／多人属性与区域观察：既有人工判据全文](legacy_general_rules.html)
- [双人物关系：既有C1人工选择式判据全文](legacy_c1_rules.html)
- [本包所用任务提示与Schema全文](protocols.html)

既有说明中对无线图、图外刻度或旧界面按钮的描述属于原显示方式；本包C2按上文使用参考线辅助，观察定义不变。本包没有上衣／裙装S2任务。原说明中的虚构情境用于理解判据，不是真实样本答案；本轮不增加新的校准图任务。
'''

private_map={};orders={};reviewer_manifests={}
source_files={str(H70/'researcher/profiles.json'):sha(H70/'researcher/profiles.json')}
for rid in ['R1','R2']:
    dest=ROOT/f'Reviewer_{rid}'
    dest.mkdir(exist_ok=True,parents=True)
    # Existing exported user answers must never be overwritten by rebuilding.
    assert not list(dest.glob('*.answers.json')),'Answer file found in package; stop rebuilding.'
    for name in APP_FILES:
        assert (ROOT/'app'/name).is_file(),name
        cp(ROOT/'app'/name,dest/name)
    public=[];mapping=[]
    ordered=sorted(tasks,key=lambda t:stable(ORDER_SALT+'|display|'+rid+'|'+t['task_key']))
    for index,t in enumerate(ordered,1):
        public_id='H41-'+stable(ORDER_SALT+'|image|'+rid+'|'+t['task_key'])[:16]
        image=f'assets/{public_id}.jpg'
        src=Path(t['jpeg_path']);assert sha(src)==t['jpeg_sha256'];cp(src,dest/image)
        row={'id':public_id,'profile':t['profile'],'scope':t['scope'],'image':image,'image_sha256':t['jpeg_sha256']}
        assert row['profile'] in profiles,row['profile']
        ref=t.get('reference_png_path')
        if ref:
            assert sha(ref)==t['reference_png_sha256']
            refrel=f'assets/{public_id}.reference.png';cp(Path(ref),dest/refrel)
            row.update({'reference_image':refrel,'reference_sha256':t['reference_png_sha256'],
                        'reference_image_sha256':t['reference_png_sha256'],'geometry':copy.deepcopy(profiles[t['profile']]['geometry'])})
        public.append(row)
        mapping.append({'reviewer':rid,'display_order':index,'public_id':public_id,'task_key':t['task_key'],'image_key':t['image_key'],'scope':t['scope'],
                        'condition':t['condition'],'side':t['side'],'pair_id':t['pair_id'],'item':t['item'],'seed':t['seed'],'image_sha256':t['jpeg_sha256']})
    data={'package_id':PACKAGE,'reviewer_id':rid,'instrument_version':'human-review-reuse41-v1',
          'instructions':'独立完成47项。完整观察41项；仅区域观察6项。所有答案初始为空。',
          'tasks':public,'profiles':profiles,'rules':'rules/index.html','planned_scope_counts':{'full':41,'leakage_only':6}}
    data['binding_sha256']=stable(json.dumps({'package_id':PACKAGE,'reviewer_id':rid,'tasks':public,'profiles':profiles},ensure_ascii=False,sort_keys=True,separators=(',',':')))
    data['bindings']={'data_binding_sha256':data['binding_sha256'],
                      'core_sha256':sha(ROOT/'app/core.js'),'app_sha256':sha(ROOT/'app/app.js'),
                      'rules_text_sha256':stable(rules_md)}
    write(dest/'data.js','window.REVIEW_DATA = '+json.dumps(data,ensure_ascii=False,indent=2)+';\n')
    write_json(dest/'data.json',data)
    rule_dir=dest/'rules'
    write(rule_dir/'styles.css',rules_css)
    write(rule_dir/'index.html','<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>评价说明</title><link rel="stylesheet" href="styles.css"><p><a href="../index.html">返回评价页面</a></p>'+markdown.markdown(rules_md,extensions=['tables','fenced_code'])+'</html>')
    cp(H70/'Reviewer_R1/rules.html',rule_dir/'legacy_general_rules.html')
    cp(C1/'Reviewer_R1/rules.html',rule_dir/'legacy_c1_rules.html')
    source_files[str(H70/'Reviewer_R1/rules.html')]=sha(H70/'Reviewer_R1/rules.html')
    source_files[str(C1/'Reviewer_R1/rules.html')]=sha(C1/'Reviewer_R1/rules.html')
    protocol_files=[]
    for folder in ['A_S1','B3','B5','B7','C1','C2']:
        for src in sorted((PROTOCOL/folder).iterdir()):
            if src.is_file() and src.suffix in ['.txt','.json','.md']:
                rel=Path('protocols')/folder/src.name;cp(src,rule_dir/rel)
                source_files[str(src)]=sha(src);protocol_files.append((rel,src))
    contents=['<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>任务提示与结构</title><link rel="stylesheet" href="styles.css"><a href="index.html">返回判据说明</a><h1>任务提示与输出结构全文</h1><p>按页面任务阅读适用协议；本页不含任何图像的答案。</p>']
    for rel,src in protocol_files:
        contents.append('<details><summary>'+html.escape(str(rel))+'</summary><pre>'+html.escape(read(src))+'</pre></details>')
    write(rule_dir/'protocols.html','\n'.join(contents)+'</html>')
    write(dest/'README_使用说明.txt',f'''人工独立评价包 — {rid}

1. 将整个ZIP解压到一个固定文件夹；不要直接在压缩包中打开网页。
2. 用Chrome或Edge打开 index.html。无需联网、安装插件或运行服务器。
3. 请先阅读页面里的“评价说明”。材料已准备，但这次交付不代表要求立即开始。
4. 共有47项：41项完整观察、6项仅区域特征观察。另一位研究者使用自己的独立包，顺序不同，不交换答案。
5. 含区域观察的完整任务先保存无线阶段，再看参考线；仅区域观察的6项只答八个区域题。
6. 暂停前和全部完成后点击“导出”，保留JSON。换浏览器或文件夹时，用本人的导出文件恢复。
7. 不使用无痕窗口。浏览器保存可被清理，导出的JSON才是可交付副本。每个包的数据彼此独立。
8. 不要查看对方或模型结果；所有属性和人物身份按你看到的图独立判断。

请仅交回本人导出的JSON；不要修改或删除初次记录。原始图、已有答案和统计表不在此包中。
''')
    write(dest/'打开评价页面.cmd','@echo off\r\nstart "" "%~dp0index.html"\r\n')
    orders[rid]=[x['task_key'] for x in ordered];private_map[rid]=mapping
    manifest={'package_id':PACKAGE,'reviewer_id':rid,'tasks':47,'full':41,'leakage_only':6,
      'records_prepopulated':False,'evaluation_started':False,'files':{str(p.relative_to(dest)).replace('\\','/'):sha(p) for p in sorted(dest.rglob('*')) if p.is_file() and p.name!='MATERIALS_MANIFEST.json'}}
    write_json(dest/'MATERIALS_MANIFEST.json',manifest);reviewer_manifests[rid]=manifest
    zip_path=ROOT/f'Reviewer_{rid}.zip'
    with zipfile.ZipFile(zip_path,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for p in sorted(dest.rglob('*')):
            if p.is_file():archive.write(p,str(Path(dest.name)/p.relative_to(dest)))
assert orders['R1']!=orders['R2']
write_json(ROOT/'researcher_private/public_task_map.json',private_map)
write_json(ROOT/'researcher_private/display_orders.json',orders)
write_json(ROOT/'researcher_private/rule_source_hashes.json',source_files)
write(ROOT/'researcher_private/不要转交评价者.txt','此目录包含来源、侧别、种子及已有人工答案的对应。不要放入评价者ZIP，不向评价者展示。\n')
write(ROOT/'rules_current.md',rules_md)
write_json(ROOT/'profiles_current.json',profiles)
write(ROOT/'README_交付与回收说明.md','''# 41对历史复用人工材料

本包只准备材料，不启动人工评价或正式统计。两位研究者各使用一个Reviewer包：匿名评价者R1和R2。每人新增41张方法图的完整观察，以及6张C2原生图的参考线泄漏补判，共47项任务；共94次新增任务。原生41张的两份历史记录继续复用，不提供给评价者。

形成41对、82张不同图像。C2原生6张补判不是6张新图，不能计为88张。14条件分配：A四条件各2对，B六条件各2对，C1为15对，C2三条件各2对。

## 交付

- `Reviewer_R1.zip`：仅评价者R1使用。
- `Reviewer_R2.zip`：仅评价者R2使用。
- 解压整个包后打开`index.html`或`打开评价页面.cmd`。本机也可直接打开对应Reviewer目录的页面。
- 不向评价者分发`provenance`、`researcher_private`、测试目录、旧答案或完整研究目录。

## 复用与来源

B5/B7 Illustrious样本各从既定的3张中选取2张；C1样本曾参与试填和规则讨论。配对使用既定样本，不视为独立未见测试集。两份呈现顺序由私有配置中的固定哈希规则独立排列，只改变显示顺序。

C2原生6张新记录仅包含带参考线的八项泄漏观察。人数、身份、属性仍连接同一研究者自己的历史答案，旧无线泄漏仍保留；新旧观察分开报告，不合并当作独立图像。方法C2先锁定无线图的初次构图/身份/属性，再答带线泄漏。正式VLM仍为无线输入，两者显示方式须分别注明。

评价者复习规则及既有虚构情境；不向其展示真实样本答案或模型结论。

## 回收

收取每人导出的JSON，保留文件原字节及哈希；不手改字段。先检查包标识、评价者、图像绑定、完整性、阶段锁和历史记录，再由各人的初次观察独立派生端点。修订和讨论单列。原始判断不被模型答案或另一位研究者覆盖。

材料制作不计算正式检验，不改动逐图评价、700对配对及既定32项比较。
''')
write_json(ROOT/'build_receipt.json',{'package_id':PACKAGE,'status':'built_pending_QA','reviewers':2,'full_per_reviewer':41,'leakage_only_per_reviewer':6,
 'distinct_images_with_human_records':82,'new_tasks_total':94,'new_calibration_images':0,'input_images_reencoded':False,
 'independent_orders':True,'raw_answers_modified':False,'evaluation_started':False,'formal_statistics_started':False,
 'zips':{rid:{'path':str(ROOT/f'Reviewer_{rid}.zip'),'sha256':sha(ROOT/f'Reviewer_{rid}.zip')} for rid in ['R1','R2']}})
print(json.dumps({'status':'built_pending_QA','tasks_per_reviewer':47,'reviewer_zips':2},ensure_ascii=False))
