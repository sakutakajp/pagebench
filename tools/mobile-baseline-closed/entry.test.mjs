import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,writeFileSync,symlinkSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {scope,ref,subject,unitsValid,counts,versions,json} from './protocol.mjs';
import {main,valid,compatible} from './entry.mjs';
import {closedSettings,emptyFontReceipt} from './native.mjs';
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
      phases.push(phase);return emptyFontReceipt();},
    checkpoint:r=>{partial=structuredClone(r);},write:r=>record=r}),false);
  assert.deepEqual(phases,['FONT']);assert(valid(record));assert(valid(partial));assert.equal(record.prefetch,null);
  for(const mod of [{score_adopted:true},{comparison_complete:true},{scope:{sha,run:'123',attempt:2}},
        {font:{...record.font,raw:'x'}},{stage:'COMPLETE'},{arbitrary:'private'}])
    assert.equal(valid({...record,...mod}),false);
});
test('same Chrome hash and version comparison is mandatory',()=>{
 const p={chrome:'Chrome/1.2.3.4',binary_sha256:'a'.repeat(64)},a={chrome:p.chrome,sha256:p.binary_sha256};
 assert(compatible(p,{cells:[a,a]}));assert(!compatible(p,{cells:[a,{...a,sha256:'b'.repeat(64)}]}));
 assert(!compatible(p,{cells:[a,{...a,chrome:'Chrome/2.2.3.4'}]}));
});
test('bounded readback rejects links and oversized or malformed JSON',()=>{
 const d=mkdtempSync(join(tmpdir(),'pb-fixed-json-'));
 try{const f=join(d,'fixed');writeFileSync(f,'{}');assert.deepEqual(json(f),{});
 symlinkSync(f,join(d,'link'));assert.throws(()=>json(join(d,'link')));
 writeFileSync(f,'not json');assert.throws(()=>json(f));writeFileSync(f,' '.repeat(65537));assert.throws(()=>json(f));
 }finally{rmSync(d,{recursive:true,force:true});}
});
test('resolved real Lighthouse profile includes both trace and DevTools log and all weighted metrics',async()=>{
  const {createRequire}=await import('node:module'),{pathToFileURL}=await import('node:url');
  const require=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
  const entry=pathToFileURL(require.resolve('lighthouse'));
  const {initializeConfig}=await import(new URL('./config/config.js',entry));
  const ids=['first-contentful-paint','largest-contentful-paint','total-blocking-time','speed-index','cumulative-layout-shift'];
  const {resolvedConfig:c}=await initializeConfig('navigation',{extends:'lighthouse:default',settings:closedSettings()},{logLevel:'silent'});
  assert.equal(c.settings.throttlingMethod,'provided');assert.equal(c.settings.screenEmulation.mobile,true);
  assert.equal(c.settings.screenEmulation.disabled,false);assert.equal(c.settings.disableStorageReset,false);
  assert.deepEqual(c.categories.performance.auditRefs.filter(r=>r.weight>0).map(r=>r.id).sort(),[...ids].sort());
  for(const id of ['Trace','DevtoolsLog'])assert(c.artifacts.some(a=>a.id===id));
});
