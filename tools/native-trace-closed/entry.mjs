import {spawn} from 'node:child_process';
import {lstatSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {admit,check,dir,exact,fixedWrite,git,json} from './protocol.mjs';
import {validPrefetch,expectedPrefetchDenials} from './prefetch.mjs';
import {validNative,safeAfterNative,expectedNativeDenials} from './native.mjs';
import {validDenialReceipt} from './private-denials.mjs';
const file='native-trace-final.json';
const stages=['START','EVENT','SOURCE','UNITS','CONSUME','BINARY','FONT','PREFETCH','COMPLETE'];
const binary='/opt/google/chrome/chrome';
const fresh=()=>({kind:'CLOSED_NATIVE_TRACE_V1',scope:null,stage:'START',prefetch:null,font:null,
  closed_passed:false,score_adopted:false});
function checkScope(s){return s===null || exact(s,['sha','run','attempt'])&&/^[0-9a-f]{40}$/.test(s.sha)&&
  typeof s.run==='string'&&/^[1-9][0-9]{0,23}$/.test(s.run)&&s.attempt===1;}
export function compatible(p,n){
  return !!p.chrome && !!p.binary_sha256 && n.chrome===p.chrome && n.sha256===p.binary_sha256;
}
function projection(report,validator){
  return exact(report,['cell','denials'])&&validator(report.cell)&&validDenialReceipt(report.denials);
}
export function corroborated(report,expected){
  const r=report.denials;
  return !!expected && r.status==='COMPLETE' && r.removed===true &&
    ['HTTP','CONNECT','UPGRADE','CDP'].every(key=>Number.isSafeInteger(expected[key])&&r[key.toLowerCase()]===expected[key]);
}
export function allowIndependentPrefetch(f){
  return projection(f,validNative) && corroborated(f,expectedNativeDenials(f.cell)) && safeAfterNative(f.cell);
}
export function valid(v){
  if(!exact(v,Object.keys(fresh())) || v.kind!==fresh().kind || v.score_adopted!==false ||
    !stages.includes(v.stage)|| !checkScope(v.scope)|| typeof v.closed_passed!=='boolean')return false;
  const f=v.font,p=v.prefetch;
  if(f!==null && (!v.scope||!projection(f,validNative)||!['FONT','PREFETCH','COMPLETE'].includes(v.stage)))return false;
  if(p!==null && (!f||!allowIndependentPrefetch(f)||!projection(p,validPrefetch)||!['PREFETCH','COMPLETE'].includes(v.stage)))return false;
  if(v.stage==='COMPLETE' && (!p||!f))return false;
  const passed=!!(p?.cell.passed && f?.cell.passed && compatible(p.cell,f.cell) &&
    corroborated(p,expectedPrefetchDenials(p.cell)) && corroborated(f,expectedNativeDenials(f.cell)));
  return v.stage==='COMPLETE'?v.closed_passed===passed:!v.closed_passed;
}
const wait=ms=>new Promise(r=>setTimeout(r,ms));
function groupGone(pid){
  try {process.kill(-pid,0);return false;}catch(e){return e.code==='ESRCH';}
}
export async function isolated(phase){
  check(['PREFETCH','FONT'].includes(phase));
  const home=mkdtempSync(join(tmpdir(),'pb-closed-control-'));
  let child,timer,expired=false;
  try {
    child=spawn(process.execPath,['--unhandled-rejections=strict',dir+'child.mjs',phase],{detached:true,
      env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8',HOME:home,TMPDIR:home,CHROME_PATH:binary},stdio:'ignore'});
    const code=await new Promise((resolveCode,reject)=>{
      child.once('error',reject);child.once('exit',resolveCode);
      timer=setTimeout(()=>{expired=true;if(child.pid)try{process.kill(-child.pid,'SIGKILL');}catch{}},phase==='FONT'?125000:65000);
    });
    clearTimeout(timer);
    for(let n=0;n<10 && !groupGone(child.pid);n++)await wait(50);
    check(!expired && code===0 && groupGone(child.pid));
    return json(join(home,'receipt.json'));
  } finally {
    clearTimeout(timer);
    if(child?.pid&&!groupGone(child.pid)){try{process.kill(-child.pid,'SIGKILL');}catch{}}
    rmSync(home,{recursive:true,force:true});
  }
}
export async function main({admission=admit,binaryReady=()=>lstatSync(binary).isFile(),run=isolated,checkpoint=v=>fixedWrite('native-trace-cell.json',v),write=v=>fixedWrite(file,v)}={}){
  const v=fresh();
  try{
    v.scope=admission(process.env,s=>{check(stages.includes(s));v.stage=s;});
    v.stage='BINARY';check(binaryReady());
    v.stage='FONT';const f=await run('FONT');check(projection(f,validNative));v.font=f;
    check(valid(v));checkpoint(v);check(allowIndependentPrefetch(f));
    v.stage='PREFETCH';const p=await run('PREFETCH');check(projection(p,validPrefetch));v.prefetch=p;
    v.stage='COMPLETE';v.closed_passed=p.cell.passed&&f.cell.passed&&compatible(p.cell,f.cell)&&corroborated(p,expectedPrefetchDenials(p.cell));
  }catch{/* Persist only the last fixed stage and validated receipts. */}
  check(valid(v));write(v);return v.closed_passed;
}
export function publish(env=process.env){
  let v=fresh();
  for(const path of [file,'native-trace-cell.json'])try{const candidate=json(path);check(valid(candidate));
    if(candidate.scope)check(candidate.scope.sha===git('rev-parse','HEAD')&&candidate.scope.sha===env.GITHUB_SHA&&
      candidate.scope.run===env.GITHUB_RUN_ID&&env.GITHUB_RUN_ATTEMPT==='1');
    v=candidate;break;
  }catch{/* Missing or untrusted sidecar is a fixed pending record. */}
  fixedWrite('native-trace-public.json',v);console.log(JSON.stringify(v));return v;
}
if(resolve(process.argv[1]||'.')===fileURLToPath(import.meta.url)){
  try{check(process.argv.length===3);if(process.argv[2]==='--closed')process.exitCode=await main()?0:1;
    else if(process.argv[2]==='--publish')publish();else process.exitCode=1;
  }catch{process.exitCode=1;}
}
