import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {scope,ref,subject,unitsValid,counts,versions} from './protocol.mjs';
import {main,valid,isolated} from './entry.mjs';
import {runPrefetch} from './prefetch.mjs';
import {openPrivateDenials} from '../prefetch-contract-closed/private-denials.mjs';
const sha='a'.repeat(40),zero='0'.repeat(40);
const env={GITHUB_ACTIONS:'true',GITHUB_REF:ref,GITHUB_REPOSITORY:'sakutakajp/pagebench',GITHUB_EVENT_NAME:'push',
  GITHUB_RUN_ATTEMPT:'1',GITHUB_SHA:sha,GITHUB_RUN_ID:'123',RUNNER_OS:'Linux',RUNNER_ARCH:'X64',PB_HOSTED:'github-hosted'};
const event={before:zero,after:sha,ref,repository:{full_name:env.GITHUB_REPOSITORY},
  created:true,forced:false,deleted:false,head_commit:{id:sha,message:subject}};

test('only the new ref creation event may begin the closed check',()=>{
  assert.deepEqual(scope(env,event),{sha,run:'123',attempt:1});
  for(const delta of [{GITHUB_REF:'main'},{GITHUB_RUN_ATTEMPT:'2'},{GITHUB_EVENT_NAME:'workflow_dispatch'},{GITHUB_TOKEN:'fixture'},{PB_HOSTED:'self-hosted'}])
    assert.throws(()=>scope({...env,...delta},event));
  for(const delta of [{before:sha},{head_commit:{id:zero,message:subject}},{created:false},{forced:true},{deleted:true}])
    assert.throws(()=>scope(env,{...event,...delta}));
});
test('both complete exact runtimes and suite inventories are mandatory',()=>{
  for(const [name,version] of Object.entries(versions)){
    const r={version,groups:{...counts},sha,passed:true};
    assert(unitsValid(r,name,sha));
    for(const delta of [{sha:zero},{groups:{}},{passed:false},{version:'v0.1.1'},{groups:{...counts,PUBLISHED:159}}])
      assert(!unitsValid({...r,...delta},name,sha));
  }
});
test('no admission or no binary starts no control',async()=>{
  for(const pass of [true,false]){
    let calls=0,record;
    assert(!await main({admission:(_,stage)=>{stage('SOURCE');if(!pass)throw Error('closed');return scope(env,event);},
      binaryReady:()=>false,run:()=>{calls++;},write:r=>{record=r;}}));
    assert.equal(calls,0);assert.equal(record.stage,pass?'BINARY':'SOURCE');assert(valid(record));
    assert(!valid({...record,score_adopted:true}));
  }
});
test('only a single prefetch child can be selected',async()=>{
  for(const p of ['FONT','RELAY','LIVE',''])await assert.rejects(isolated(p));
});
test('an incomplete real producer receipt persists without becoming a completed positive',async()=>{
  const home=mkdtempSync(join(tmpdir(),'pb-prefetch-entry-'));
  try{
    const journal=openPrivateDenials(home);
    const cell=await runPrefetch();
    assert.equal(cell.phase,'ENVIRONMENT');
    const denials=journal.finish(null), phases=[];let record;
    assert(!await main({admission:()=>scope(env,event),binaryReady:()=>true,
      run:async p=>{phases.push(p);return {cell,denials};},write:r=>{record=r;}}));
    assert.deepEqual(phases,['PREFETCH']);assert(valid(record));assert.equal(record.stage,'COMPLETE');
    assert.equal(record.prefetch.cell.passed,false);assert.equal(record.prefetch.denials.status,'INCOMPLETE');
    assert(!valid({...record,closed_passed:true}));assert(!valid({...record,scope:null}));
    assert(!valid({...record,prefetch:{...record.prefetch,raw:'omitted'}}));
  }finally{rmSync(home,{force:true,recursive:true});}
});
