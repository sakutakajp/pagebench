import test from 'node:test';
import assert from 'node:assert/strict';
import {fixture, asset} from '../font-ab-closed/fixture.mjs';
import {FONT,DOCUMENT} from '../font-ab-closed/config.mjs';
import {install,snapshot} from '../connect-postflush-closed/net-guard.mjs';
import {withClosedBudget} from './budget.mjs';
import {fontGateway} from './relay.mjs';
import {metricsFrom,seenByLighthouse,customGlyphs,validateFontReceipt,emptyFontReceipt,safeNextFont} from './native.mjs';

install();
const e=()=>({requestId:'h',networkId:'n',frameId:'frame',resourceType:'Font',
  request:{method:'GET',url:FONT,headers:{}}});
function harness(port,expectedFont){
  let g;
  const methods=[];
  const wire={send(raw){
    const m=JSON.parse(raw);
    methods.push(m.method);
    if(m.method==='Fetch.fulfillRequest'){
      assert.equal(m.params.responseCode,200);
      assert(Buffer.from(m.params.body,'base64').equals(expectedFont));
    }
    queueMicrotask(()=>wire.onmessage(JSON.stringify({id:m.id,result:{}})));
  }};
  const G=withClosedBudget(fontGateway(port));g=new G(wire,()=>{});
  g.primary='primary';g.sessions.set(g.primary,{frame:'frame',ready:true});
  const feed=(method,params)=>g.receive(JSON.stringify({method,sessionId:g.primary,params}));
  return {g,methods,feed};
}
test('actual relay dispatch on real no-forwarding fixture waits for verified font bytes; terminal and ACK are distinct', async()=>{
  const p=await fixture('B_PRELOAD_CSS'),font=await asset();
  try{
    const {g,methods,feed}=harness(Number(new URL(p.url).port),font);
    await feed('Fetch.requestPaused',e());
    assert.deepEqual(methods,['Fetch.fulfillRequest']);assert.equal(g.fulfillAcks,1);
    assert.equal(g.closedBudget.complete(),false);assert.equal(g.fontFinish,0);
    await feed('Network.loadingFinished',{requestId:'n'});assert.equal(g.fontFinish,1);
    assert(g.closedBudget.complete());assert.equal(p.snapshot().font_get,1);
    assert.equal(p.snapshot().font_response_finished,1);
    await feed('Fetch.requestPaused',{...e(),requestId:'second'});
    assert.equal(g.localReason,'DUPLICATE_FONT_ID');assert.equal(g.abortAck,1);
    assert.deepEqual(methods,['Fetch.fulfillRequest','Fetch.failRequest']);
    assert.equal(p.snapshot().font_get,1);
  }finally{await p.close();}
  assert.equal(p.snapshot().open_sockets,0);assert.equal(p.snapshot().upstream_connections,0);
  assert.equal(snapshot().dns_attempts,0);assert.equal(snapshot().blocked_connects,0);
});
test('native test adapter preserves Chrome network command and never opens a relay socket',async()=>{
  const {g,methods,feed}=harness(null,null);
  const before=snapshot().loopback_connects;
  await feed('Fetch.requestPaused',e());
  assert.equal(g.nativeFontAcks,1);assert.equal(g.fulfillAcks,0);
  assert.deepEqual(methods,['Fetch.continueRequest']);assert.equal(snapshot().loopback_connects,before);
  await feed('Network.loadingFailed',{requestId:'n'});
  assert(!g.closedBudget.complete());
});
test('real relay receives no HTTP for six rejected shapes',async()=>{
  const p=await fixture('B_PRELOAD_CSS');
  try {
    for(const corrupt of [q=>q.request.method='POST',q=>q.request.url='http://invalid.invalid/private',
      q=>q.frameId='other',q=>q.request.headers.Cookie='test',q=>q.redirectedRequestId='old',
      q=>delete q.networkId]){
      const {g,methods,feed}=harness(Number(new URL(p.url).port),null);
      const q=e();corrupt(q);await feed('Fetch.requestPaused',q);
      assert(g.stopping);assert.equal(g.closedBudget.snapshot().denials,1);
      assert.deepEqual(methods,['Fetch.failRequest']);
    }
    assert.equal(p.snapshot().font_get,0);
  }finally{await p.close();}
});
test('custom font glyph proof requires the actual fixture PostScript face and real glyphs',()=>{
  const f={postScriptName:'DejaVuSans',isCustomFont:true,glyphCount:12};
  assert(customGlyphs([f]));
  for(const other of [[],[f,f],[{...f,glyphCount:0}],[{...f,postScriptName:'Fallback'}],[{...f,isCustomFont:false}]])
    assert(!customGlyphs(other));
});
const ids=['first-contentful-paint','largest-contentful-paint','total-blocking-time','speed-index','cumulative-layout-shift'];
function report(){return {lighthouseVersion:'13.6.0',requestedUrl:DOCUMENT,finalUrl:DOCUMENT,finalDisplayedUrl:DOCUMENT,
  configSettings:{formFactor:'mobile',throttlingMethod:'provided',disableFullPageScreenshot:true,disableStorageReset:false,
    screenEmulation:{mobile:true,disabled:false}},
  categories:{performance:{score:0.82,auditRefs:ids.map((id,i)=>({id,weight:[10,25,30,10,25][i]}))}},
  audits:Object.fromEntries(ids.map(id=>[id,{numericValue:0.5,score:0.8,scoreDisplayMode:'numeric'}]))};}
