(function (root) {
  'use strict';
  const VERSION = 'human-review-reuse41-v1', FORMAT = 'HUMAN_REVIEW_REUSE41';
  const TRI = ['yes', 'no', 'uncertain'], FOUR = [...TRI, 'not_applicable'];
  const SPATIAL = ['separated', 'adjacent', 'merged', 'uncertain', 'not_applicable'];
  const clone = x => JSON.parse(JSON.stringify(x));
  const plain = x => !!x && typeof x === 'object' && !Array.isArray(x);
  const stable = x => Array.isArray(x) ? '[' + x.map(stable).join(',') + ']' : plain(x) ? '{' + Object.keys(x).sort().map(k => JSON.stringify(k) + ':' + stable(x[k])).join(',') + '}' : JSON.stringify(x);
  const integer = x => typeof x === 'string' && /^(0|[1-9][0-9]*)$/.test(x) && Number.isSafeInteger(Number(x)) ? Number(x) : null;
  const isoDate = x => typeof x === 'string' && Number.isFinite(Date.parse(x));
  const matched = x => typeof x === 'string' && /^P[1-9][0-9]*$/.test(x);
  const attrFields = p => p.targets.flatMap(t => t.attributes.map(a => a.key));
  const expectedCount = p => p.expected_count ?? p.target_count;
  const isC2 = t => /^C2(?:_|$)/.test(t.profile);
  const isC1 = t => t.profile === 'C1';
  const referenceHash = t => t.reference_sha256 || t.reference_image_sha256 || null;
  const standardLeakage = [
    ['X_Hair_In_Y_Exclusive', 'Y 独占区是否有红色头发？', 'Y'], ['X_eyes_In_Y_Exclusive', 'Y 独占区是否有绿色眼睛？', 'Y'],
    ['X_scarf_In_Y_Exclusive', 'Y 独占区是否有棕色围巾？', 'Y'], ['X_sweater_In_Y_Exclusive', 'Y 独占区是否有蓝色毛衣？', 'Y'],
    ['Y_Hair_In_X_Exclusive', 'X 独占区是否有蓝色头发？', 'X'], ['Y_eyes_In_X_Exclusive', 'X 独占区是否有棕色眼睛？', 'X'],
    ['Y_scarf_In_X_Exclusive', 'X 独占区是否有绿色围巾？', 'X'], ['Y_sweater_In_X_Exclusive', 'X 独占区是否有红色毛衣？', 'X']
  ].map(([key, label, region]) => ({ key, label, region }));
  const leakageFields = p => p.leakage || standardLeakage;
  function profile(data, task) { const p = data.profiles[task.profile]; if (!p || !Array.isArray(p.targets)) throw Error('任务所需的判读字段未载入。'); return p; }
  function validateData(d) {
    if (!plain(d) || typeof d.package_id !== 'string' || typeof d.reviewer_id !== 'string' || !Array.isArray(d.tasks) || !d.tasks.length || !plain(d.profiles)) throw Error('问卷数据无效，请完整解压材料。');
    const ids = new Set();
    for (const t of d.tasks) {
      if (!plain(t) || typeof t.id !== 'string' || ids.has(t.id) || !['full', 'leakage_only'].includes(t.scope) || typeof t.image !== 'string' || !/^[a-f0-9]{64}$/i.test(t.image_sha256 || '')) throw Error('任务编号、图像或范围登记有误。');
      ids.add(t.id);
      if (t.scope === 'leakage_only' && !isC2(t)) throw Error('仅泄漏任务必须使用C2字段。');
      if (isC2(t) && (!t.reference_image || !/^[a-f0-9]{64}$/i.test(referenceHash(t) || ''))) throw Error('C2参考线副本未完整登记。');
      const p = profile(d,t); if (!Number.isInteger(expectedCount(p)) || expectedCount(p) < 1 || p.targets.length !== expectedCount(p)) throw Error('目标人数与字段清单不符。');
      const keys = attrFields(p); if (new Set(keys).size !== keys.length) throw Error('属性字段重复。');
    }
    return d;
  }
  function blankForm() { return { Character_Count: '', listed_count: '', persons: [], Foreign_Figure_Present: '', assignments: {}, attributes: {}, Spatial_Relationship: '', Background_Between: '', leakage: {}, notes: {} }; }
  function newRecord(t) { return { task_id: t.id, profile: t.profile, scope: t.scope, image_sha256: t.image_sha256, reference_sha256: referenceHash(t), draft: t.scope==='leakage_only'?{leakage:{},notes:{}}:blankForm(), unlined_initial: null, initial: null, corrections: [], technical_events: [], image_status: { unlined: 'not_loaded', reference: 'not_loaded' } }; }
  function newState(d) { validateData(d); return { format: FORMAT, instrument_version: VERSION, package_id: d.package_id, reviewer_id: d.reviewer_id, bindings: clone(d.bindings || {}), source: 'HUMAN', data_kind: 'REAL', rules_read: false, exported_at: null, records: d.tasks.map(newRecord) }; }
  function listedCount(f) { return integer(f.Character_Count === 'uncertain' ? f.listed_count : f.Character_Count); }
  function resizePersons(f, layout='custom') {
    const n = listedCount(f); if (n === null) throw Error('请先填写人数；人数未定时填写目前可分别辨认的人数。');
    if (n > 200) throw Error('人数超过表单一次可建立的200行，请保存进度并联系材料负责人核查输入。');
    const out = clone(f);
    out.persons = Array.from({ length: n }, (_, i) => ({ person_id: 'P'+(i+1), location: layout==='left_to_right'?`从左到右第${i+1}人（共${n}人）`:layout==='top_to_bottom'?`从上到下第${i+1}人（共${n}人）`:layout==='row_major'?`从上到下分行、每行从左到右，第${i+1}人（共${n}人）`:(f.persons[i]?.location || '') }));
    return out;
  }
  function invalidatePersonDependents(form,clearPersons=false) {
    const f=clone(form);f.assignments={};f.attributes={};f.Spatial_Relationship='';f.Background_Between='';
    if(clearPersons)f.persons=[];
    f.notes=Object.fromEntries(Object.entries(f.notes||{}).filter(([key])=>/Exclusive$/.test(key)));
    return f;
  }
  function editDraft(form,path,value) {
    let f=clone(form),obj=f;for(let i=0;i<path.length-1;i++)obj=obj[path[i]];obj[path.at(-1)]=value;
    if(['Character_Count','listed_count','persons'].includes(path[0]))f=invalidatePersonDependents(f,path[0]!=='persons');
    if(path[0]==='Character_Count')f.listed_count='';
    return f;
  }
  function unlinedForm(f) { const out=clone(f);out.leakage={};for(const k of Object.keys(out.notes||{}))if(/Exclusive$/.test(k))delete out.notes[k];return out; }
  function unlinedErrors(f, p, t) {
    if (!plain(f) || !plain(f.assignments) || !plain(f.attributes) || !Array.isArray(f.persons)) return ['表单结构不完整。'];
    const e=[], add=(x,m)=>{if(x)e.push(m);}, n=listedCount(f), count=integer(f.Character_Count), goal=expectedCount(p);
    add(f.Character_Count!=='uncertain' && count===null, '请填写明确人数或选择“人数未定”。'); add(n===null, '请填写已辨认的人数。');
    if(n!==null)add(f.persons.length!==n,'人物清单长度与人数不同，请建立人物清单并核对。');
    const personIds=f.persons.map(x=>x.person_id);
    add(new Set(personIds).size!==personIds.length||personIds.some(x=>!matched(x)), '人物代号须唯一且采用P1、P2等格式。');
    add(f.persons.some(x=>typeof x.location!=='string'||!x.location.trim()), '请为每名人物填写位置，或使用按顺序编号。');
    add(!TRI.includes(f.Foreign_Figure_Present),'请选择是否有额外人物或额外人形物体。');
    add(n>goal&&f.Foreign_Figure_Present==='no','已辨认人数超过目标人数，不能同时选择“无额外人物”。');
    const assignments=[];
    for(const target of p.targets) {
      const a=f.assignments[target.id];add(!matched(a)&&!['uncertain','not_applicable'].includes(a),`请完成目标${target.id}的人物对应。`);
      if(matched(a)){assignments.push(a);add(!personIds.includes(a),`目标${target.id}指向未列出的人物。`);}
      add(count===goal&&a==='not_applicable',`明确人数等于目标人数时，目标${target.id}身份不明应保留未定，不能记人物结构缺失。`);
      add(count===0&&a!=='not_applicable',`明确无人时，目标${target.id}应为人物结构缺失。`);
      for(const attr of target.attributes){const v=f.attributes[attr.key];add(!FOUR.includes(v),`请完成${target.id}：${attr.label||attr.key}。`);add(matched(a)&&v==='not_applicable',`${target.id}已对应可见人物，其属性不能记不适用。`);add(a==='uncertain'&&v!=='uncertain',`${target.id}身份未定时，其属性应为未定。`);add(a==='not_applicable'&&v!=='not_applicable',`${target.id}人物结构缺失时，其属性应为不适用。`);}
    }
    add(new Set(assignments).size!==assignments.length,'不同目标不能对应同一人物。');
    if(isC1(t)) {
      const s=f.Spatial_Relationship,b=f.Background_Between;
      add(!SPATIAL.includes(s),'请完成人物空间关系。');add(!FOUR.includes(b),'请完成人物之间的背景观察。');
      add((s==='not_applicable')!==(b==='not_applicable'),'空间关系与背景对同一人物对具有相同适用性，不能一项不适用而另一项适用。');
      add(count===0&&(s!=='not_applicable'||b!=='not_applicable'),'明确无人时，两项空间字段应为不适用。');
      add(count===2&&(s==='not_applicable'||b==='not_applicable'),'恰有两名可辨认人物时，空间字段不能记不适用。');
      const pairMatched=p.targets.every(x=>matched(f.assignments[x.id]));
      add(count>2&&!pairMatched&&(s!=='uncertain'||b!=='uncertain'),'多于两人且目标人物对不明确时，两项空间字段应为未定。');
      add(count>2&&pairMatched&&(s==='not_applicable'||b==='not_applicable'),'目标人物对已明确存在，空间字段不能记不适用。');
      add(['separated','adjacent'].includes(s)&&f.persons.length<2,'分离或接触关系需要列出两个可辨认人物。');
      add(f.persons.length>=2&&(s==='not_applicable'||b==='not_applicable'),'已列出至少两名人物时，空间关系与背景不能记不适用。');
      add(f.persons.length>2&&!pairMatched&&(s!=='uncertain'||b!=='uncertain'),'已列出多于两人且目标人物对不明确时，两项空间字段应为未定。');
      if(count===1&&s==='not_applicable'){const pattern=p.targets.map(x=>matched(f.assignments[x.id])?'matched':f.assignments[x.id]).sort();add(stable(pattern)!==stable(['matched','not_applicable'])&&stable(pattern)!==stable(['uncertain','uncertain']),'一名正常人物的身份应为一方明确对应、另一方缺失，或两方身份均未定。');}
      // Count=1 does not force NA: original rules allow visible merged structures.
    }
    return [...new Set(e)];
  }
  function leakageErrors(f,p){if(!plain(f)||!plain(f.leakage))return['泄漏表单结构无效。'];return leakageFields(p).filter(x=>!TRI.includes(f.leakage[x.key])).map(x=>'请完成：'+x.label);}
  const obsValue=value=>({value});
  function unlinedObservation(f,p,t) {
    const o={Visible_Persons:clone(f.persons),Character_Count:obsValue(f.Character_Count==='uncertain'?null:integer(f.Character_Count)),Foreign_Figure_Present:obsValue(f.Foreign_Figure_Present),Target_Assignment:{}};
    for(const x of p.targets){const a=f.assignments[x.id];o.Target_Assignment[x.id]={status:matched(a)?'matched':a,person_id:matched(a)?a:null};for(const a of x.attributes)o[a.key]=obsValue(f.attributes[a.key]);}
    if(isC1(t)){o.Spatial_Relationship=obsValue(f.Spatial_Relationship);o.Background_Between=obsValue(f.Background_Between);}return o;
  }
  function leakageObservation(f,p){return Object.fromEntries(leakageFields(p).map(x=>[x.key,obsValue(f.leakage[x.key])]));}
  function requireReady(r,which){if(r.image_status[which]!=='ready')throw Error(which==='reference'?'参考线副本尚未正常载入。':'无线图尚未正常载入。');}
  function lockUnlined(record,p,t,at) {
    if(t.scope!=='full'||!isC2(t))throw Error('本题没有两阶段锁定步骤。');
    if(record.unlined_initial||record.initial)throw Error('无线阶段初次答案已保存，不能覆盖；如需更正请另存说明。');
    if(!isoDate(at))throw Error('确认时间无效。');requireReady(record,'unlined');
    const errors=unlinedErrors(record.draft,p,t);if(errors.length)throw Error(errors.join('\n'));
    const r=clone(record),form=unlinedForm(r.draft);r.unlined_initial={confirmed_at:at,form,observation:unlinedObservation(form,p,t)};return r;
  }
  function confirm(record,p,t,at) {
    if(record.initial)throw Error('本题初次答案已确认，不能覆盖；请另存更正说明。');if(!isoDate(at))throw Error('确认时间无效。');requireReady(record,'unlined');
    const errors=t.scope==='leakage_only'?leakageErrors(record.draft,p):isC2(t)?leakageErrors(record.draft,p):unlinedErrors(record.draft,p,t);if(errors.length)throw Error(errors.join('\n'));
    if(isC2(t))requireReady(record,'reference');if(t.scope==='full'&&isC2(t)&&!record.unlined_initial)throw Error('请先保存并锁定无线图阶段的初次答案。');
    const r=clone(record);let form,observation;
    if(t.scope==='leakage_only'){form={leakage:clone(r.draft.leakage),notes:clone(r.draft.notes||{})};observation=leakageObservation(form,p);}
    else if(isC2(t)){form=clone(r.unlined_initial.form);form.leakage=clone(r.draft.leakage);const leakNotes=Object.fromEntries(leakageFields(p).filter(x=>Object.hasOwn(r.draft.notes||{},x.key)).map(x=>[x.key,r.draft.notes[x.key]]));form.notes={...(form.notes||{}),...leakNotes};observation={...clone(r.unlined_initial.observation),...leakageObservation(form,p)};}
    else{form=unlinedForm(r.draft);observation=unlinedObservation(form,p,t);}
    r.initial={confirmed_at:at,form,observation};return r;
  }
  function addCorrection(record,note,at){if(!record.initial&&!record.unlined_initial)throw Error('请先保留初次答案；未确认时可直接修改草稿。');if(typeof note!=='string'||!note.trim())throw Error('请填写更正或补充说明。');if(!isoDate(at))throw Error('更正时间无效。');const r=clone(record);r.corrections.push({at,note:note.trim()});return r;}
  function setTechnical(record,kind,status,at){if(!['unlined','reference'].includes(kind)||!['not_loaded','ready','load_error','dimension_error'].includes(status))throw Error('图像技术状态无效。');const r=clone(record);if(r.image_status[kind]!==status){r.image_status[kind]=status;r.technical_events.push({at,kind,status});}return r;}
  function ensureRecord(r,t,p) {
    if(!plain(r)||r.task_id!==t.id||r.profile!==t.profile||r.scope!==t.scope||r.image_sha256!==t.image_sha256||r.reference_sha256!==referenceHash(t))throw Error('任务编号、范围、图像哈希或顺序不符。');
    if(!plain(r.draft)||!Array.isArray(r.corrections)||!Array.isArray(r.technical_events)||!plain(r.image_status))throw Error('答案或记录结构不完整。');
    const mapOfStrings=x=>plain(x)&&Object.values(x).every(v=>typeof v==='string');
    if(!mapOfStrings(r.draft.leakage)||!mapOfStrings(r.draft.notes))throw Error('草稿的泄漏字段或备注结构无效。');
    if(t.scope==='leakage_only'){
      if(Object.keys(r.draft).some(k=>!['leakage','notes'].includes(k)))throw Error('仅泄漏草稿中不能出现完整评价字段。');
    }else{
      if(!['Character_Count','listed_count','Foreign_Figure_Present','Spatial_Relationship','Background_Between'].every(k=>typeof r.draft[k]==='string')||!Array.isArray(r.draft.persons)||!mapOfStrings(r.draft.assignments)||!mapOfStrings(r.draft.attributes))throw Error('完整评价草稿结构无效。');
      if(r.draft.persons.some(x=>!plain(x)||!matched(x.person_id)||typeof x.location!=='string'))throw Error('草稿人物清单结构无效。');
    }
    if(!['unlined','reference'].every(k=>['not_loaded','ready','load_error','dimension_error'].includes(r.image_status[k])))throw Error('图像载入状态无效。');
    for(const e of r.technical_events)if(!plain(e)||!isoDate(e.at)||!['unlined','reference'].includes(e.kind)||!['not_loaded','ready','load_error','dimension_error'].includes(e.status))throw Error('技术事件留痕结构无效。');
    if(!['unlined_initial','initial'].every(k=>Object.hasOwn(r,k)&&(r[k]===null||plain(r[k]))))throw Error('初次记录结构无效。');
    if(r.unlined_initial){const u=r.unlined_initial;if(t.scope!=='full'||!isC2(t)||!isoDate(u.confirmed_at)||unlinedErrors(u.form,p,t).length||stable(u.observation)!==stable(unlinedObservation(u.form,p,t)))throw Error('无线阶段保存记录有空项或结构矛盾。');}
    if(r.initial){const i=r.initial;if(!isoDate(i.confirmed_at)||!plain(i.form)||!plain(i.observation))throw Error('确认记录无效。');
      if(t.scope==='leakage_only'){if(leakageErrors(i.form,p).length||stable(i.observation)!==stable(leakageObservation(i.form,p)))throw Error('泄漏初次记录与字段不符。');if(Object.keys(i.form).some(k=>!['leakage','notes'].includes(k)))throw Error('仅泄漏任务中出现完整评价字段。');}
      else if(isC2(t)){if(!r.unlined_initial||unlinedErrors(i.form,p,t).length||leakageErrors(i.form,p).length||stable(unlinedForm(i.form))!==stable(r.unlined_initial.form)||stable(unlinedObservation(i.form,p,t))!==stable(r.unlined_initial.observation)||stable(i.observation)!==stable({...r.unlined_initial.observation,...leakageObservation(i.form,p)}))throw Error('C2最终记录改变了锁定的无线阶段或泄漏记录不符。');if(Date.parse(i.confirmed_at)<Date.parse(r.unlined_initial.confirmed_at))throw Error('C2阶段时间顺序错误。');}
      else if(unlinedErrors(i.form,p,t).length||stable(i.observation)!==stable(unlinedObservation(i.form,p,t)))throw Error('完整评价初次记录有空项或结构矛盾。');
    }
    for(const c of r.corrections)if(!plain(c)||!isoDate(c.at)||typeof c.note!=='string'||!c.note.trim())throw Error('更正记录缺少时间或说明。');return r;
  }
  function checkImport(x,d,current=null) {
    validateData(d);
    if(!plain(x)||x.format!==FORMAT||x.instrument_version!==VERSION||x.package_id!==d.package_id||x.reviewer_id!==d.reviewer_id||x.source!=='HUMAN'||x.data_kind!=='REAL')throw Error('只能导入本材料包、同一研究者的进度文件。');
    if(stable(x.bindings)!==stable(d.bindings||{}))throw Error('材料绑定信息不一致。');if(typeof x.rules_read!=='boolean'||!Array.isArray(x.records)||x.records.length!==d.tasks.length)throw Error('记录数或规则确认字段不符。');
    x.records.forEach((r,i)=>{ensureRecord(r,d.tasks[i],profile(d,d.tasks[i]));if((r.initial||r.unlined_initial)&&!x.rules_read)throw Error('已确认答案但未记录阅读规则。');});
    if(current)for(let i=0;i<current.records.length;i++){const old=current.records[i],next=x.records[i];for(const key of ['unlined_initial','initial'])if(old[key]&&stable(old[key])!==stable(next[key]))throw Error('导入会覆盖或删除已保存的初次答案，已拒绝；请保留两份文件交负责人核对。');if(old.corrections.length>next.corrections.length||stable(old.corrections)!==stable(next.corrections.slice(0,old.corrections.length)))throw Error('导入会覆盖更正历史，已拒绝。');if(old.technical_events.length>next.technical_events.length||stable(old.technical_events)!==stable(next.technical_events.slice(0,old.technical_events.length)))throw Error('导入会覆盖技术事件留痕，已拒绝；请保留两份文件。');}
    return clone(x);
  }
  const api={VERSION,FORMAT,TRI,FOUR,SPATIAL,clone,stable,integer,matched,attrFields,expectedCount,isC2,isC1,referenceHash,leakageFields,profile,validateData,blankForm,newRecord,newState,listedCount,resizePersons,invalidatePersonDependents,editDraft,unlinedForm,unlinedErrors,leakageErrors,unlinedObservation,leakageObservation,lockUnlined,confirm,addCorrection,setTechnical,checkImport};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.ReviewCore=api;
})(typeof window==='undefined'?globalThis:window);
