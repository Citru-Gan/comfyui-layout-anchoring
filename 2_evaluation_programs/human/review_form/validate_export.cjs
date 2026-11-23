'use strict';
// Structural checks only. Never derives endpoints, agreement rates or tests.
const fs=require('fs'),path=require('path'),crypto=require('crypto');
const root=__dirname,Core=require('./app/core.js');
const [reviewer,file]=process.argv.slice(2);
if(!['R1','R2'].includes(reviewer)||!file){console.error('Usage: node validate_export.cjs R1|R2 path_to_export.json');process.exit(2);}
try{
 const data=JSON.parse(fs.readFileSync(path.join(root,'Reviewer_'+reviewer,'data.json'),'utf8'));
 const bytes=fs.readFileSync(file),answer=JSON.parse(bytes.toString('utf8').replace(/^\uFEFF/,''));
 const state=Core.checkImport(answer,data);
 const completed=state.records.filter(x=>x.initial).length;
 const locked=state.records.filter(x=>x.unlined_initial).length;
 const result={status:completed===47?'structure_valid_complete':'structure_valid_incomplete',reviewer,
  export_sha256:crypto.createHash('sha256').update(bytes).digest('hex'),package_id:state.package_id,
  tasks:state.records.length,confirmed:completed,unlined_locked:locked,
  pending:state.records.filter(x=>!x.initial).map(x=>x.task_id),
  corrections:state.records.reduce((n,x)=>n+x.corrections.length,0),
  technical_events:state.records.reduce((n,x)=>n+x.technical_events.length,0),
  raw_file_modified:false,endpoints_computed:false,statistics_computed:false};
 console.log(JSON.stringify(result,null,2));
}catch(e){console.error(JSON.stringify({status:'needs_review',message:e.message,raw_file_modified:false}));process.exit(1);}
