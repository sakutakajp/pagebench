import {spawnSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {git,json,fixedWrite,digest,exact,check,versions,suites as oldSuites} from '../prefetch-fetch-closed/protocol.mjs';

export const parent='dbad4346a8a53dc00f4ce9f00516fe8824209b6f',ref='refs/heads/diag/uniform-broker-closed-once-20261130';
const dir='tools/closed-resource-broker/',wf='.github/workflows/uniform-broker-closed-once-20261130.yml';
const subject='diagnostic: exercise uniform closed HTTP broker once (20261130)';
export function admit(env,e){
  check(env.GITHUB_REPOSITORY==='sakutakajp/pagebench'&&env.GITHUB_ACTIONS==='true'&&env.GITHUB_REF===ref&&
    env.GITHUB_EVENT_NAME==='push'&&env.GITHUB_RUN_ATTEMPT==='1'&&env.PB_HOSTED==='github-hosted'&&
    env.RUNNER_OS==='Linux'&&env.RUNNER_ARCH==='X64'&&/^\d{1,24}$/.test(env.GITHUB_RUN_ID)&&
    !('GITHUB_TOKEN'in env)&&!('GH_TOKEN'in env)&&/^[a-f0-9]{40}$/.test(env.GITHUB_SHA));
  check(e.created===true&&e.deleted===false&&e.forced===false&&e.before==='0'.repeat(40)&&
    e.ref===ref&&e.repository?.full_name===env.GITHUB_REPOSITORY&&e.head_commit?.id===env.GITHUB_SHA&&
    e.after===env.GITHUB_SHA&&e.head_commit.message===subject);
}
const n=(v,max=2**35)=>Number.isSafeInteger(v)&&v>=0&&v<=max?v:null;
const numbers=(a,keys)=>!a?null:Object.fromEntries(keys.map(k=>[k,n(a[k])]));
const names=['DOCUMENT','STYLE','SCRIPT','FONT','PREFETCH'];
export function project(r){
  check(r.profile==='CLOSED_BROKER_MOBILE_PROVIDED_V1'&&r.scoreAdopted===false&&typeof r.passed==='boolean'&&
    ['BINARY','SOURCE','BROWSER','LIGHTHOUSE','TEARDOWN'].includes(r.stage));
  const fields=['js','css','visible','face','glyphs'];
  const result={profile:r.profile,stage:r.stage,closedPassed:r.passed,scoreAdopted:false,
    chrome:/^Chrome\/\d{1,6}\.\d{1,6}\.\d{1,6}\.\d{1,6}$/.test(r.chrome)?r.chrome:null,
    binary:/^[a-f0-9]{64}$/.test(r.binary)?r.binary:null,lighthouse:r.lighthouse==='13.6.0'?r.lighthouse:null,
    render:r.render?Object.fromEntries(fields.map(k=>[k,r.render[k]===true])):null,
    metrics:numbers(r.fixtureMetrics,['fcp','lcp','tbt','si','cls']),encodedAtBrowser:numbers(r.lighthouseEncodedBytes,names),
    upstream:numbers(r.upstream,['received','finished','peak','marked','wireBytes','decodedBytes','readMs','headersToEndUs']),
    byKind:numbers(r.upstream?.byKind,names),budget:numbers(r.budget,['pauses','started','peak','finished','ack','bufferMs','wireBytes','decodedBytes','encodedBytes','fulfillAckUs']),
    denials:numbers(r.denials,['events','http','connect','upgrade','cdp']),denialsVerified:r.denials?.status==='COMPLETE'&&r.denials?.removed===true,
    processCleanup:r.cleanup==='complete',traceSealed:r.traceUnchanged===true,
    trace:numbers(r.trace,['reads','completed','bytes']),traceEOF:r.trace?.eof===true&&r.trace?.close_confirmed===true};
  if(r.passed)check(result.chrome&&result.binary&&result.lighthouse&&result.processCleanup&&result.traceSealed&&result.traceEOF&&
    result.trace.reads>0&&result.trace.reads===result.trace.completed&&result.trace.bytes>0&&result.denialsVerified&&
    result.denials.events===0&&Object.values(result.render).every(Boolean)&&
    Object.values(result.metrics).every(x=>x!==null)&&result.upstream.received===5&&result.upstream.finished===5&&
    result.upstream.marked===1&&result.budget.started===5&&result.budget.finished===5&&result.budget.ack===5&&result.budget.pauses===5&&
    result.budget.peak>0&&result.budget.peak<=6&&Object.values(result.byKind).every(v=>v===1));
  return result;
}
if(process.argv[1]===fileURLToPath(import.meta.url)){
  try{
    const mode=process.argv[2],sha=git('rev-parse','HEAD');
    check(process.argv.length===3&&sha===process.env.GITHUB_SHA);
    const pins=json(dir+'pins.json'),files=git('diff','--name-status',parent,'HEAD').split('\n').map(row=>{
      const [kind,file]=row.split('\t');check(kind==='A'&&(file===wf||file.startsWith(dir)));return file;});
    check(git('show','-s','--format=%P')===parent&&git('show','-s','--format=%s')===subject&&git('diff','--name-only','HEAD','--')===''&&
      files.includes(wf)&&files.includes(dir+'pins.json')&&exact(pins,files.filter(f=>f!==dir+'pins.json'))&&Object.entries(pins).every(([f,h])=>digest(readFileSync(f))===h));
    const env={PATH:'/usr/bin:/bin',LANG:'C',HOME:'/tmp',TMPDIR:'/tmp'};
    if(Object.hasOwn(versions,mode)){
      check(process.version===versions[mode]);
      const r=spawnSync(process.execPath,['--unhandled-rejections=strict','--test-concurrency=1','--test-reporter=tap','--test',
        ...Object.values(oldSuites).flat(),dir+'broker.test.mjs',dir+'ci.test.mjs'],{env,encoding:'utf8',timeout:120000,maxBuffer:2**21});
      const count=Object.fromEntries([...(r.stdout??'').matchAll(/^# (tests|pass|fail|skipped|cancelled|todo) (\d+)$/gm)].map(m=>[m[1],Number(m[2])]));
      check(r.status===0&&!r.stderr&&count.tests===232&&count.pass===232&&['fail','skipped','cancelled','todo'].every(k=>count[k]===0));
      const receipt={sha,mode,count:count.pass};fixedWrite('broker-'+mode+'.json',receipt);console.log(JSON.stringify(receipt));
    }else{
      check(mode==='measure'&&process.version===versions.node22);admit(process.env,json(process.env.GITHUB_EVENT_PATH,4*1024*1024));
      for(const label of Object.keys(versions)){const r=json('broker-'+label+'.json');check(exact(r,['sha','mode','count'])&&r.sha===sha&&r.mode===label&&r.count===232);}
      fixedWrite('broker-consumed.json',{sha,run:process.env.GITHUB_RUN_ID});
      const p=spawnSync(process.execPath,[dir+'measure.mjs','--closed'],{env,encoding:'utf8',timeout:130000,maxBuffer:65536});
      const result=project(JSON.parse(p.stdout));check(!p.stderr&&p.status===(result.closedPassed?0:1));
      const receipt={sha,run:process.env.GITHUB_RUN_ID,attempt:1,result};fixedWrite('closed-uniform-broker.json',receipt);
      console.log(JSON.stringify(receipt));if(!result.closedPassed)process.exitCode=1;
    }
  }catch{console.log('CLOSED_GATE_FAILED');process.exitCode=1;}
}
