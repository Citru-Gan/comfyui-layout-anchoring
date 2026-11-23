'use strict';
(() => {
  const D=window.REVIEW_DATA,C=window.ReviewCore,$=id=>document.getElementById(id);
  const el=(tag,text,cls)=>{const x=document.createElement(tag);if(text!==undefined)x.textContent=text;if(cls)x.className=cls;return x;};
  try { C.validateData(D); } catch(e) { $('fatal').hidden=false;$('fatal').textContent=e.message;document.querySelector('main').hidden=true;return; }
  const KEY='HUMAN41:'+D.package_id+':'+D.reviewer_id,POS=KEY+':position',now=()=>new Date().toISOString();
  let state=C.newState(D),index=0,showReference=false,storageOK=true,activeSource='',loadingToken=0;
  const task=()=>D.tasks[index],p=()=>C.profile(D,task()),record=()=>state.records[index];
  const notice=s=>{$('notice').textContent=s;};
  function save(){try{localStorage.setItem(KEY,JSON.stringify(state));localStorage.setItem(POS,String(index));storageOK=true;}catch(e){storageOK=false;notice('浏览器未能保存进度，请导出JSON；关闭前务必保留文件。');}}
  function payload(){const out=C.clone(state);out.exported_at=now();return out;}
  function updateProgress(){const done=state.records.filter(r=>r.initial).length;$('progress').textContent=`${done} / ${D.tasks.length} 已确认`;$('position').textContent=`第 ${index+1} / ${D.tasks.length} 张`;$('jump').value=String(index);for(let i=0;i<D.tasks.length;i++)$('jump').options[i].text=(state.records[i].initial?'✓ ':'')+`第 ${i+1} 张`;$('prev').disabled=index===0;$('next').disabled=index===D.tasks.length-1;$('rulesRead').checked=state.rules_read;$('rulesRead').disabled=state.records.some(r=>r.initial||r.unlined_initial);}
  function setDraft(path,value,rerender=false){if(record().initial)return;if(record().unlined_initial&&path[0]!=='leakage'&&path[0]!=='notes')return;record().draft=C.editDraft(record().draft,path,value);$('confirmIndependent').checked=false;$('errors').textContent='';if(['Character_Count','listed_count','persons'].includes(path[0]))notice('人物数量或指认已改变，相关身份、属性及空间答案已清空，请重新核对。');save();if(rerender)renderFields();}
  const values={yes:'符合',no:'不符合',uncertain:'无法判断',not_applicable:'不适用（人物结构缺失）'};
  function selectField(parent,key,label,options,value,onchange,disabled=false,compact=false){const box=el('div',undefined,compact?'attribute-row':'field'),lab=el('label',label),input=el('select');input.id='field_'+key;lab.htmlFor=input.id;input.append(new Option('— 请选择 —',''));for(const [v,text]of options)input.append(new Option(text,v));input.value=value||'';input.disabled=disabled;input.onchange=()=>onchange(input.value);box.append(lab,input);parent.append(box);return box;}
  function radioField(parent,key,label,options,value,onchange,disabled=false){const box=el('fieldset',undefined,'field'),legend=el('legend',label),choices=el('div',undefined,'choices');for(const[v,txt]of options){const label=el('label',undefined,'choice'),input=el('input');input.type='radio';input.name=key;input.value=v;input.id='field_'+key+'_'+v;input.checked=value===v;input.disabled=disabled;input.onchange=()=>onchange(v);label.append(input,el('span',txt));choices.append(label);}box.append(legend,choices);parent.append(box);return box;}
  function textField(parent,key,label,value,onchange,disabled=false,placeholder=''){const box=el('div',undefined,'field'),lab=el('label',label),input=el('input');lab.htmlFor='field_'+key;input.id=lab.htmlFor;input.type='text';input.value=value||'';input.placeholder=placeholder;input.disabled=disabled;input.oninput=()=>onchange(input.value);box.append(lab,input);parent.append(box);return box;}
  function appendNotes(parent,key,label,form,readonly){const det=el('details'),summary=el('summary','补充可见证据（可选）');det.append(summary);textField(det,'note_'+key,label,form.notes?.[key],v=>setDraft(['notes',key],v),readonly,'可留空；只记录自己看到的事实。');parent.append(det);}
  function renderUnlined(parent,f,readonly=false) {
    const countBox=el('div',undefined,'field'),lab=el('label','图中可确认的独立人类人物总数'),row=el('div',undefined,'choices'),count=el('input');
    count.id='field_Character_Count';count.type='number';count.min='0';count.step='1';count.placeholder='请填写人数';count.value=f.Character_Count==='uncertain'?'':f.Character_Count;count.disabled=readonly||f.Character_Count==='uncertain';lab.htmlFor=count.id;count.onchange=()=>setDraft(['Character_Count'],count.value,true);
    const unknownLabel=el('label',undefined,'choice'),unknown=el('input');unknown.type='checkbox';unknown.id='field_count_uncertain';unknown.checked=f.Character_Count==='uncertain';unknown.disabled=readonly;unknown.onchange=()=>setDraft(['Character_Count'],unknown.checked?'uncertain':'',true);unknownLabel.append(unknown,el('span','人数无法确定'));row.append(count,unknownLabel);countBox.append(lab,row,el('small','局部入镜的可辨认人物也计数；人偶、雕像另记额外形象，不计入人类人数。'));parent.append(countBox);
    if(f.Character_Count==='uncertain'){const box=textField(parent,'listed_count','目前能分别辨认的人数',f.listed_count,v=>setDraft(['listed_count'],v),readonly,'填写非负整数');box.querySelector('input').onchange=()=>renderFields();}
    const personBox=el('div',undefined,'field');personBox.append(el('h3','可见人物清单'));
    if(!readonly){const bar=el('div',undefined,'choices');for(const[layout,label]of[['left_to_right','按从左到右编号'],['top_to_bottom','按从上到下编号'],['row_major','按分行顺序编号'],['custom','建立空位置表']]){const button=el('button',label);button.type='button';button.id='people_'+layout;button.onclick=()=>{try{record().draft=C.invalidatePersonDependents(C.resizePersons(record().draft,layout));save();renderFields();notice('已更新P编号；相关身份、属性与空间答案已清空，请按新指认重新核对。');}catch(e){$('errors').textContent=e.message;}};bar.append(button);}personBox.append(bar,el('p','P编号只指认画中人物，不决定目标身份。选择排序可减少输入，也可直接修改位置说明。','small'));}
    f.persons.forEach((person,i)=>{const row=el('div',undefined,'person-row'),label=el('label',person.person_id),input=el('input');input.type='text';input.id='person_'+person.person_id;label.htmlFor=input.id;input.value=person.location;input.placeholder='填写能区分该人物的位置';input.disabled=readonly;input.onchange=()=>setDraft(['persons',i,'location'],input.value,true);row.append(label,input);personBox.append(row);});parent.append(personBox);
    radioField(parent,'Foreign_Figure_Present','是否存在额外人物或额外人形物体？',[['yes','有'],['no','无'],['uncertain','无法判断']],f.Foreign_Figure_Present,v=>setDraft(['Foreign_Figure_Present'],v),readonly);
    parent.append(el('p','结合整个人物建立一对一对应，不按左右位置、单一发色或最多正确项强行配对。身份未定与人物结构确实缺失分别记录。','small'));
    for(const target of p().targets){const block=el('section',undefined,'target-block');block.append(el('h3','目标 '+target.id));const options=f.persons.map(x=>[x.person_id,x.person_id+' · '+(x.location||'位置待填')]);options.push(['uncertain','身份无法确定'],['not_applicable','目标人物结构确实缺失']);
      selectField(block,target.id+'_assignment','整体对应哪位人物？',options,f.assignments[target.id],v=>{const r=record();r.draft.assignments[target.id]=v;for(const a of target.attributes)delete r.draft.attributes[a.key];delete r.draft.notes[target.id+'_attributes'];if(C.isC1(task())){r.draft.Spatial_Relationship='';r.draft.Background_Between='';delete r.draft.notes.spatial;}save();renderFields();notice('身份对应已修改，请重新核对该目标属性及适用的人物关系。');},readonly);
      for(const attr of target.attributes){let options=C.FOUR.map(v=>[v,values[v]]);const assignment=f.assignments[target.id];if(C.matched(assignment))options=options.filter(x=>x[0]!=='not_applicable');else if(assignment==='uncertain')options=options.filter(x=>x[0]==='uncertain');else if(assignment==='not_applicable')options=options.filter(x=>x[0]==='not_applicable');else options=[];
        selectField(block,attr.key,attr.label||attr.expected||attr.key,options,f.attributes[attr.key],v=>setDraft(['attributes',attr.key],v),readonly||!assignment,true);
      }
      appendNotes(block,target.id+'_attributes','该人物属性的补充证据',f,readonly);parent.append(block);
    }
    if(C.isC1(task())){const block=el('section',undefined,'target-block');block.append(el('h3','人物关系与背景'));
      selectField(block,'Spatial_Relationship','同一人物对的空间关系',[['separated','分离'],['adjacent','相邻或接触'],['merged','融合'],['uncertain','无法判断'],['not_applicable','不适用：确实无双人物关系']],f.Spatial_Relationship,v=>setDraft(['Spatial_Relationship'],v),readonly);
      selectField(block,'Background_Between','人物相向轮廓之间是否有可辨认的空背景？',[['yes','有'],['no','无'],['uncertain','无法判断'],['not_applicable','不适用：确实无双人物关系']],f.Background_Between,v=>setDraft(['Background_Between'],v),readonly);
      block.append(el('p','人数1不自动决定空间字段：可见双人物融合结构按实际关系判断。背景和接触分别观察。','small'));appendNotes(block,'spatial','人物关系或背景的补充证据',f,readonly);parent.append(block);
    }
  }
  function renderLeakage(parent,f,readonly){parent.append(el('p','判断指定对象—颜色特征是否出现在对侧独占区，区域内任何人物均可提供该特征。共享区和并集外不计入；参考线颜色不属于图像对象。','stage-note'));
    for(const q of C.leakageFields(p())){selectField(parent,q.key,q.label,[['yes','有'],['no','没有'],['uncertain','无法判断']],f.leakage[q.key],v=>setDraft(['leakage',q.key],v),readonly,true);}
    const details=el('details');details.append(el('summary','边界或颜色证据说明（可选）'));for(const q of C.leakageFields(p()))textField(details,'note_'+q.key,q.label,f.notes?.[q.key],v=>setDraft(['notes',q.key],v),readonly);parent.append(details);
  }
  function renderFields(){const r=record(),t=task(),fields=$('fields');fields.replaceChildren();$('errors').textContent='';$('confirmIndependent').checked=false;const leakage=t.scope==='leakage_only'||!!r.unlined_initial;const done=!!r.initial;
    $('taskScope').textContent=t.scope==='leakage_only'?'仅补充区域特征观察':'完整观察记录';$('sectionTitle').textContent=done?'已保存初次答案':leakage?'区域特征观察':'人物与属性观察';
    $('stageNote').textContent=done?'初次答案已保留，以下只读。如需更正，在页末另存说明。':t.scope==='leakage_only'?'本题仅记录八项泄漏。不重做人数、身份和属性；不提供历史答案。':C.isC2(t)&&!r.unlined_initial?'先在无线图上完成并保存人物与属性。保存后才显示参考线，进入泄漏观察。':leakage?'无线阶段已锁定。可切回无线图检查线条遮挡，不能覆盖无线阶段初次答案。':'逐项选择；没有填写与主动选择“无法判断”分别记录。';
    if(leakage){if(t.scope==='full'){const details=el('details');details.append(el('summary','查看已锁定的无线阶段答案'));renderUnlined(details,r.unlined_initial.form,true);fields.append(details);}renderLeakage(fields,done?r.initial.form:r.draft,done);}else renderUnlined(fields,done?r.initial.form:r.draft,done);
    $('confirm').textContent=C.isC2(t)&&t.scope==='full'&&!r.unlined_initial?'保存无线阶段，进入参考线观察':'确认本题';$('confirm').disabled=done;$('confirmIndependent').disabled=done;$('saveDraft').disabled=done;
    $('correctionPanel').hidden=!(r.initial||r.unlined_initial);$('correctionHistory').replaceChildren();for(const c of r.corrections)$('correctionHistory').append(el('p',new Date(c.at).toLocaleString()+'\n'+c.note));
    updateImageControls();updateProgress();
  }
  function renderTargets(){const box=$('targets');box.replaceChildren();if(task().scope==='leakage_only')return;const table=el('table'),caption=el('caption',`目标要求：${C.expectedCount(p())} 名人物`);table.append(caption);for(const target of p().targets){const tr=el('tr');tr.append(el('th',target.id),el('td',target.attributes.map(a=>a.label||a.expected||a.key).join('；')));table.append(tr);}box.append(table);}
  function renderGeometry(){const box=$('geometry'),g=task().geometry||p().geometry,allowed=C.isC2(task())&&(task().scope==='leakage_only'||!!record().unlined_initial);box.hidden=!allowed;box.replaceChildren();if(!allowed||!g)return;
    box.append(el('strong','独占区坐标（512像素）'));for(const[k,label]of[['x_exclusive','X独占区'],['overlap','共享区'],['y_exclusive','Y独占区'],['unassigned','未分配区']])if(Array.isArray(g[k]))box.append(el('p',`${label}：${g[k][0]} ≤ x < ${g[k][1]}`));box.append(el('p','青色实线：X区域；品红虚线：Y区域。线条向框内缩进，彩线边缘不是数学边界；以此处原坐标为准。'));
  }
  function updateImageControls(){const allowed=C.isC2(task())&&(task().scope==='leakage_only'||!!record().unlined_initial);$('toggleReference').hidden=!allowed;if(!allowed)showReference=false;$('toggleReference').textContent=showReference?'切回无线图':'显示参考线';$('imageCaption').textContent=showReference?'参考线辅助副本':'无线评价图';renderGeometry();}
  function loadImage(){const t=task(),token=++loadingToken;updateImageControls();activeSource=showReference?'reference':'unlined';const kind=activeSource,src=showReference?t.reference_image:t.image;$('imageStatus').textContent='正在载入图像…';const img=$('image');
    img.onload=()=>{if(token!==loadingToken)return;const status=img.naturalWidth===512&&img.naturalHeight===512?'ready':'dimension_error';const r=record();if(status==='ready'&&r.image_status[kind]==='not_loaded'){r.image_status[kind]='ready';}else state.records[index]=C.setTechnical(r,kind,status,now());$('imageStatus').textContent=status==='ready'?'512 × 512 · 图像已载入':'尺寸异常，请保留进度并联系材料负责人。';save();};
    img.onerror=()=>{if(token!==loadingToken)return;state.records[index]=C.setTechnical(record(),kind,'load_error',now());$('imageStatus').textContent='图像无法载入；请完整解压并保留assets文件夹。';save();};img.src=src;
    // Leakage-only starts with the lined copy; also verify the unlined source exists.
    if(showReference&&record().image_status.unlined==='not_loaded'){const probe=new Image();probe.onload=()=>{if(token!==loadingToken)return;const status=probe.naturalWidth===512&&probe.naturalHeight===512?'ready':'dimension_error';if(status==='ready')record().image_status.unlined='ready';else state.records[index]=C.setTechnical(record(),'unlined',status,now());save();};probe.onerror=()=>{if(token!==loadingToken)return;state.records[index]=C.setTechnical(record(),'unlined','load_error',now());save();};probe.src=t.image;}
  }
  function show(){const t=task();showReference=C.isC2(t)&&(t.scope==='leakage_only'||!!record().unlined_initial);$('correctionNote').value='';renderTargets();renderFields();loadImage();try{localStorage.setItem(POS,String(index));}catch(e){/* Export remains available. */}}
  function go(i){index=Math.max(0,Math.min(D.tasks.length-1,i));show();}
  for(let i=0;i<D.tasks.length;i++)$('jump').append(new Option(`第 ${i+1} 张`,String(i)));
  $('reviewer').textContent='研究者 '+D.reviewer_id;$('prev').onclick=()=>go(index-1);$('next').onclick=()=>go(index+1);$('jump').onchange=()=>go(Number($('jump').value));
  $('unanswered').onclick=()=>{for(let n=1;n<=D.tasks.length;n++){const i=(index+n)%D.tasks.length;if(!state.records[i].initial){go(i);return;}}notice('全部题目已确认，请导出JSON。');};
  $('rulesRead').onchange=()=>{state.rules_read=$('rulesRead').checked;save();};$('saveDraft').onclick=()=>{save();if(storageOK)notice('草稿已保存在本浏览器；结束前请导出JSON备份。');};
  $('toggleReference').onclick=()=>{showReference=!showReference;loadImage();};
  $('confirm').onclick=()=>{try{if(!state.rules_read)throw Error('请先阅读并勾选完整判读规则。');if(!$('confirmIndependent').checked)throw Error('请勾选本阶段已独立核对。');const t=task();if(C.isC2(t)&&t.scope==='full'&&!record().unlined_initial){state.records[index]=C.lockUnlined(record(),p(),t,now());save();show();notice('无线阶段初次答案已保存并锁定。请完成参考线辅助的八项泄漏观察。');}else{state.records[index]=C.confirm(record(),p(),t,now());save();renderFields();notice('本题初次答案已确认。可继续下一张；结束前请导出JSON。');}}catch(e){$('errors').textContent=e.message;}};
  $('addCorrection').onclick=()=>{try{state.records[index]=C.addCorrection(record(),$('correctionNote').value,now());$('correctionNote').value='';save();renderFields();notice('补充说明已另存，初次答案未改变。');}catch(e){$('errors').textContent=e.message;}};
  $('enlarge').onclick=()=>{$('largeImage').src=$('image').src;$('imageDialog').showModal();};
  $('export').onclick=()=>{try{const out=C.checkImport(payload(),D);const complete=out.records.every(r=>r.initial),url=URL.createObjectURL(new Blob([JSON.stringify(out,null,2)],{type:'application/json'})),a=el('a');a.href=url;a.download=`H41_${D.reviewer_id}_${complete?'completed':'progress'}_${now().replace(/[:.]/g,'-')}.json`;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);notice('JSON已导出。请保留文件；可用于恢复进度或提交答卷。');}catch(e){notice('无法导出：'+e.message);}};
  $('import').onchange=async()=>{try{const file=$('import').files[0];if(!file)return;const next=C.checkImport(JSON.parse(await file.text()),D,state);if(!window.confirm('导入本研究者的进度？已确认的初次答案和历史不可被覆盖。未确认草稿如需保留，请先取消并导出。'))return;state=next;save();show();notice('进度已恢复，初次答案及历史已核对。');}catch(e){notice('无法导入：'+e.message);}finally{$('import').value='';}};
  let cached=null;
  try{cached=localStorage.getItem(KEY);if(cached){state=C.checkImport(JSON.parse(cached),D);const value=Number(localStorage.getItem(POS));if(Number.isInteger(value)&&value>=0&&value<D.tasks.length)index=value;notice('已恢复本研究者在本浏览器的进度。');}}
  catch(e){
    if(cached!==null){
      $('fatal').hidden=false;$('fatal').append(el('p','浏览器中已有进度未通过核对，已停止自动保存并保留原值。请下载原始恢复文件后交材料负责人核查；不要清理浏览器数据。'),el('p',e.message));
      const recovery=el('button','下载原始恢复JSON');recovery.id='downloadRecovery';recovery.type='button';recovery.onclick=()=>{const url=URL.createObjectURL(new Blob([cached],{type:'application/json'})),a=el('a');a.href=url;a.download=`H41_${D.reviewer_id}_unmodified_recovery_${now().replace(/[:.]/g,'-')}.json`;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);};$('fatal').append(recovery);
      document.querySelector('main').hidden=true;document.querySelector('nav').hidden=true;document.querySelector('.topbar').hidden=true;$('export').disabled=true;$('import').disabled=true;return;
    }
    storageOK=false;notice('浏览器未开放本地进度保存。可继续填写，但每次结束前必须导出JSON。');
  }
  window.ReviewUI={getState:()=>C.clone(state),getIndex:()=>index,storageKey:KEY};
  show();
})();
