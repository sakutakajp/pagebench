import {spawn} from 'node:child_process';
import {lstatSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {admit,check,dir,exact,fixedWrite,git,json} from './protocol.mjs';
import {validPrefetch} from './prefetch.mjs';
import {validateFontReceipt,safeNextFont} from './native.mjs';
const file='mobile-font-final.json';
const stages=['START','EVENT','SOURCE','UNITS','CONSUME','BINARY','FONT','PREFETCH','COMPLETE'];
const binary='/opt/google/chrome/chrome';
const fresh=()=>({kind:'CLOSED_MOBILE_COMPARISON_V1',scope:null,stage:'START',prefetch:null,font:null,
  comparison_complete:false,score_adopted:false});
function checkScope(s){return s===null || exact(s,['sha','run','attempt'])&&/^[0-9a-f]{40}$/.test(s.sha)&&
  typeof s.run==='string'&&/^[1-9][0-9]{0,23}$/.test(s.run)&&s.attempt===1;}
export function compatible(p,font){
  return typeof p.chrome==='string' && typeof p.binary_sha256==='string' &&
    font.cells.length===2 && font.cells.every(c=>c.chrome===p.chrome && c.sha256===p.binary_sha256);
}
export function valid(v){
  if(!exact(v,Object.keys(fresh())) || v.kind!==fresh().kind || v.score_adopted!==false ||
    !stages.includes(v.stage)|| !checkScope(v.scope)|| typeof v.comparison_complete!=='boolean')return false;
  if(v.prefetch!==null && (!v.scope||!validPrefetch(v.prefetch)||stages.indexOf(v.stage)<stages.indexOf('PREFETCH')))return false;
  if(v.font!==null && (!v.scope||!validateFontReceipt(v.font)||!['FONT','PREFETCH','COMPLETE'].includes(v.stage)))return false;
  if(v.prefetch!==null && (!v.font||!safeNextFont(v.font)))return false;
  if(v.stage==='COMPLETE' && (!v.prefetch||!v.font))return false;
  const complete=!!(v.prefetch?.passed && v.font?.passed && compatible(v.prefetch,v.font));
  return v.stage==='COMPLETE'?v.comparison_complete===complete:!v.comparison_complete;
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
      timer=setTimeout(()=>{expired=true;if(child.pid)try{process.kill(-child.pid,'SIGKILL');}catch{}},phase==='FONT'?230000:65000);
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
export async function main({admission=admit,binaryReady=()=>lstatSync(binary).isFile(),run=isolated,checkpoint=v=>fixedWrite('mobile-font-cell.json',v),write=v=>fixedWrite(file,v)}={}){
  const v=fresh();
  try{
    v.scope=admission(process.env,s=>{check(stages.includes(s));v.stage=s;});
    v.stage='BINARY';check(binaryReady());
    v.stage='FONT';const f=await run('FONT');check(validateFontReceipt(f));v.font=f;
    check(valid(v));checkpoint(v);check(safeNextFont(f));
    v.stage='PREFETCH';const p=await run('PREFETCH');check(validPrefetch(p));v.prefetch=p;
    v.stage='COMPLETE';v.comparison_complete=p.passed&&f.passed&&compatible(p,f);
  }catch{/* Persist only the last fixed stage and validated receipts. */}
  check(valid(v));write(v);return v.comparison_complete;
}
export function publish(env=process.env){
  let v=fresh();
  for(const path of [file,'mobile-font-cell.json'])try{const candidate=json(path);check(valid(candidate));
    if(candidate.scope)check(candidate.scope.sha===git('rev-parse','HEAD')&&candidate.scope.sha===env.GITHUB_SHA&&
      candidate.scope.run===env.GITHUB_RUN_ID&&env.GITHUB_RUN_ATTEMPT==='1');
    v=candidate;break;
  }catch{/* Missing or untrusted sidecar is a fixed pending record. */}
  fixedWrite('mobile-font-public.json',v);console.log(JSON.stringify(v));return v;
}
if(resolve(process.argv[1]||'.')===fileURLToPath(import.meta.url)){
  try{check(process.argv.length===3);if(process.argv[2]==='--closed')process.exitCode=await main()?0:1;
    else if(process.argv[2]==='--publish')publish();else process.exitCode=1;
  }catch{process.exitCode=1;}
}