test('fixed weighted actual audit values fail closed on simulated, invalid and reweighted reports',()=>{
  assert.deepEqual(metricsFrom(report()),{fcp:1,lcp:1,tbt:1,si:1,cls:500000});
  for(const corrupt of [r=>r.runtimeError={},r=>r.configSettings.throttlingMethod='simulate',
    r=>r.finalUrl=FONT,r=>r.audits[ids[0]].scoreDisplayMode='error',r=>r.categories.performance.auditRefs.pop(),
    r=>r.categories.performance.auditRefs[0].weight=20,r=>r.audits[ids[3]].numericValue=Infinity]){
    const r=report();corrupt(r);assert.throws(()=>metricsFrom(r));
  }
});
test('Lighthouse devtools log requires a single exact font GET, response and successful end',()=>{
  const arr=[{method:'Network.requestWillBeSent',params:{requestId:'n',documentURL:DOCUMENT,type:'Font',request:e().request}},
    {method:'Network.responseReceived',params:{requestId:'n',response:{status:200,mimeType:'font/woff2',url:FONT}}},
    {method:'Network.loadingFinished',params:{requestId:'n'}}];
  assert(seenByLighthouse(arr));
  assert(!seenByLighthouse([...arr,arr[0]]));assert(!seenByLighthouse(arr.slice(0,2)));
  assert(!seenByLighthouse([...arr,{method:'Network.loadingFailed',params:{requestId:'n'}}]));
  assert(!seenByLighthouse([...arr].reverse()));assert(!seenByLighthouse(null));
});
test('public receipt rejects arbitrary strings, keys and spurious success',()=>{
  assert(validateFontReceipt(emptyFontReceipt()));assert(!safeNextFont(emptyFontReceipt()));
  for(const change of [x=>x.passed=true,x=>x.cells[0].passed=true,
      x=>x.cells[1].stop='private',x=>x.cells[0].newKey='arbitrary',
      x=>x.cells[0].chrome='Chrome/1.2.3.4 raw',x=>x.cells[0].denied_pairs=[0],
      x=>x.cells[0].metrics={fcp:1,lcp:1,tbt:1,si:1,cls:'private'}]){
    const r=emptyFontReceipt();change(r);assert(!validateFontReceipt(r));
  }
});
