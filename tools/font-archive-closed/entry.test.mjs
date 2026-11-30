import test from 'node:test';import assert from 'node:assert/strict';
import {readFileSync, mkdtempSync, rmSync, writeFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';import {tmpdir} from 'node:os';import {join} from 'node:path';import {fileURLToPath} from 'node:url';
import {PLANNED_REF,VERSIONS} from './model.mjs';
import {eventOK,identity,SUBJECT,WF} from './admit.mjs';
import {isolated,Terminal} from './inner.mjs';
import {project} from './result.mjs';
import {DOCUMENT,FONT} from '../font-ab-closed/config.mjs';
const sha='a'.repeat(40),s={sha,run:'123',ref:PLANNED_REF,attempt:1};
const env={GITHUB_ACTIONS:'true',GITHUB_REPOSITORY:'sakutakajp/pagebench',GITHUB_REF:PLANNED_REF,GITHUB_RUN_ID:s.run,
  GITHUB_EVENT_NAME:'push',GITHUB_RUN_ATTEMPT:'1',GITHUB_SHA:sha,GITHUB_WORKFLOW_REF:'sakutakajp/pagebench/'+WF+'@'+PLANNED_REF,GITHUB_WORKFLOW_SHA:sha};
const event={created:true,forced:false,deleted:false,ref:PLANNED_REF,before:'0'.repeat(40),after:sha,
  head_commit:{id:sha,message:SUBJECT},repository:{full_name:'sakutakajp/pagebench'}};
test('new push and workflow SHA bound; reject update, forced push, retry, alternate ref and injected token',()=>{
 assert.deepEqual(identity(env),s);assert.ok(eventOK(event,s));
 for(const [k,v] of Object.entries({GITHUB_SHA:'bad',GITHUB_WORKFLOW_SHA:'b'.repeat(40),GITHUB_REF:'refs/heads/main',
   GITHUB_EVENT_NAME:'workflow_dispatch',GITHUB_RUN_ATTEMPT:'2',GITHUB_TOKEN:'fixture',GITHUB_WORKFLOW_REF:'other'}))
   assert.throws(()=>identity({...env,[k]:v}));
 for(const [k,v] of Object.entries({created:false,forced:true,deleted:true,before:sha,after:'0'.repeat(40),
   ref:'refs/heads/main',head_commit:{id:sha,message:'changed'},repository:{full_name:'foreign'}}))
   assert.equal(eventOK({...event,[k]:v},s),false);
});
test('default production CLI denies before worker, produces only fixed failure',()=>{
 const cwd=mkdtempSync(join(tmpdir(),'cft-denied-'));try{
 const path=fileURLToPath(new URL('./entry.mjs',import.meta.url));
 const launch=flag=>spawnSync(process.execPath,[path,flag],{cwd,env:{...env,GITHUB_RUN_ATTEMPT:'2',ImageVersion:'20261111.635',
    TEST_SECRET:'local-only-sentinel'},encoding:'utf8'});
 const r=launch('--closed-once');assert.equal(r.status,1);assert.equal(r.stdout+r.stderr,'');
 const p=launch('--publish');assert.equal(p.status,0);const o=JSON.parse(p.stdout);
 assert.equal(o.phase,'EVIDENCE_UNCONFIRMED');assert.equal(o.copies.length,0);assert.doesNotMatch(p.stdout,/sentinel/);
 writeFileSync(join(cwd,'cft-private-status.json'),'{"raw":"local-only-sentinel"}');
 assert.equal(JSON.parse(launch('--publish').stdout).phase,'EVIDENCE_UNCONFIRMED');
 }finally{rmSync(cwd,{recursive:true});}
});
test('native entry exits before control or binary outside isolated namespace',()=>{
 const r=spawnSync(process.execPath,[fileURLToPath(new URL('./inner.mjs',import.meta.url)),VERSIONS[0],
   'b'.repeat(64),JSON.stringify(s),readFileSync('/proc/self/status','utf8').slice(0,4)],
   {env:{CHROME_PATH:'/cft/chrome'},encoding:'utf8'});assert.equal(r.status,1);assert.equal(r.stdout+r.stderr,'');
});
test('namespace preflight requires own network, only loopback, nonroot, all capability sets zero',()=>{
 const base={outer:'net:[1]',inner:'net:[2]',devices:'head\nhead\n lo: 0\n',interfaces:{lo:[{internal:true,address:'127.0.0.1'}]},
  uid:1001,status:['CapInh','CapPrm','CapEff','CapBnd','CapAmb'].map(k=>k+':\t000000').join('\n')};
 assert.ok(isolated(base));
 for(const diff of [{outer:base.inner},{devices:base.devices+'eth0: 0\n'},{interfaces:{eth0:[]}},{uid:0},{status:'CapEff: 0'}])
  assert.equal(isolated({...base,...diff}),false);
});
test('terminal is separate from response, foreign events, repeat IDs and cleanup remain unknown',()=>{
 const g={events:{documentLoader:'l',documentFrame:'f'},primary:'p'};
 const start={method:'Network.requestWillBeSent',sessionId:'p',params:{type:'Font',requestId:'n',frameId:'f',
   loaderId:'l',documentURL:DOCUMENT,request:{url:FONT,method:'GET'}}};
 for(const expected of ['FINISHED','FAILED']){
  const t=new Terminal();t.see(start,g);assert.equal(t.result(),'UNKNOWN');
  const end={method:expected==='FINISHED'?'Network.loadingFinished':'Network.loadingFailed',sessionId:'p',params:{requestId:'n'}};
  t.see({...end,sessionId:'other'},g);t.see(end,{...g,events:{...g.events,stopped:true}});assert.equal(t.result(),'UNKNOWN');
  t.see(end,g);assert.equal(t.result(),expected);t.see(start,g);assert.equal(t.result(),'UNKNOWN');
 }
});
const history=JSON.parse(readFileSync(new URL('./metadata/slot46-fixed.json',import.meta.url)));
function row(n){const v=structuredClone(history);v.scope=s;v.chrome='Chrome/'+VERSIONS[n];return {hashes:{archive:'c'.repeat(64),binary:v.binary_sha256},
 result:{record:v,terminal:['FINISHED','FINISHED','UNKNOWN','FINISHED']}};}
const raw=()=>({scope:s,phase:'COMPARED',package_status:'PLACED_VERIFIED',storage:'REMOVED',image:'20261111.635',copies:[row(0),row(1)]});
test('real retained baseline shape, server terminal and named face independently projected',()=>{
 const o=project(raw(),s);assert.equal(o.phase,'COMPARED');assert.equal(o.baseline,'REPRODUCED');
 assert.equal(o.copies[0].strict,'FAILED');assert.equal(o.copies[0].evidence.record.cases[2].http.font_get,0);
 assert.equal(o.copies[0].evidence.record.cases[2].named_face,'UNKNOWN');assert.equal(o.copies[0].evidence.terminal[2],'UNKNOWN');
});
test('foreign identities, unsupported completion, unsafe values never yield a patch verdict',()=>{
 for(const change of [v=>v.scope={...s,run:'321'},v=>v.copies[0].result.terminal[0]='UNKNOWN',
   v=>v.copies[0].result.record.cases[2].continue_order='PENDING_ACK',v=>v.copies[1].hashes.binary='0'.repeat(64),
   v=>v.copies[1].result.record.cases[0].named_face='fixture-secret',v=>v.storage='UNKNOWN',
   v=>v.copies[1].result.record.cases[0].http.upstream_connections=1]){
  const v=raw();change(v);const o=project(v,s);assert.equal(o.phase,'EVIDENCE_UNCONFIRMED');assert.doesNotMatch(JSON.stringify(o),/fixture-secret/);
 }
});

