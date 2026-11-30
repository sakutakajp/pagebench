import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,writeFileSync,symlinkSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {scope,ref,subject,unitsValid,counts,versions,json} from './protocol.mjs';
import {main,valid,compatible,corroborated,allowIndependentPrefetch} from './entry.mjs';
import {ClosedBudget} from './budget.mjs';
import {openPrivateDenials} from './private-denials.mjs';
import {DOCUMENT} from '../font-ab-closed/config.mjs';
import {TraceReadBudget} from '../cdp-startup-diagnostic/trace-read-budget.mjs';
import {emptyNative,projectTrace} from './native.mjs';
const sha='a'.repeat(40),zero='0'.repeat(40);
const env={GITHUB_ACTIONS:'true',GITHUB_REF:ref,GITHUB_REPOSITORY:'sakutakajp/pagebench',GITHUB_EVENT_NAME:'push',
  GITHUB_RUN_ATTEMPT:'1',GITHUB_SHA:sha,GITHUB_RUN_ID:'123',RUNNER_OS:'Linux',RUNNER_ARCH:'X64',PB_HOSTED:'github-hosted'};
const event={before:zero,after:sha,ref,repository:{full_name:env.GITHUB_REPOSITORY},
  created:true,forced:false,deleted:false,head_commit:{id:sha,message:subject}};
test('one-shot event and host identity',()=>{
  assert.equal(scope(env,event).sha,sha);
  for(const mod of [{GITHUB_EVENT_NAME:'workflow_dispatch'},{GITHUB_REF:'main'},{GITHUB_RUN_ATTEMPT:'2'},
    {PB_HOSTED:'self-hosted'},{GITHUB_TOKEN:'test'},{GH_TOKEN:'test'},{RUNNER_ARCH:'ARM64'},{GITHUB_REPOSITORY:'other'},{GITHUB_RUN_ID:'-1'}])
    assert.throws(()=>scope({...env,...mod},event));
  for(const mod of [{before:sha},{after:zero},{ref:'main'},{created:false},{forced:true},{deleted:true},
      {head_commit:{id:sha,message:'other'}},{repository:{full_name:'other'}}])
    assert.throws(()=>scope(env,{...event,...mod}));
});
test('exact both-version group proofs',()=>{
  for(const [key,version] of Object.entries(versions)){
    const proof={version,sha,groups:{...counts},passed:true};
    assert(unitsValid(proof,key,sha));
    for(const mod of [{sha:zero},{version:'node'},{groups:{...counts,BUDGET:0}},{extra:1},{passed:false}])
      assert(!unitsValid({...proof,...mod},key,sha));
  }
});
test('no admission or binary proof means zero controlled cells',async()=>{
  for(const pass of [true,false]){
    let attempts=0,record;
    const ok=await main({admission:(_,s)=>{s('UNITS');if(!pass)throw Error('fixture');return scope(env,event);},
      binaryReady:()=>false,run:()=>{attempts++;},write:r=>record=r});
    assert(!ok);assert.equal(attempts,0);assert.equal(record.stage,pass?'BINARY':'UNITS');
    assert(valid(record));assert.equal(record.score_adopted,false);
  }
});
test('unsafe or incomplete font evidence cannot start the next child',async()=>{
  let phases=[],record,partial;
  assert.equal(await main({admission:()=>scope(env,event),binaryReady:()=>true,run:phase=>{
      phases.push(phase);return {cell:emptyNative(),denials:{status:'INCOMPLETE',events:0,http:0,connect:0,upgrade:0,cdp:0,removed:true}};},
    checkpoint:r=>{partial=structuredClone(r);},write:r=>record=r}),false);
  assert.deepEqual(phases,['FONT']);assert(valid(record));assert(valid(partial));assert.equal(record.prefetch,null);
  for(const mod of [{score_adopted:true},{closed_passed:true},{scope:{sha,run:'123',attempt:2}},
        {font:{...record.font,raw:'x'}},{stage:'COMPLETE'},{arbitrary:'private'}])
    assert.equal(valid({...record,...mod}),false);
});
test('same Chrome hash and version comparison is mandatory',()=>{
 const p={chrome:'Chrome/1.2.3.4',binary_sha256:'a'.repeat(64)},a={chrome:p.chrome,sha256:p.binary_sha256};
 assert(compatible(p,a));assert(!compatible(p,{...a,sha256:'b'.repeat(64)}));
 assert(!compatible(p,{...a,chrome:'Chrome/2.2.3.4'}));
});
test('bounded readback rejects links and oversized or malformed JSON',()=>{
 const d=mkdtempSync(join(tmpdir(),'pb-fixed-json-'));
 try{const f=join(d,'fixed');writeFileSync(f,'{}');assert.deepEqual(json(f),{});
 symlinkSync(f,join(d,'link'));assert.throws(()=>json(join(d,'link')));
 writeFileSync(f,'not json');assert.throws(()=>json(f));writeFileSync(f,' '.repeat(65537));assert.throws(()=>json(f));
 }finally{rmSync(d,{recursive:true,force:true});}
});
test('loss or cross-layer count mismatch does not corroborate private journal',()=>{
 const denials={status:'COMPLETE',events:3,http:2,connect:1,upgrade:0,cdp:0,removed:true},r={denials};
 const expected={HTTP:2,CONNECT:1,UPGRADE:0,CDP:0};
 assert(corroborated(r,expected));
 for(const d of [{removed:false},{status:'INCOMPLETE'},{http:1},{connect:0}])assert(!corroborated({denials:{...denials,...d}},expected));
 assert(!corroborated(r,null));
});

