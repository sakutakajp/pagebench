import assert from 'node:assert/strict';
import test from 'node:test';
import {Scheduler} from './scheduler.mjs';
import {nodePairFacts,verifyMime} from './operations.mjs';
import {reconcileTypes} from './pair-audit.mjs';
const doc='https://staging.hirameki.dev/ja/',item='https://staging.hirameki.dev/_nuxt/future.js';
const owner={session:'s',frame:'f',loader:'l',witness:'OTHER_FETCH'};
const tick=()=>new Promise(r=>setImmediate(r));
function pair(url=item){
  const main=url===doc,k=main?'Document':'Other',id=main?'doc':'pref',req={url,method:'GET',headers:{}};
  const start={sessionId:'s',params:{requestId:id,frameId:'f',loaderId:'l',documentURL:doc,type:k,request:structuredClone(req)}};
  const pause={sessionId:'s',params:{requestId:'h'+id,networkId:id,frameId:'f',resourceType:main?k:'Fetch',request:structuredClone(req)}};
  if(!main)pause.params.request.headers['Sec-Purpose']='prefetch';
  return [start,pause];
}
async function harness(witness='OTHER_FETCH'){
  const reads=[];
  const q=new Scheduler({...owner,witness},async(op,signal,charge)=>{reads.push(op);charge(1);return {bytes:1}},()=>{},()=>assert.fail('scheduler async failure'),'ua');
  q.add(...pair(doc));await tick();q.release('hdoc','doc');
  return {q,reads};
}
test('directional witnessed pair, wire marker and real Network type preserved in audit',async()=>{
  const {q,reads}=await harness();q.add(...pair());await tick();
  assert.equal(reads.length,2);assert.equal(reads[1].type,'Other');assert.equal(reads[1].kind,'NUXT_STATIC');
  verifyMime(reads[1],'text/javascript');assert.throws(()=>verifyMime(reads[1],'text/css'),/MIME/);
  q.release('hpref','pref');assert.equal(q.receipt().ops,2);
  const row={url:item,method:'GET',type:'Other',pauseType:'Fetch',pauseMarked:true};
  assert.equal(reconcileTypes([row],owner.witness),1);
  for(const v of [{pauseMarked:false},{pauseType:'Prefetch'},{method:'HEAD'},{url:doc},{type:'Document'}])
    assert.throws(()=>reconcileTypes([{...row,...v}],owner.witness),/TRACE_BIND/);
  assert.throws(()=>reconcileTypes([row],'STRICT'),/TRACE_BIND/);
  assert.equal(reconcileTypes([{...row,type:'Fetch'}],'STRICT'),0);
});
test('each incompatible or unbound counterfactual has zero affected source reads',async()=>{
  const cases=[
    ['JS_WITNESS',()=>{},'STRICT'],['JS_WITNESS',()=>{},'PREFETCH_FETCH'],['JS_MARKER',(_a,b)=>delete b.request.headers['Sec-Purpose']],
    ['JS_MARKER',(_a,b)=>{b.request.headers={Purpose:'prefetch'}}],
    ['JS_MARKER',(a,b)=>{a.request.headers={'Sec-Purpose':'prefetch'};b.request.headers={}}],
    ['HEADER_SHAPE',(a)=>{a.request.headers={'Sec-Purpose':'other'}}],
    ['JS_START_SESSION',(_a,_b,events)=>events[0].sessionId='alien'],['JS_PAUSE_SESSION',(_a,_b,events)=>events[1].sessionId='alien'],
    ['JS_START_FRAME',a=>a.frameId='alien'],['JS_PAUSE_FRAME',(_a,b)=>b.frameId='alien'],['JS_LOADER',a=>a.loaderId='alien'],
    ['JS_DOCUMENT',a=>a.documentURL=doc+'x'],['JS_NETWORK_ID',a=>delete a.requestId],['JS_PAUSE_NETWORK_ID',(_a,b)=>delete b.networkId],
    ['JS_HANDLE',(_a,b)=>delete b.requestId],['JS_NETWORK_EQUAL',(_a,b)=>b.networkId='other'],['JS_METHOD',(a)=>a.request.method='HEAD'],
    ['JS_URL',(a)=>a.request.url=item+'x'],['CREDENTIAL',(_a,b)=>b.request.headers.Cookie='private'],
    ['JS_TYPE',a=>a.type='Prefetch'],['JS_TYPE',(_a,b)=>b.resourceType='Script'],['JS_TYPE',(a,b)=>{a.type='Fetch';b.resourceType='Other'}],
    ['JS_START_TYPE',a=>a.type='ServiceWorker'],['JS_PAUSE_TYPE',(_a,b)=>b.resourceType='ServiceWorker'],
    ['NAVIGATION',a=>a.type='Document'],['SCOPE',(a,b)=>{a.request.url=b.request.url='https://static.cloudflareinsights.com/beacon.min.js'}],
    ['JS_PAIR_SCOPE',(a,b)=>{a.request.method=b.request.method='HEAD'}],
    ['JS_PAIR_SCOPE',(a,b)=>{a.request.url=b.request.url=item.replace('.js','.css')}],
    ['REDIRECT',(_a,b)=>b.redirectedRequestId='source']];
  for(const [why,mutate,w] of cases){
    const {q,reads}=await harness(w);const events=pair();mutate(events[0].params,events[1].params,events);
    assert.throws(()=>q.add(...events),e=>e.message===why,why);assert.equal(reads.length,1);
    assert.equal(q.ids.size,1);q.stop();
  }
});
test('broker evidence contains only finite types, equality or absence',()=>{
  const [a,b]=pair();b.params.resourceType='arbitrary-secret';a.params.documentURL='arbitrary-secret';delete b.params.networkId;
  const v=nodePairFacts(a,b,owner);
  assert(!JSON.stringify(v).includes('arbitrary-secret'));assert.equal(v.fetchType,'OTHER_ENUM');
  assert.equal(v.document,false);assert.equal(v.network,null);assert.equal(v.url,true);
});
test('private broker rejects an unbound witness before any source access',async()=>{
  const {serve}=await import('./broker.mjs');
  let reads=0;const packets=[];
  const initial=process.exitCode;
  try{
    await serve([JSON.stringify({op:'bind',...owner})],o=>packets.push(o),{close:async()=>{}},async()=>{reads++},'STRICT');
    assert.equal(packets.length,1);assert.equal(packets[0].error,'JS_WITNESS');assert.equal(reads,0);
  }finally{process.exitCode=initial}
});
