(function (root) {
  'use strict';
  const TRI = ['yes', 'no', 'uncertain'];
  const FOUR = [...TRI, 'not_applicable'];
  const LOCATIONS = {left:'左侧',center:'中间',right:'右侧',upper_left:'左上',upper:'上方',upper_right:'右上',lower_left:'左下',lower:'下方',lower_right:'右下',foreground:'前景',background:'后景',whole:'画面中央或主体位置'};
  const integer = v => typeof v === 'string' && /^(0|[1-9][0-9]*)$/.test(v) && Number.isSafeInteger(Number(v)) ? Number(v) : null;
  const matched = v => typeof v === 'string' && /^P[1-9][0-9]*$/.test(v);
  const attrFields = p => p.targets.flatMap(t => t.attributes.map(a => a.key));
  const leakFields = p => (p.leakage || []).map(a => a.key);
  const personCount = f => integer(f.Character_Count === 'uncertain' ? f.listed_count : f.Character_Count);
  function location(f, i, n) {
    if (f.layout === 'left_to_right') return `从左到右第${i}人（共${n}人）`;
    if (f.layout === 'top_to_bottom') return `从上到下第${i}人（共${n}人）`;
    if (f.layout === 'row_major') return `从上到下分行、每行从左到右，顺序第${i}人（共${n}人）`;
    return f.layout === 'custom' ? (LOCATIONS[f[`P${i}_location`]] || '') : '';
  }
  function observation(f, p) {
    const n = personCount(f) || 0;
    const o = {Visible_Persons:Array.from({length:n},(_,i)=>({person_id:`P${i+1}`,location:location(f,i+1,n)})),Character_Count:{value:f.Character_Count==='uncertain'?null:(integer(f.Character_Count)??'')},Foreign_Figure_Present:{value:f.Foreign_Figure_Present||''},Target_Assignment:{}};
    for (const t of p.targets) {
      const v = f[t.id+'_assignment'] || '';
      o.Target_Assignment[t.id] = {status:matched(v)?'matched':v,person_id:matched(v)?v:null};
    }
    for (const k of [...attrFields(p),...leakFields(p)]) o[k] = {value:f[k] || ''};
    return o;
  }
  function errors(f, p) {
    const e = [], n = personCount(f), count = integer(f.Character_Count), target = p.target_count;
    const add = (condition, message) => {if(condition)e.push(message);};
    if (!f || typeof f!=='object' || Array.isArray(f)) return ['记录结构无效'];
    add(!Object.values(f).every(v=>typeof v==='string'),'表单选项必须为字符串');
    const keys = new Set(['Character_Count','listed_count','layout','Foreign_Figure_Present',...p.targets.map(t=>t.id+'_assignment'),...attrFields(p),...leakFields(p)]);
    for(const k of Object.keys(f)) add(!keys.has(k)&&!/^P[1-9][0-9]*_location$/.test(k),'存在本任务未设置的字段：'+k);
    add(f.Character_Count!=='uncertain'&&count===null,'请选择确切人数或“人数无法确定”');
    add(f.Character_Count==='uncertain'&&n===null,'请选择目前能分别辨认的人物数量');
    if (n>0) {
      add(!['left_to_right','top_to_bottom','row_major','custom'].includes(f.layout),'请选择用于指认人物的排列方式');
      if(f.layout==='custom') {
        const positions=Array.from({length:n},(_,i)=>f[`P${i+1}_location`]);
        add(positions.some(x=>!Object.hasOwn(LOCATIONS,x)),'请选择每个人物的位置');
        add(new Set(positions).size!==positions.length,'自定义位置应能区分每个人；可改用分行顺序');
      }
    }
    add(!TRI.includes(f.Foreign_Figure_Present),'请选择额外人物或人形物体是否存在');
    add(n>target&&f.Foreign_Figure_Present==='no','可辨认人物已超过目标人数，不能选“无额外人物”');
    const assigned=[];
    for(const t of p.targets) {
      const a=f[t.id+'_assignment'];
      add(!matched(a)&&!['uncertain','not_applicable'].includes(a),`请选择${t.id}对应人物、身份未定或结构缺失`);
      if(matched(a)) {assigned.push(a);add(Number(a.slice(1))>(n||0),`${t.id}指向的人物不在已列人物清单中`);}
      add(count===target&&a==='not_applicable',`人数正好为${target}时，${t.id}身份不明不能记为人物结构缺失`);
      add(count===0&&a!=='not_applicable',`明确无人物时，${t.id}目标结构应为不适用`);
      for(const field of t.attributes) {
        const v=f[field.key],label=`${t.id} · ${field.label}`;
        add(!FOUR.includes(v),`请完成${label}`);
        add(matched(a)&&v==='not_applicable',`${label}：人物对应明确时不能不适用`);
        add(a==='uncertain'&&v!=='uncertain',`${label}：身份未定时应选择无法判断`);
        add(a==='not_applicable'&&v!=='not_applicable',`${label}：目标人物结构缺失时应选择不适用`);
      }
    }
    add(new Set(assigned).size!==assigned.length,'不同目标不能指向同一个人物');
    for(const field of p.leakage||[]) add(!TRI.includes(f[field.key]),`请完成区域观察：${field.label}（不能不适用）`);
    return [...new Set(e)];
  }
  function editForm(form,key,value,p) {
    const f={...form}; if(f[key]===value)return f;
    f[key]=value;
    if(['Character_Count','listed_count','layout'].includes(key)||/^P[1-9][0-9]*_location$/.test(key)) {
      for(const t of p.targets)delete f[t.id+'_assignment'];
      for(const k of attrFields(p))delete f[k];
      if(['Character_Count','listed_count'].includes(key)) {
        delete f.layout;delete f.Foreign_Figure_Present;
        for(const k of Object.keys(f))if(/^P[1-9][0-9]*_location$/.test(k))delete f[k];
        if(key==='Character_Count')delete f.listed_count;
      }
      // Region observations concern visible features, independently of identity/count.
    } else {
      const t=p.targets.find(t=>key===t.id+'_assignment');
      if(t)for(const a of t.attributes)delete f[a.key];
    }
    return f;
  }
  function stable(v) {
    if(Array.isArray(v))return '['+v.map(stable).join(',')+']';
    if(v&&typeof v==='object')return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+stable(v[k])).join(',')+'}';
    return JSON.stringify(v);
  }
  function checkImport(x,d) {
    if(!x||x.format!==d.format||x.instrument_version!=='human-choice-70-v1'||x.package_id!==d.package_id||x.reviewer_id!==d.reviewer_id||x.source!=='HUMAN'||x.data_kind!=='REAL')throw Error('只能恢复本套问卷、同一研究者的进度文件；不能导入旧版或其他人的记录。');
    if(stable(x.bindings)!==stable(d.bindings))throw Error('判据或输入清单的哈希不一致');
    if(typeof x.rules_read!=='boolean'||!Array.isArray(x.records)||x.records.length!==d.items.length)throw Error('记录数量或判据确认状态不符');
    x.records.forEach((r,i)=>{
      const item=d.items[i],p=d.profiles[item.profile];
      if(!r||r.image_id!==item.image_id||r.image_sha256!==item.image_sha256)throw Error('图像ID、顺序或哈希不一致');
      if(!['draft','complete'].includes(r.status)||!r.form||typeof r.form!=='object'||Array.isArray(r.form)||!Object.values(r.form).every(v=>typeof v==='string')||!Array.isArray(r.history)||!Array.isArray(r.technical_events))throw Error('表单或历史记录结构无效');
      if(!['not_loaded','ready','image_load_error','image_dimension_error'].includes(r.image_status))throw Error('图像载入状态无效');
      if(r.status==='complete') {
        if(!x.rules_read||r.image_status!=='ready'||errors(r.form,p).length||typeof r.confirmed_at!=='string'||!Number.isFinite(Date.parse(r.confirmed_at)))throw Error(`第${i+1}张已确认记录含空项、逻辑冲突或未载入图像`);
        const o=observation(r.form,p),last=r.history[r.history.length-1];
        if(!last||last.confirmed_at!==r.confirmed_at||stable(last.observation)!==stable(o)||stable(r.observation)!==stable(o))throw Error('表单、观察记录与最后确认历史不一致');
      }
    });
    return x;
  }
  function derive(f,p) {
    if(errors(f,p).length)throw Error('结构不完整或存在冲突，不能计算端点');
    const count=integer(f.Character_Count),foreign=f.Foreign_Figure_Present;
    const composition=(count!==null&&count!==p.target_count)||foreign==='yes'?'invalid':count===p.target_count&&foreign==='no'?'valid':'uncertain';
    const gate=composition==='invalid'?'not_applicable':composition==='uncertain'?'uncertain':null;
    const values=attrFields(p).map(k=>f[k]);
    const attribute=gate??(values.includes('no')?0:(p.targets.every(t=>matched(f[t.id+'_assignment']))&&values.every(v=>v==='yes')?1:'uncertain'));
    const or=vs=>vs.includes('yes')?1:vs.every(v=>v==='no')?0:'uncertain';
    const result={composition,attribute_success:attribute};
    if(leakFields(p).length) {
      const x=(p.leakage||[]).filter(k=>k.region==='Y').map(k=>f[k.key]);
      const y=(p.leakage||[]).filter(k=>k.region==='X').map(k=>f[k.key]);
      result.leakage_X_to_Y=gate??or(x);result.leakage_Y_to_X=gate??or(y);
      result.leakage=gate??or([...x,...y]);
    }
    return result;
  }
  function csv(x,d) {
    checkImport(x,d);
    const all=new Set();d.items.forEach(i=>{const p=d.profiles[i.profile];p.targets.forEach(t=>all.add(t.id+'_assignment'));attrFields(p).forEach(k=>all.add(k));leakFields(p).forEach(k=>all.add(k));});
    const cols=['reviewer_id','image_id','image_sha256','status','image_status','profile','confirmed_at','Character_Count','Foreign_Figure_Present','Visible_Persons',...all,'composition','attribute_success','leakage_X_to_Y','leakage_Y_to_X','leakage'];
    const q=v=>{let s=v===undefined?'':v===null?'null':String(v);if(/^[=+@-]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
    const rows=x.records.map((r,i)=>{
      const item=d.items[i],p=d.profiles[item.profile],row={reviewer_id:x.reviewer_id,image_id:r.image_id,image_sha256:r.image_sha256,status:r.status,image_status:r.image_status,profile:item.profile,confirmed_at:r.confirmed_at||''};
      if(r.status==='complete') {
        const o=observation(r.form,p);row.Character_Count=o.Character_Count.value;row.Foreign_Figure_Present=o.Foreign_Figure_Present.value;row.Visible_Persons=JSON.stringify(o.Visible_Persons);
        for(const k of all)if(Object.hasOwn(r.form,k))row[k]=r.form[k];Object.assign(row,derive(r.form,p));
      }
      return cols.map(k=>q(row[k])).join(',');
    });
    return '\ufeff'+[cols.map(q).join(','),...rows].join('\r\n');
  }
  const api={LOCATIONS,attrFields,leakFields,personCount,location,observation,errors,editForm,checkImport,derive,csv,stable};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.H70Core=api;
})(typeof window==='undefined'?globalThis:window);
