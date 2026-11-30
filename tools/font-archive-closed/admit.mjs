import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import {BASE,PLANNED_REF} from './model.mjs';
import {unitsValid} from '../font-ab-closed/admission.mjs';

export const DIR='tools/font-archive-closed';
export const SUBJECT='diagnostic: signed Ubuntu bwrap and closed CfT comparison once (20261130)';
export const WF='.github/workflows/font-archive-closed-once-20261130.yml';
export const git=(...args)=>execFileSync('/usr/bin/git',args,{env:{PATH:'/usr/bin:/bin',GIT_CONFIG_NOSYSTEM:'1',GIT_CONFIG_GLOBAL:'/dev/null'},stdio:['ignore','pipe','pipe'],encoding:'utf8',maxBuffer:4<<20}).trimEnd();
export const read=p=>JSON.parse(readFileSync(p));
export const sha256=p=>createHash('sha256').update(readFileSync(p)).digest('hex');
export function check(ok){if(!ok)throw Error('UNCONFIRMED');}
export function identity(e){
  check(e.GITHUB_ACTIONS==='true' && e.GITHUB_REPOSITORY==='sakutakajp/pagebench' &&
    e.GITHUB_REF===PLANNED_REF && e.GITHUB_EVENT_NAME==='push' && e.GITHUB_RUN_ATTEMPT==='1' &&
    /^[a-f0-9]{40}$/.test(e.GITHUB_SHA??'') && /^[1-9][0-9]{0,23}$/.test(e.GITHUB_RUN_ID??'') &&
    e.GITHUB_WORKFLOW_REF==='sakutakajp/pagebench/'+WF+'@'+PLANNED_REF && e.GITHUB_WORKFLOW_SHA===e.GITHUB_SHA &&
    !('GITHUB_TOKEN' in e || 'GH_TOKEN' in e));
  return {sha:e.GITHUB_SHA,run:e.GITHUB_RUN_ID,ref:PLANNED_REF,attempt:1};
}
export function eventOK(e,s){return e.created===true && e.forced===false && e.deleted===false &&
  e.ref===s.ref && e.before==='0'.repeat(40) && e.after===s.sha && e.head_commit?.id===s.sha &&
  e.head_commit.message===SUBJECT && e.repository?.full_name==='sakutakajp/pagebench';}

export const extraReceipt=(runtime,sha)=>({kind:'CFT_LOCAL_UNITS',runtime,sha,passed:true});
export function admit(env,consume){
  const s=identity(env);
  check(process.version==='v22.19.0' && process.platform==='linux' && process.arch==='x64' &&
    env.PB_HOSTED_RUNNER==='github-hosted' && env.RUNNER_OS==='Linux' && env.RUNNER_ARCH==='X64' && env.ImageOS==='ubuntu24' &&
    /^\d{8}\.\d{1,5}(?:\.\d{1,3})?$/.test(env.ImageVersion??''));
  check(eventOK(read(env.GITHUB_EVENT_PATH),s) && git('rev-parse','HEAD')===s.sha &&
    git('rev-parse','HEAD^')===BASE && git('rev-list','--count',BASE+'..HEAD')==='1' &&
    git('show','-s','--format=%B')===SUBJECT && git('diff','--name-only','HEAD','--')==='');
  const tree=git('rev-parse','HEAD^{tree}'), ident='Codex <codex@users.noreply.github.com> 1796014800 +0000';
  check(git('cat-file','commit','HEAD')===['tree '+tree,'parent '+BASE,'author '+ident,'committer '+ident,'',SUBJECT].join('\n'));
  const pins=read(DIR+'/source-pins.json'),files=git('ls-files').split('\n').filter(p=>p!==DIR+'/source-pins.json');
  check(files.length===Object.keys(pins).length && files.every(p=>sha256(p)===pins[p]));
  const adds=git('diff','--name-status',BASE,'HEAD').split('\n');
  check(adds.includes('A\t'+WF) && adds.every(p=>p==='A\t'+WF || p.startsWith('A\t'+DIR+'/')));
  check(unitsValid(read('font-ab-units.json'),s.sha));
  for (const runtime of ['v22.19.0','v24.19.0']) {
    check(JSON.stringify(read('cft-units-'+runtime+'.json'))===JSON.stringify(extraReceipt(runtime,s.sha)));
  }
  writeFileSync(consume,JSON.stringify(s),{flag:'wx',mode:0o600});
  return s;
}

