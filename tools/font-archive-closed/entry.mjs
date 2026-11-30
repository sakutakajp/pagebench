import {spawnSync} from 'node:child_process';
import {mkdtempSync,writeFileSync,readFileSync,rmSync,renameSync,realpathSync,statSync,lstatSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {admit,check,identity,DIR} from './admit.mjs';
import {VERSIONS} from './model.mjs';
import {hashes,receipt,complete,reproduced,project,setupCodes} from './result.mjs';

import {beforeProbe,runBoundary} from './probe.mjs';

const stateFile='cft-private-status.json';
function atomic(path,data){
  const text=JSON.stringify(data);
  check(text.length<=65536);
  writeFileSync(path+'.tmp',text,{mode:0o600,flag:'wx'});renameSync(path+'.tmp',path);
  check(readFileSync(path,'utf8')===text);
}
function worker(op,version,root,args=[]){
  const r=spawnSync('/usr/bin/python3',['-IB',resolve(DIR,'worker.py'),op,version,root,...args],
    {env:{PATH:'/usr/bin:/bin'},encoding:'utf8',stdio:['ignore','pipe','ignore'],maxBuffer:65536,
     timeout:op==='prepare'?185000:240000,killSignal:'SIGKILL'});
  check(r.status===0 && !r.signal && !r.error);return JSON.parse(r.stdout);
}
export function execute(env=process.env){
  const raw={scope:null,phase:'ADMISSION',storage:'NOT_CREATED',image:env.ImageVersion,copies:[]};
  let root;
  const save=()=>atomic(stateFile,raw);
  try{
    raw.scope=identity(env);save();
    const s=admit(env,'cft-consumed.json');
    raw.phase='RUNNER_STORAGE';save();
    const temp=env.RUNNER_TEMP;
    check(temp && realpathSync(temp)===temp && statSync(temp).isDirectory());
    root=mkdtempSync(join(temp,'pb-cft-'));raw.storage='UNKNOWN';
    raw.phase='BWRAP_SETUP';save();
    const setup=spawnSync('/usr/bin/python3',['-IB',resolve(DIR,'package_setup.py')],{
      env:{PATH:'/usr/bin:/bin',TMPDIR:root},encoding:'utf8',stdio:['ignore','pipe','ignore'],
      maxBuffer:256,timeout:90000,killSignal:'SIGKILL'
    });
    const label=setupCodes.find(v=>setup.stdout===v+'\n');
    const positive=label==='PLACED_VERIFIED'||label==='EXISTING_VERIFIED';
    raw.package_status=!setup.signal&&!setup.error&&label&&setup.status===(positive?0:1)?label:'UNKNOWN';
    check(positive && raw.package_status===label);
    raw.phase='RUNNER_ISOLATION';raw.probe=beforeProbe();save();
    check(runBoundary(VERSIONS[0],root,process.execPath,value=>{raw.probe=value;}));
    for(const [i,version] of VERSIONS.entries()){
      const suffix=i?'88':'36';
      raw.phase='PREPARE_'+suffix;save();
      const h=hashes(worker('prepare',version,root));
      const part={hashes:h,result:null};raw.copies.push(part);
      raw.phase='CLOSED_'+suffix;save();
      part.result=receipt(worker('closed',version,root,[process.execPath,h.binary,JSON.stringify(s)]),s,i,h);
      if(!complete(part.result)){raw.phase=i?'CANDIDATE_INCOMPLETE':'BASELINE_INCOMPLETE';break;}
      if(!i&&!reproduced(part.result)){raw.phase='BASELINE_NOT_REPRODUCED';break;}
      if(i)raw.phase='COMPARED';
    }
  }catch{/* keep the first unfinished phase; diagnostics never grant admission */}
  finally{
    if(root)try{rmSync(root,{recursive:true});raw.storage='REMOVED';}catch{raw.phase='CLEANUP_UNCONFIRMED';}
    save();
  }
  return project(raw,raw.scope).phase==='COMPARED';
}
export function publish(env=process.env){
  let raw={},s=null;
  try{s=identity(env);const st=lstatSync(stateFile);check(st.isFile() && st.size<=65536);raw=JSON.parse(readFileSync(stateFile));}catch{}
  const fixed=project(raw,s);atomic('cft-fixed.json',fixed);console.log(JSON.stringify(fixed));
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  try{
    if(process.argv.length!==3)throw Error();
    if(process.argv[2]==='--closed-once')process.exitCode=execute()?0:1;
    else if(process.argv[2]==='--publish')publish();
    else throw Error();
  }catch{process.exitCode=1;}
}

