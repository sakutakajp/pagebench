import {spawn} from 'node:child_process';
import {lstatSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {admit,check,dir,exact,fixedWrite,git,json} from './protocol.mjs';
import {validPrefetch,expectedPrefetchDenials} from './prefetch.mjs';
import {validDenialReceipt} from '../prefetch-contract-closed/private-denials.mjs';
const file='prefetch-fetch-final.json';
const stages=['START','EVENT','SOURCE','UNITS','CONSUME','BINARY','PREFETCH','COMPLETE'];
const binary='/opt/google/chrome/chrome';
const fresh=()=>({kind:'CLOSED_MARKED_FETCH_PREFETCH_V1',scope:null,stage:'START',prefetch:null,
  closed_passed:false,score_adopted:false});
function bound(s){
  return exact(s,['sha','run','attempt'])&&typeof s.sha==='string'&&/^[0-9a-f]{40}$/.test(s.sha)&&
    typeof s.run==='string'&&/^[1-9][0-9]{0,23}$/.test(s.run)&&s.attempt===1;
}
function projected(p){
  return exact(p,['cell','denials'])&&validPrefetch(p.cell)&&validDenialReceipt(p.denials);
}
export function corroborated(p){
  const wanted=expectedPrefetchDenials(p.cell),r=p.denials;
  return !!wanted&&r.status==='COMPLETE'&&r.removed===true&&
    ['HTTP','CONNECT','UPGRADE','CDP'].every(k=>r[k.toLowerCase()]===wanted[k]);
}
export function valid(v){
  if(!exact(v,Object.keys(fresh()))||v.kind!==fresh().kind||v.score_adopted!==false||
    !stages.includes(v.stage)||typeof v.closed_passed!=='boolean')return false;
  if(v.scope!==null&&!bound(v.scope))return false;
  if(v.stage==='COMPLETE')return bound(v.scope)&&projected(v.prefetch)&&
    v.closed_passed===(v.prefetch.cell.passed&&corroborated(v.prefetch));
  return v.prefetch===null&&!v.closed_passed&&
    (['BINARY','PREFETCH'].includes(v.stage)?bound(v.scope):v.scope===null);
}
const wait=ms=>new Promise(r=>setTimeout(r,ms));
function groupGone(pid){
  try {process.kill(-pid,0);return false;}catch(e){return e.code==='ESRCH';}
}
export async function isolated(phase){
  check(phase==='PREFETCH');
  const home=mkdtempSync(join(tmpdir(),'pb-closed-control-'));
  let child,timer,expired=false;
  try {
    child=spawn(process.execPath,['--unhandled-rejections=strict',dir+'child.mjs',phase],{detached:true,
      env:{PATH:'/usr/bin:/bin',LANG:'C.UTF-8',HOME:home,TMPDIR:home,CHROME_PATH:binary},stdio:'ignore'});
    const code=await new Promise((resolveCode,reject)=>{
      child.once('error',reject);child.once('exit',resolveCode);
      timer=setTimeout(()=>{expired=true;if(child.pid)try{process.kill(-child.pid,'SIGKILL');}catch{}},65000);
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
export async function main({admission=admit,binaryReady=()=>lstatSync(binary).isFile(),run=isolated,write=v=>fixedWrite(file,v)}={}){
  const v=fresh();
  try {
    const scope=admission(process.env,s=>{check(stages.includes(s));v.stage=s;});
    check(bound(scope));v.scope=scope;v.stage='BINARY';check(binaryReady());
    v.stage='PREFETCH';const p=await run('PREFETCH');check(projected(p));
    v.prefetch=p;v.stage='COMPLETE';v.closed_passed=p.cell.passed&&corroborated(p);
  }catch{/* Only the last completed fixed observations are published. */}
  check(valid(v));write(v);return v.closed_passed;
}
export function publish(env=process.env){
  let v=fresh();
  try{const candidate=json(file);check(valid(candidate));
    if(candidate.scope)check(candidate.scope.sha===git('rev-parse','HEAD')&&candidate.scope.sha===env.GITHUB_SHA&&
      candidate.scope.run===env.GITHUB_RUN_ID&&env.GITHUB_RUN_ATTEMPT==='1');
    v=candidate;
  }catch{/* Missing or untrusted sidecar is a fixed pending record. */}
  fixedWrite('prefetch-fetch-public.json',v);console.log(JSON.stringify(v));return v;
}
if(resolve(process.argv[1]||'.')===fileURLToPath(import.meta.url)){
  try{check(process.argv.length===3);if(process.argv[2]==='--closed')process.exitCode=await main()?0:1;
    else if(process.argv[2]==='--publish')publish();else process.exitCode=1;
  }catch{process.exitCode=1;}
}
