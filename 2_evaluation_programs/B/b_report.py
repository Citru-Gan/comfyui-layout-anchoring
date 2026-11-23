"""Rebuild B descriptive outputs from frozen inputs and retained run receipts."""
from __future__ import annotations
import argparse, csv, hashlib, json, sys
from pathlib import Path
from datetime import datetime, timezone, timedelta
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'vendor'))
from b_validation import validate_response, summarize, fields, STATUSES

def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,obj): p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def csv_write(p,rows,keys=None):
    if keys is None: keys=list(dict.fromkeys(k for row in rows for k in row))
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def text_ratio(r):
    if r['value'] is None: return f"不可计算（{r['numerator']}/{r['denominator']}）"
    return f"{r['numerator']}/{r['denominator']}（{100*r['value']:.2f}%）"
def flatten_ratios(obj,prefix=''):
    result={}
    for k,v in obj.items():
        key=prefix+k
        if isinstance(v,dict): result.update(flatten_ratios(v,key+'.'))
        elif not isinstance(v,list): result[key]=v
    return result

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--work',type=Path,required=True)
    args=ap.parse_args();work=args.work.resolve();manifest=read(work/'frozen_inputs.json')
    acceptance=read(work/'preprocessing_acceptance.json')
    assert sha(work/'frozen_inputs.json')==acceptance['frozen_inputs_sha256']
    out=work/'results';out.mkdir(exist_ok=True)
    by_condition={c['condition_id']:[] for c in manifest['conditions']}
    ledger=[];attributes=[];assignments=[];allrecords=[]
    raw_checks=[]
    for item in manifest['images']:
        iid=item['image_id'];run=work/'runs'/iid;validation=run/'validation.json'
        row={k:item[k] for k in ['image_id','condition_id','target_count','source_file_number','jpeg_sha256','prompt_sha256','schema_sha256','request_sha256']}
        row.update(record_kind='REAL',technical_status='not_started',composition=None,A_attr=None)
        receipt=read(run/'receipt.json') if (run/'receipt.json').exists() else None
        row['attempted']=(run/'attempt.json').exists()
        row['attempt_number']=read(run/'attempt.json').get('attempt_number',1) if row['attempted'] else None
        row['user_authorized_retry']=row['attempt_number']==2
        if row['attempted']: row['technical_status']='running_or_unfinalized'
        row['receipt_path']=str(run/'receipt.json') if receipt else None
        if validation.exists():
            v=read(validation);assert v.get('record_kind')=='REAL',f'Non-real record: {iid}'
            assert v['n']==item['target_count'] and v['status'] in STATUSES
            assert receipt is not None,f'Final validation without receipt: {iid}'
            if (run/'raw_response.txt').exists():
                raw=(run/'raw_response.txt').read_bytes().decode('utf-8')
                schema=read(Path(item['schema_path']))
                ext=v['status'] if v['status'] in {'refusal','timeout','load_error','execution_error','interrupted'} else None
                revalidated=validate_response(raw,item['target_count'],schema,ext)
                for k in ['n','status','errors','parsed','composition','A_attr']:
                    assert revalidated[k]==v[k],f'Validation mismatch {iid}/{k}'
                raw_checks.append({'image_id':iid,'raw_sha256':sha(run/'raw_response.txt'),'revalidation':'PASS'})
            else:
                assert v['status'] in {'load_error','timeout','execution_error','interrupted'},f'Missing raw response: {iid}'
            row.update(technical_status=v['status'],composition=v['composition'],A_attr=v['A_attr'],
                       errors=json.dumps(v['errors'],ensure_ascii=False),raw_response_path=str(run/'raw_response.txt'))
            v['image_id']=iid;allrecords.append(v);by_condition[item['condition_id']].append(v)
            data=v['parsed']
            if isinstance(data,dict):
                row['Character_Count']=json.dumps(data.get('Character_Count'),ensure_ascii=False)
                row['Foreign_Figure_Present']=json.dumps(data.get('Foreign_Figure_Present'),ensure_ascii=False)
                row['Visible_Persons']=json.dumps(data.get('Visible_Persons'),ensure_ascii=False)
                for key in fields(item['target_count']):
                    obs=data.get(key)
                    a={**{k:row[k] for k in ['image_id','condition_id','technical_status','composition','A_attr']},
                       'field':key,'value':obs.get('value') if isinstance(obs,dict) else None,
                       'evidence':obs.get('evidence') if isinstance(obs,dict) else None,
                       'raw_field_json':json.dumps(obs,ensure_ascii=False),
                       'included_in_field_statistics':v['status']=='parsed' and v['composition']=='valid'}
                    attributes.append(a)
                    row[key]=obs.get('value') if isinstance(obs,dict) else None
                    row[key+'.evidence']=obs.get('evidence') if isinstance(obs,dict) else None
                assignment=data.get('Target_Assignment')
                if isinstance(assignment,dict):
                    for target,obs in assignment.items():
                        assignments.append({'image_id':iid,'condition_id':item['condition_id'],'target':target,
                            'technical_status':v['status'],'raw_assignment_json':json.dumps(obs,ensure_ascii=False),
                            **(obs if isinstance(obs,dict) else {})})
        ledger.append(row)
    summaries=[];field_summary=[]
    for c in manifest['conditions']:
        records=by_condition[c['condition_id']]
        n_scheduled=sum(x['condition_id']==c['condition_id'] for x in manifest['images'])
        s=summarize(records,c['target_count'],c['N_design'],c['N_available'],n_scheduled)
        s.update(record_kind='REAL',condition_id=c['condition_id'],generation_model=c['generation_model'],
                 syntax=c['syntax'],source_scope=c['source_scope'],available_file_numbers=c['available_file_numbers'],
                 N_attempted=sum(r['condition_id']==c['condition_id'] and r['attempted'] for r in ledger))
        summaries.append(s)
        for field,values in s['per_field'].items():
            field_summary.append({'condition_id':c['condition_id'],'source_scope':c['source_scope'],'field':field,
                                  'V':s['composition']['valid'],**flatten_ratios(values)})
    write(out/'condition_summary.json',summaries)
    write(out/'validation_records.json',allrecords)
    write(out/'raw_revalidation_checks.json',raw_checks)
    csv_write(out/'per_image.csv',ledger)
    csv_write(out/'per_attribute.csv',attributes,['image_id','condition_id','technical_status','composition','A_attr','field','value','evidence','raw_field_json','included_in_field_statistics'])
    csv_write(out/'assignments.csv',assignments,['image_id','condition_id','target','technical_status','raw_assignment_json','status','person_id','evidence'])
    csv_write(out/'field_summary.csv',field_summary)
    csv_write(out/'condition_summary.csv',[flatten_ratios({k:v for k,v in s.items() if k!='per_field'}) for s in summaries])
    totals={k:sum(s[k] for s in summaries) for k in ['N_design','N_available','N_scheduled','N_attempted','N_records','N_usable','N_pending','D_attr']}
    totals['composition']={k:sum(s['composition'][k] for s in summaries) for k in ['valid','invalid','uncertain']}
    totals['attribute']={k:sum(s['attribute'][k] for s in summaries) for k in ['success','fail','uncertain']}
    totals['technical_statuses']={k:sum(s['technical_statuses'][k] for s in summaries) for k in STATUSES}
    historical=list((work/'attempt_history').glob('B-*/attempt_*/receipt.json'))
    totals['N_historical_interrupted_attempts']=sum(read(p)['validation_status']=='interrupted' for p in historical)
    totals['N_actual_dispatches']=sum(1 for p in (work/'runs').glob('B-*/dispatch_receipt.json'))+len(historical)
    totals['N_user_authorized_retries']=sum(r['user_authorized_retry'] for r in ledger)
    # Counts across conditions are operational only, not a pooled condition estimator.
    totals['note']='跨条件总计只作执行账本；比例分别按12条件报告。'
    write(out/'run_totals.json',totals)
    state='已完成所有已排程图像的处理' if totals['N_records']==365 else '尚未完成全部逐图评价'
    lines=['实验B VLM评价报告',f"生成时间：{datetime.now(timezone(timedelta(hours=9))).isoformat()}",'',
        'Material Passport', '任务范围：实验B独立逐图评价；依据冻结C1 v0.4共同判据和B3/B5/B7 v0.1适配。',
        '证据来源：frozen_inputs.json、runs/逐图原始回答与回执、results/校验和派生记录。',
        f"执行状态：{state}。N_design={totals['N_design']}；N_available={totals['N_available']}；N_scheduled={totals['N_scheduled']}；N_attempted={totals['N_attempted']}；N_records={totals['N_records']}；N_usable={totals['N_usable']}；N_pending={totals['N_pending']}。",
        'N_scheduled是冻结并计划评价的图像数；N_attempted是已建立尝试记录的图像数，不按重复调用累加；N_records是已有最终验证状态的图像数。实际派发次数另见执行尝试账本。未开始项和进行中项不充作视觉结果或技术失败。',
        '原设计600张，现存365张：七条件各50张完整；五条件各3张，仅文件编号1、25、50。其余235张按输入范围单列，不进入该模块的VLM分子或分母。','',
        '输入冻结与执行追溯',
        f"Python {manifest['python_version'].split()[0]}；Pillow {manifest['pillow_version']}；RGB；thumbnail((512,512), BICUBIC, reducing_gap=2.0)；JPEG quality=85。其他编码选项均为该Pillow版本默认值，逐项记录于frozen_inputs.json。",
        '365张原图哈希、365张JPEG尺寸/模式/哈希以及重复编码一致性均已核验；原图没有改动，PNG生成元数据未复制。评价输入仅为中性ID、冻结JPEG及对应完整提示词/schema。',
        '计划请求：GPT-6 Astra high（gpt-6-astra，high）。实际执行设置及工具可观察信息以run_configuration.json和逐图receipt.json为准；未返回的服务端快照、temperature及seed不作推断。',
        '实际使用原生collaboration独立任务，逐图显式指定gpt-6-astra/high和fork_turns=none；工具接受的参数与任务标识逐图保存。服务端模型快照和底层传输重试次数未由工具暴露。CLI路线仅完成离线测试，未用于评价。',
        '本报告不会把计划模型名称冒充服务端模型回执；执行器不调用付费API，不读取或转交API密钥。不按答案或成功率重试。',
        f"执行尝试账本：实际派发{totals['N_actual_dispatches']}次；用户授权重试图像{totals['N_user_authorized_retries']}张；历史人为中断尝试{totals['N_historical_interrupted_attempts']}次。",
        '分条件结果（所有比例均标出分子/实际分母）','']
    for s in summaries:
        scope='完整50张条件' if s['N_available']==50 else '仅3张保留展示样本（1、25、50号）；不能外推原50张条件'
        lines += [f"{s['generation_model']} / {s['n']}人 / {s['syntax']}：{scope}",
            f"  N_design={s['N_design']}，N_available={s['N_available']}，N_scheduled={s['N_scheduled']}，N_attempted={s['N_attempted']}，N_usable={s['N_usable']}，N_pending={s['N_pending']}。",
            f"  构图valid={s['composition']['valid']}，invalid={s['composition']['invalid']}，uncertain={s['composition']['uncertain']}；CFR={text_ratio(s['CFR'])}；明确构图覆盖率={text_ratio(s['composition_coverage'])}。",
            f"  构图失败描述性界限：{text_ratio(s['composition_unknown_bounds']['lower'])} 至 {text_ratio(s['composition_unknown_bounds']['upper'])}。",
            f"  D_attr={s['D_attr']}；属性成功={s['attribute']['success']}，失败={s['attribute']['fail']}，端点uncertain={s['attribute']['uncertain']}（限构图valid集）。属性成功率={text_ratio(s['attribute_success_rate'])}；SAFR={text_ratio(s['SAFR'])}。",
            f"  属性成功描述性界限：{text_ratio(s['attribute_success_bounds']['lower'])} 至 {text_ratio(s['attribute_success_bounds']['upper'])}。",
            '  技术状态：'+json.dumps(s['technical_statuses'],ensure_ascii=False),'']
    lines += ['统计口径与解释边界',
        '构图invalid时A_attr为not_applicable，uncertain时A_attr为uncertain；构图valid时明确no优先于其他未定，全部目标明确匹配且全部属性yes才为1。原始属性始终保留。',
        '属性成功率与SAFR共用D_attr；每属性正确率为构图valid集中yes/(yes+no)，字段uncertain另计，详见field_summary.csv。零分母一律不可计算。',
        '未知界限是描述性界限，不是置信区间；属性界限只覆盖固定构图valid集，不涵盖技术缺失、未知构图或历史排除。未开展显著性检验。',
        '结构或跨字段冲突标为needs_review并保留原回答；解析失败、漏字段、拒答、超时和载入/执行错误分别留档，不补成全uncertain。',
        '合成测试标SYNTHETIC，单独保存于tests/，不进入正式汇总。程序测试验证计算与校验行为，不代表视觉判断已经由人工验证。','',
        '交付文件', 'images_512/：冻结JPEG。frozen_inputs.json、input_hashes.csv：输入映射、哈希、处理参数。',
        'runs/：每图调用尝试、可观察执行回执、原始回答、解析JSON和验证记录；原生通道未提供可导出的服务端事件流。',
        'results/per_image.csv、per_attribute.csv、assignments.csv：逐图、逐字段与身份原始观察；技术失败保留账本行。',
        'results/condition_summary.csv、field_summary.csv：分条件/分字段统计。tests/：SYNTHETIC测试记录。']
    (work/'REPORT_zh-CN.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print(json.dumps(totals,ensure_ascii=False))

if __name__=='__main__':main()