test('a refused native case stays failed while a separate clean child may measure prefetch',async()=>{
  const d=mkdtempSync(join(tmpdir(),'pb-separated-'));
  try {
    const journal=openPrivateDenials(d), ledger=new ClosedBudget();
    const pause=n=>({requestId:'h'+n,networkId:'n'+n,resourceType:'Document',request:{url:DOCUMENT}});
    const one=ledger.begin(pause(1),'s','s');await ledger.acquire(one);
    ledger.acknowledge(one);ledger.terminal('n1','s','s',true);
    const second=ledger.begin(pause(2),'s','s');ledger.deny(second,'SCOPE','POLICY','ABORT','NAVIGATION');
    ledger.abortSent(second);ledger.abortConfirmed(second);ledger.cleanup();
    const cell=emptyNative();
    Object.assign(cell,{phase:'MEASURE',trace_readback:projectTrace(new TraceReadBudget(()=>{}).snapshot()),trace_closed:false,budget:ledger.snapshot(),branches:ledger.branches(),dispositions:ledger.dispositions(),
      chrome:'Chrome/158.0.0.1',sha256:'1'.repeat(64),abort_acks:1,
      http:Object.fromEntries(['documents','font_get','font_response_finished','document_response_finished','denied_font',
        'denied_other','connect_denied','upgrade_denied','upstream_connections','open_sockets','socket_errors','client_errors'].map(k=>[k,0]))});
    for (const k of ['binary_unchanged','http_counts_exact','io_closed','process_closed','profile_deleted','wire_closed','transport_closed'])cell[k]=true;
    const font={cell,denials:journal.finish({HTTP:0,CONNECT:0,UPGRADE:0,CDP:1})};
    assert(allowIndependentPrefetch(font));assert.equal(cell.passed,false);
    const skipped={cell:{passed:false,phase:'BINARY',chrome:null,binary_sha256:null,observed:false,http:null,pauses:null,budget:null,cleanup:'NOT_STARTED'},
      denials:{status:'INCOMPLETE',events:0,http:0,connect:0,upgrade:0,cdp:0,removed:true}};
    const phases=[];let record;
    assert.equal(await main({admission:()=>scope(env,event),binaryReady:()=>true,checkpoint:r=>assert(valid(r)),
      run:async phase=>{phases.push(phase);return phase==='FONT'?font:skipped;},write:r=>{record=r;}}),false);
    assert.deepEqual(phases,['FONT','PREFETCH']);assert(valid(record));assert(!record.closed_passed&&!record.score_adopted);
    for(const delta of [{abort_acks:0},{wire_closed:false},{io_closed:false},{profile_deleted:false},
      {transport_closed:false},{http:{...cell.http,open_sockets:1}},{http:{...cell.http,upstream_connections:1}}])
      assert(!allowIndependentPrefetch({...font,cell:{...cell,...delta}}));
    assert(!allowIndependentPrefetch({...font,denials:{...font.denials,status:'INCOMPLETE'}}));
  } finally {rmSync(d,{recursive:true,force:true});}
});
