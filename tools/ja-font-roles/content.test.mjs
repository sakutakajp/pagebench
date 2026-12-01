// Original-shape synthetic protocol records; the native gate generates both halves itself.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Operations,verifyPair,verifyMime} from './operations.mjs';
import {checkContentPairs} from './content-audit.mjs';
const doc='https://staging.hirameki.dev/ja/';
const owner={session:'s',frame:'f',loader:'l',witness:'OTHER_FETCH'};
const query=new URL('/api/_content/query/control.json',doc);
query.searchParams.set('_params',JSON.stringify({first:true,where:[{_path:'/ja'}],sort:[{_stem:1,$numeric:true}]}));
function model(){
  const request={url:query.href,method:'GET',headers:{}};
  const a={sessionId:'s',params:{requestId:'n',frameId:'f',loaderId:'l',documentURL:doc,type:'Fetch',request}};
  const b={sessionId:'s',startSessionId:'s',params:{requestId:'h',networkId:'n',frameId:'f',resourceType:'XHR',request:structuredClone(request)}};
  const log=[{method:'Network.requestWillBeSent',params:a.params},
    {method:'Network.responseReceived',params:{requestId:'n',frameId:'f',loaderId:'l',type:'Fetch',response:{status:200,url:query.href,mimeType:'application/json'}}},
    {method:'Network.loadingFinished',params:{requestId:'n',encodedDataLength:15}}];
  const d={id:'n',handle:'h',reply:true,ack:true,response:true,terminal:true,disposed:true};
  return {a,b,p:{stylePauses:[],styleDocument:null,contentPauses:[b],log,rumWire:{before:owner,session:'s'},frame:'f',loader:'l',
    brokerDeliveries:[d],operations:[{type:'Fetch',pauseType:'XHR',pauseMarked:false,method:'GET',url:query.href,network:'n',mime:'application/json',bytes:15}],
    pairedPrefetchViews:0,witness:'OTHER_FETCH'}};
}
test('two independent policy decisions; one memory read and unchanged audit stream',async()=>{
  const {a,b,p}=model(),before=structuredClone(p);let reads=0;
  const ops=new Operations(owner,async(op,signal,charge)=>{
    assert.equal(op.kind,'HOME_METADATA');assert.equal(op.contentPair,true);assert.equal(op.pairedPrefetch,false);
    verifyMime(op,'application/json');charge(15);reads++;return {bytes:15};
  });
  ops.documentOK=true;await ops.run(a,b);assert.equal(reads,1);
  assert.equal(checkContentPairs(p),1);assert.deepEqual(p,before);
  await assert.rejects(ops.run(a,b));assert.equal(reads,1);
});
const denied={
  reversed:(a,b)=>{a.params.type='XHR';b.params.resourceType='Fetch'},
  otherURL:(a,b)=>{a.params.request.url=b.params.request.url=new URL('/_nuxt/example.js',doc).href},
  unknownQuery:(a,b)=>{a.params.request.url=b.params.request.url=query.href+'&extra=1'},
  unequalQuery:(a,b)=>b.params.request.url=query.href+'1',
  otherMethod:(a,b)=>{a.params.request.method=b.params.request.method='HEAD'},
  splitMethod:(a,b)=>b.params.request.method='HEAD',body:(a,b)=>b.params.request.hasPostData=true,
  markedNetwork:a=>a.params.request.headers.Purpose='prefetch',markedFetch:(a,b)=>b.params.request.headers['sEc-PuRpOsE']='prefetch',
  credential:(a,b)=>b.params.request.headers.Authorization='fixture',
  foreignStart:a=>a.sessionId='foreign',foreignPause:(a,b)=>b.sessionId='foreign',foreignFrame:(a,b)=>b.params.frameId='foreign',
  foreignLoader:a=>a.params.loaderId='foreign',foreignDocument:a=>a.params.documentURL=doc+'other',
  foreignID:(a,b)=>b.params.networkId='foreign',redirect:a=>a.params.redirectResponse={}
};
for(const [name,change] of Object.entries(denied))test('zero reads '+name,async()=>{
  const {a,b}=model();change(a,b);let reads=0;
  const ops=new Operations(owner,async()=>{reads++;return {}});
  ops.documentOK=true;await assert.rejects(ops.run(a,b));assert.equal(reads,0);
});
const invalid={
  responseType:p=>p.log[1].params.type='XHR',mime:p=>p.log[1].params.response.mimeType='text/html',
  status:p=>p.log[1].params.response.status=500,responseURL:p=>p.log[1].params.response.url=doc,
  cached:p=>p.log[1].params.response.fromServiceWorker=true,responseLoader:p=>p.log[1].params.loaderId='other',
  missing:p=>p.log.pop(),otherTerminal:p=>p.log[2].params.requestId='foreign',short:p=>p.log[2].params.encodedDataLength=0,
  reversed:p=>p.log.reverse(),duplicate:p=>p.log.push(p.log[1]),fail:p=>p.log[2].method='Network.loadingFailed',
  missingMarkerView:p=>delete p.operations[0].pauseMarked,
  noAck:p=>p.brokerDeliveries[0].ack=false,wrongHandle:p=>p.brokerDeliveries[0].handle='other',
  unbound:p=>p.contentPauses[0].sessionId='other',unboundStart:p=>p.contentPauses[0].startSessionId='other',
  noPause:p=>p.contentPauses=[],extraPause:p=>p.contentPauses.push(p.contentPauses[0]),prefetchCount:p=>p.pairedPrefetchViews=1
};
for(const [name,change] of Object.entries(invalid))test('audit rejects '+name,()=>{
  const {p}=model();change(p);assert.throws(()=>checkContentPairs(p));
});
