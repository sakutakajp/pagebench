import {browser} from '../signed-stable/profile.mjs';
// Only the exact same-run metadata lookup gets a credential.
import {takeApiReader} from '../passive-html-beacon-auth/credential.mjs';
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
const repo='sakutakajp/pagebench', branch='diag/sitemap-reading197-once-20261204';
const workflow='.github/workflows/sitemap-bound-pilot-once-20261201.yml';
const check=(v,code)=>{if(!v)throw Error(code)};
// These labels are constants. The response and thrown transport messages stay private.
const runCodes = new Set([
  'RUN_EMPTY', 'RUN_TOTAL', 'RUN_LENGTH', 'RUN_REPOSITORY', 'RUN_HEAD_REPOSITORY',
  'RUN_SHA', 'RUN_ID', 'RUN_ATTEMPT', 'RUN_EVENT', 'RUN_BRANCH', 'RUN_PATH', 'RUN_STATUS',
]);
class RunMismatch extends Error {}
function requireRun(value, code) {
  if (!value) throw new RunMismatch(code);
}
export async function jit(env,transport=globalThis.fetch){
  const api=takeApiReader(env,transport);
  try{
    check(api.status==='READY'&&!['GH_TOKEN','GITHUB_PAT','GH_ENTERPRISE_TOKEN','GITHUB_AUTH_TOKEN'].some(k=>k in env),'CREDENTIAL');
    const {GITHUB_SHA:sha,GITHUB_RUN_ID:run}=env;
    check(env.GITHUB_REPOSITORY===repo&&env.GITHUB_EVENT_NAME==='push'&&env.GITHUB_REF==='refs/heads/'+branch&&env.GITHUB_JOB==='staging'&&env.GITHUB_RUN_ATTEMPT==='1'&&env.GITHUB_ACTIONS==='true'&&/^[0-9a-f]{40}$/.test(sha)&&/^[1-9][0-9]{0,14}$/.test(run),'SCOPE');
    const dir=join(env.RUNNER_TEMP,'pagebench-reading197-v1-'+run);
    const c=JSON.parse(readFileSync(join(dir,'closed.json'),'utf8'));
    check(c.navigationSeries==='PAGEBENCH_NAVIGATION_READING_V1'&&c.physical==='CLOSED_READING197_V1'&&!('index' in c)&&JSON.stringify(c.selection)==='[197]','CLOSED');
    check(c.profile===browser.series&&c.product===browser.product&&c.binary===browser.binary&&c.run===run&&c.head===sha&&c.attempt===1&&c.job==='staging'&&c.closed===true&&c.inlineControl==='CLOSED_JA_FONT_ROLES_AND_ENDPOINT'&&c.pairWitness==='OTHER_FETCH','CLOSED');
    const url='https://api.github.com/repos/'+repo+'/actions/runs?head_sha='+sha+'&event=push&per_page=100';
    const r=await api.read(url,{method:'GET',redirect:'error',headers:{Accept:'application/vnd.github+json'},signal:AbortSignal.timeout(10000)});
    check(r.status===200&&r.ok&&r.url===url&&!r.redirected,'API_HTTP');
    const size=r.headers.get('content-length');check(size===null||/^\d{1,8}$/.test(size)&&Number(size)<=262144,'API_SIZE');
    let n=0;const parts=[];for await(const b of r.body){n+=b.length;check(n<=262144,'API_SIZE');parts.push(b)}
    const v=JSON.parse(Buffer.concat(parts).toString('utf8')),w=v.workflow_runs?.[0];
    requireRun(v.total_count===1, v.total_count===0 && Array.isArray(v.workflow_runs) && v.workflow_runs.length===0 ? 'RUN_EMPTY' : 'RUN_TOTAL');
    requireRun(v.workflow_runs?.length===1, 'RUN_LENGTH');
    requireRun(w?.repository?.full_name===repo, 'RUN_REPOSITORY');
    requireRun(w.head_repository?.full_name===repo, 'RUN_HEAD_REPOSITORY');
    requireRun(w.head_sha===sha, 'RUN_SHA');
    requireRun(String(w.id)===run, 'RUN_ID');
    requireRun(w.run_attempt===1, 'RUN_ATTEMPT');
    requireRun(w.event==='push', 'RUN_EVENT');
    requireRun(w.head_branch===branch, 'RUN_BRANCH');
    requireRun([workflow,workflow+'@refs/heads/'+branch,workflow+'@'+branch].includes(w.path), 'RUN_PATH');
    requireRun(w.status==='in_progress', 'RUN_STATUS');
    writeFileSync(join(dir,'jit.json'),JSON.stringify({...c,issued:Date.now()}),{flag:'wx',mode:0o600});
  }finally{api.dispose()}
}
export function failureLabel(e) {
  if (e instanceof RunMismatch && runCodes.has(e.message)) return e.message;
  return ['CREDENTIAL','SCOPE','CLOSED','API_HTTP','API_SIZE','RUN'].includes(e?.message) ? e.message : 'JIT_STOP';
}
if(import.meta.url===pathToFileURL(process.argv[1]||'').href){
  try{if(process.argv.length!==2)throw Error('ARGS');await jit(process.env);console.log('JIT_PASS')}
  catch(e){console.log(failureLabel(e));process.exitCode=1}
}
