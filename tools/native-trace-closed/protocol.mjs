import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {closeSync, constants, fstatSync, openSync, readFileSync, writeFileSync} from 'node:fs';

export const parent='47a1a7c081de693779f5e8e1ae6d92acb9ed17a0';
export const ref='refs/heads/diag/native-trace-closed-once-20261130';
export const subject='diagnostic: verify native font trace and independent prefetch once (20261130)';
export const dir='tools/native-trace-closed/';
export const workflow='.github/workflows/native-trace-closed-once-20261130.yml';
export const unitNames=['node24','node22'];
export const versions={node24:'v24.19.0',node22:'v22.19.0'};
export const suites=Object.freeze({
  ORIGINAL:['tools/font-http-closed/test.mjs','tools/font-route-closed/test.mjs',
    'tools/cdp-startup-diagnostic/font-monitor.test.mjs','tools/font-ab-closed/test.mjs'],
  BUDGET:[dir+'budget.test.mjs'], PREFETCH:['tools/mobile-baseline-closed/prefetch.test.mjs'], DENIAL:[dir+'denial.test.mjs'],
  FONT:[dir+'native.test.mjs'], ENTRY:[dir+'entry.test.mjs']
});
export const counts={ORIGINAL:110,BUDGET:11,PREFETCH:3,DENIAL:3,FONT:8,ENTRY:8};
export const exact=(v,names)=>v!==null && typeof v==='object' && !Array.isArray(v) &&
  JSON.stringify(Object.keys(v).sort())===JSON.stringify([...names].sort());
export function check(ok){if(!ok)throw Error('CHECK');}
export function digest(bytes){return createHash('sha256').update(bytes).digest('hex');}
export function json(file,limit=65536){
  const fd=openSync(file,constants.O_RDONLY|constants.O_NOFOLLOW);
  try{
    const stat=fstatSync(fd);check(stat.isFile()&&stat.size>0&&stat.size<=limit);
    const b=readFileSync(fd);check(b.length===stat.size);return JSON.parse(b);
  } finally {closeSync(fd);}
}
export function fixedWrite(file,v){const b=JSON.stringify(v);writeFileSync(file,b,{flag:'wx',mode:0o600});check(JSON.stringify(json(file))===b);}
export function git(...args){return execFileSync('git',args,{env:{PATH:'/usr/bin:/bin',LC_ALL:'C'},stdio:['ignore','pipe','ignore'],encoding:'utf8'}).trim();}
export function unitsValid(v,name,sha){
  return exact(v,['version','sha','groups','passed']) && v.version===versions[name] && v.sha===sha &&
    exact(v.groups,Object.keys(counts)) && Object.keys(counts).every(k=>v.groups[k]===counts[k]&&counts[k]>0) && v.passed===true;
}
export function scope(env,event){
  check(env.GITHUB_ACTIONS==='true'&&env.GITHUB_REPOSITORY==='sakutakajp/pagebench'&&env.GITHUB_EVENT_NAME==='push'&&
    env.GITHUB_REF===ref&&env.GITHUB_RUN_ATTEMPT==='1'&&/^[1-9][0-9]{0,23}$/.test(env.GITHUB_RUN_ID??'')&&
    /^[a-f0-9]{40}$/.test(env.GITHUB_SHA??'')&&env.RUNNER_OS==='Linux'&&env.RUNNER_ARCH==='X64'&&env.PB_HOSTED==='github-hosted'&&
    !('GITHUB_TOKEN'in env)&&!('GH_TOKEN'in env));
  check(event.created===true&&event.deleted===false&&event.forced===false&&event.before==='0'.repeat(40)&&
    event.ref===ref&&event.after===env.GITHUB_SHA&&event.head_commit?.id===env.GITHUB_SHA&&
    event.head_commit.message===subject&&event.repository?.full_name===env.GITHUB_REPOSITORY);
  return {sha:env.GITHUB_SHA,run:env.GITHUB_RUN_ID,attempt:1};
}
export function admit(env,onStage){
  onStage('EVENT');
  check(process.version===versions.node22&&process.platform==='linux'&&process.arch==='x64');
  const identity=scope(env,json(env.GITHUB_EVENT_PATH,4*1024*1024));
  onStage('SOURCE');
  check(git('rev-parse','HEAD')===identity.sha && git('show','-s','--format=%P')===parent &&
    git('show','-s','--format=%s')===subject && git('diff','--name-only','HEAD','--')==='');
  const pins=json(dir+'pins.json');
  const files=git('diff','--name-status',parent,'HEAD').split('\n').map(x=>{
    const [kind,p]=x.split('\t');check(kind==='A'&&(p===workflow||p.startsWith(dir)));return p;
  });
  check(files.includes(dir+'pins.json')&&files.includes(workflow)&&
    exact(pins,files.filter(p=>p!==dir+'pins.json'))&&
    Object.entries(pins).every(([p,h])=>h===digest(readFileSync(p))));
  onStage('UNITS');
  for(const name of unitNames)check(unitsValid(json('native-trace-'+name+'.json'),name,identity.sha));
  onStage('CONSUME');fixedWrite('native-trace-consumed.json',identity);
  return identity;
}
