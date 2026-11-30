import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {PrefetchGateway,openPrefetchReceiver,validPrefetch,expectedPrefetchDenials,runPrefetch} from './prefetch.mjs';
import {PrefetchGateway as Prior,expectedPrefetchDenials as oldCounts} from '../native-trace-closed/prefetch.mjs';
import {withClosedBudget} from './budget.mjs';
import {withMeasuredShutdown} from './native.mjs';
import {main} from './entry.mjs';
import {openPrivateDenials} from './private-denials.mjs';
import {install,snapshot} from '../connect-postflush-closed/net-guard.mjs';
install();

const doc='http://127.0.0.1:47500/fixture',item='http://127.0.0.1:47500/closed-prefetch.txt';
const events=(itemEvent=false)=>({requestId:itemEvent?'H2':'H1',networkId:itemEvent?'N2':'N1',frameId:'F',
  resourceType:itemEvent?'Other':'Document',request:{url:itemEvent?item:doc,method:'GET',headers:itemEvent?{'Sec-Purpose':'prefetch'}:{}}});
function control(G,rejectAbort=false){
  const issued=[];
  const wire=Object.assign(new EventTarget(),{readyState:WebSocket.OPEN,send(raw){
    const m=JSON.parse(raw);issued.push(m.method);
    queueMicrotask(()=>wire.onmessage(JSON.stringify({id:m.id,...(rejectAbort&&m.method==='Fetch.failRequest'?{error:{code:-1}}:{result:{}})})));
  },close(){this.readyState=WebSocket.CLOSING;}});
  const g=new G(wire,()=>{});g.primary='S';g.sessions.set('S',{frame:'F',ready:true});
  const dispatch=(method,params)=>g.receive(JSON.stringify({sessionId:'S',method,params}));
  return {g,issued,dispatch,wire};
}
const variants=[
 ['allow Other',e=>{},'ALLOW','ITEM'],['allow Prefetch',e=>e.resourceType='Prefetch','ALLOW','ITEM'],
 ['other type',e=>e.resourceType='Fetch','PREFETCH_TYPE','ITEM'],
 ['missing marker',e=>e.request.headers={},'PREFETCH_MARKER','ITEM'],
 ['incorrect marker',e=>e.request.headers={'Purpose':'not-prefetch'},'PREFETCH_MARKER','ITEM'],
 ['wrong scope',e=>e.frameId='X','FRAME','ITEM'],['wrong method',e=>e.request.method='POST','METHOD','ITEM'],
 ['body',e=>e.request.hasPostData=true,'BODY','ITEM'],['header',e=>e.request.headers.Cookie='synthetic','HEADERS','ITEM'],
 ['redirect',e=>e.redirectedRequestId='prior','STAGE_OR_REDIRECT','ITEM'],['no identity',e=>e.networkId='','IDENTITY','ITEM'],
 ['default icon',e=>e.request.url='http://127.0.0.1:47500/favicon.ico','OUTSIDE_FIXED_ROUTES','DEFAULT_ICON'],
 ['data icon',e=>e.request.url='data:,','OUTSIDE_FIXED_ROUTES','DECLARED_DATA_ICON'],
 ['unknown',e=>e.request.url='http://fixed.invalid/?DO_NOT_PRINT','OUTSIDE_FIXED_ROUTES','OTHER_REDACTED'],
 ['repeat doc',e=>{e.request.url=doc;e.resourceType='Document';},'REPEAT_DOCUMENT','DOC'],
 ['wrong doc type',e=>{e.request.url=doc;},'DOCUMENT_TYPE','DOC'],
];
test('exact policy from both real gateway classes makes identical decisions; previous FIXED_ROUTE hides distinct branches',async()=>{
  for(const [,mutate,branch,route] of variants){
    const old=control(Prior),now=control(PrefetchGateway);
    const e=events(true);mutate(e);
    for(const c of [old,now]){
      await c.g.request(events(),c.g.primary);await c.g.request(e,c.g.primary);
    }
    assert.deepEqual(now.issued,old.issued);
    const decision=now.g.decision.first_refused??now.g.decision.first_item;
    assert.equal(decision.branch,branch);assert.equal(decision.route,route);
    assert.equal(now.issued.at(-1),branch==='ALLOW'?'Fetch.continueRequest':'Fetch.failRequest');
    if(['PREFETCH_TYPE','PREFETCH_MARKER','OUTSIDE_FIXED_ROUTES','REPEAT_DOCUMENT','DOCUMENT_TYPE'].includes(branch)){
      assert.equal(old.g.localReason,'FIXED_ROUTE');assert.equal(now.g.localReason,'FIXED_ROUTE');
    }
    assert.doesNotMatch(JSON.stringify(now.g.decision),/DO_NOT_PRINT|fixed\.invalid|127\.0|Cookie/);
  }
  const early=control(PrefetchGateway);await early.g.request(events(true),early.g.primary);
  assert.equal(early.g.decision.first_refused.branch,'BEFORE_DOCUMENT');
});
function get(server,path,headers={}){
  return new Promise((ok,bad)=>{
    const q=http.get(server.url,{path,headers:{Host:'127.0.0.1:47500',...headers},agent:false},r=>{
      let text='';r.setEncoding('utf8');r.on('data',s=>text+=s);r.on('error',bad);r.on('end',()=>ok([r.statusCode,text]));
    });q.on('error',bad);q.setTimeout(1500,()=>q.destroy(Error('timeout')));
  });
}
async function completeDoc(c){
  const e=events();
  await c.dispatch('Network.requestWillBeSent',{requestId:e.networkId,frameId:'F',loaderId:'L',type:'Document',request:e.request});
  await c.dispatch('Fetch.requestPaused',e);
  await c.dispatch('Network.responseReceived',{requestId:e.networkId,frameId:'F',loaderId:'L',type:'Document',
    response:{status:200,url:doc,mimeType:'text/html'}});
  await c.dispatch('Network.loadingFinished',{requestId:e.networkId});
}
test('observed denial counts survive strict abort/cleanup; socket and CDP dimensions remain distinct',async()=>{
  const home=mkdtempSync(join(tmpdir(),'pb-prefetch-test-'));
  let proxy;
  try{
    const journal=openPrivateDenials(home);proxy=await openPrefetchReceiver();
    const [code,html]=await get(proxy,doc);assert.equal(code,200);assert.match(html,/<link rel="prefetch" href="\/closed-prefetch.txt">/);
    assert.match(html,/<link rel="icon" href="data:,">/);assert.doesNotMatch(html,/favicon\.ico|<script|\bfetch\s*\(/i);
    assert.equal((await get(proxy,item))[0],403);assert.equal((await get(proxy,item,{'Purpose':'incorrect'}))[0],403);
    const c=control(withClosedBudget(PrefetchGateway));await completeDoc(c);
    const e=events(true);e.request.headers={};await c.dispatch('Fetch.requestPaused',e);
    assert.equal(c.g.decision.first_refused.branch,'PREFETCH_MARKER');
    assert.equal(c.g.decision.first_refused.marker,'ABSENT');
    assert.equal(c.g.decision.first_refused.frame,'MATCH');
    assert.equal(c.g.decision.first_refused.type,'Other');
    assert.equal(c.g.decision.first_refused.document,'PAUSE_ACCEPTED');
    c.g.beginCleanup();await proxy.close();
    const r={passed:false,phase:'DELIVERY',chrome:'Chrome/1.2.3.4',binary_sha256:'a'.repeat(64),observed:false,
      http:proxy.stats(),pauses:c.g.counts,budget:c.g.closedBudget.snapshot(),decision:c.g.decision,
      branches:c.g.closedBudget.branches(),dispositions:c.g.closedBudget.dispositions(),cleanup:'COMPLETE',shutdown:null};
    assert(validPrefetch(r));assert.equal(oldCounts(r),null);
    assert.equal(r.budget.healthy,false);assert.equal(r.budget.coverage,'INCOMPLETE');
    assert.equal(r.dispositions.complete,true);assert.equal(r.dispositions.abort_ack,1);assert.equal(r.dispositions.unresolved,0);
    assert.deepEqual(expectedPrefetchDenials(r),{HTTP:2,CONNECT:0,UPGRADE:0,CDP:1});
    // An independent real HTTP positive and a modeled CDP positive test the
    // new strict cell validator. The browser is not the source of these GETs.
    const clean=await openPrefetchReceiver();
    try{
      assert.equal((await get(clean,doc))[0],200);
      assert.equal((await get(clean,item,{'Sec-Purpose':'prefetch'}))[0],200);
    }finally{await clean.close();}
    const good=control(withMeasuredShutdown(withClosedBudget(PrefetchGateway)));
    await completeDoc(good);
    const pref=events(true);
    await good.dispatch('Network.requestWillBeSent',{requestId:pref.networkId,frameId:'F',loaderId:'L',type:'Other',request:pref.request});
    await good.dispatch('Fetch.requestPaused',pref);
    await good.dispatch('Network.responseReceived',{requestId:pref.networkId,frameId:'F',loaderId:'L',type:'Other',
      response:{status:200,url:item,mimeType:'text/plain'}});
    await good.dispatch('Network.loadingFinished',{requestId:pref.networkId});
    good.g.sealMeasurementBudget();good.g.beginCleanup();good.g.dispose();good.g.close();
    const close=new Event('close');Object.assign(close,{wasClean:true,code:1000});good.wire.dispatchEvent(close);
    const positive={...r,passed:true,phase:'COMPLETE',observed:true,http:clean.stats(),pauses:good.g.counts,
      budget:good.g.closedBudget.snapshot(),decision:good.g.decision,branches:good.g.closedBudget.branches(),
      dispositions:good.g.closedBudget.dispositions(),shutdown:good.g.shutdownEvidence()};
    assert.equal(positive.budget.healthy,false);assert(validPrefetch(positive));
    assert(!validPrefetch({...positive,shutdown:{...positive.shutdown,wire_close:'UNEXPECTED'}}));
    assert(!validPrefetch({...positive,http:{...positive.http,denied_http:1}}));
    assert(!validPrefetch({...positive,decision:{...positive.decision,first_item:{...positive.decision.first_item,marker:'ABSENT'}}}));
    const realFailures=journal.finish(expectedPrefetchDenials(r));assert.equal(realFailures.status,'COMPLETE');
    const zeroProjection={status:'COMPLETE',events:0,http:0,connect:0,upgrade:0,cdp:0,removed:true,
      socket:{coverage:'COMPLETE',groups:[]}};
    let result;
    const trial=async (cell,denials)=>main({admission:()=>({sha:'a'.repeat(40),run:'123',attempt:1}),binaryReady:()=>true,
      run:async phase=>{assert.equal(phase,'PREFETCH');return {cell,denials};},write:v=>{result=v;}});
    assert.equal(await trial(positive,zeroProjection),true);
    assert.equal(result.closed_passed,true);assert.equal(result.score_adopted,false);
    assert.equal(await trial(positive,realFailures),false);
    assert.equal(result.closed_passed,false);assert.equal(result.stage,'COMPLETE');
    assert.equal(await trial(r,realFailures),false);
    assert.equal(result.score_adopted,false);
    assert.equal(validPrefetch({...r,decision:{first_refused:{...r.decision.first_refused,raw:'DO_NOT_PRINT'},first_item:null}}),false);
    assert.equal(validPrefetch({...r,passed:true}),false);
    assert.equal(expectedPrefetchDenials({...r,http:{...r.http,overflow:true}}),null);
    assert.equal(expectedPrefetchDenials({...r,cleanup:'UNKNOWN'}),null);
    assert.equal(expectedPrefetchDenials({...r,dispositions:{...r.dispositions,complete:false}}),null);
    assert.equal(expectedPrefetchDenials({...r,pauses:{...r.pauses,unknown_refusals:1}}),null);
    assert.equal(expectedPrefetchDenials({...r,branches:{...r.branches,coverage:'INCOMPLETE',
      fault:{code:'DISPOSITION_FAILED',window:'CLEANUP'}}}),null);
    const partialAck={...r.dispositions,abort_ack:0,unresolved:1,complete:false};
    assert.equal(expectedPrefetchDenials({...r,dispositions:partialAck}),null);
  }finally{await proxy?.close();rmSync(home,{recursive:true,force:true});}
});
test('untrusted child environment stops the real prefetch entry before a socket or browser',async()=>{
  const before=snapshot();
  process.env.PB_PREFETCH_TEST='fixed';
  try{
    const r=await runPrefetch();assert(validPrefetch(r));assert.equal(r.phase,'ENVIRONMENT');
    assert.equal(r.decision,null);assert.equal(r.shutdown,null);assert.equal(expectedPrefetchDenials(r),null);
    assert.deepEqual(snapshot(),before);
  }finally{delete process.env.PB_PREFETCH_TEST;}
});
