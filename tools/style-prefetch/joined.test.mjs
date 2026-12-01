import {test} from 'node:test';
import assert from 'node:assert/strict';
import {splitRum} from './joined.mjs';
const doc='https://staging.hirameki.dev/ja/',beacon='https://static.cloudflareinsights.com/beacon.min.js';
const url='https://staging.hirameki.dev/cdn-cgi/rum?fixture';
function model(){
  const request={method:'POST',url,hasPostData:true,postData:'fixture'};
  const log=[
    {method:'Network.loadingFinished',params:{requestId:'j'}},
    {method:'Network.requestWillBeSent',params:{requestId:'r',frameId:'f',loaderId:'l',type:'XHR',documentURL:doc,request,initiator:{type:'script',stack:{callFrames:[{url:beacon,scriptId:'script'}]}}}},
    {method:'Network.loadingFailed',params:{requestId:'r',type:'XHR',errorText:'net::ERR_BLOCKED_BY_CLIENT.Inspector',blockedReason:'inspector',canceled:false}}];
  const owner={page:'p',context:'c',session:'s',frame:'f',loader:'l'};
  return {frame:'f',loader:'l',localEvidence:[],log,
    operations:[{network:'j',url:beacon,type:'Script',pauseType:'Script',mime:'text/javascript',bytes:64,method:'GET'}],
    brokerDeliveries:[{handle:'jh',id:'j',reply:true,ack:true,disposed:true,response:true,terminal:true}],
    rumWire:{before:{...owner},after:{...owner},issuer:'j',session:'s',events:[{kind:'start',network:'r'},{kind:'pause',network:'r',handle:'h',type:'XHR',
      frame:'f',url,method:'POST',signals:[true,true,false]},{kind:'write',cmd:8,handle:'h',reason:'BlockedByClient'},
      {kind:'ack',cmd:8,resultEmpty:true},{kind:'failed',network:'r'}].map(e=>({...e,session:'s'}))}};
}
test('both orders of both independent signals, original ordered log intact',()=>{
 for(const a of [false,true])for(const b of [false,true]){
  const p=model(),v=p.rumWire.events;if(a)[v[0],v[1]]=[v[1],v[0]];if(b)[v[3],v[4]]=[v[4],v[3]];
  const before=structuredClone(p);assert.deepEqual(splitRum(p),[p.log[0]]);assert.deepEqual(p,before);
 }
});
const invalid={
 changedPage:p=>p.rumWire.after.page='other', changedContext:p=>p.rumWire.after.context='other',
 missingOwner:p=>delete p.rumWire.before, unbound:p=>p.rumWire.before.session='other',
 mixedSeries:p=>p.rumWire.attribution={}, wrongMime:p=>p.operations[0].mime='text/plain',
 oversized:p=>p.operations[0].bytes=98305,
 missingAck:p=>p.rumWire.events.splice(3,1),missingTerminal:p=>p.log.pop(),duplicate:p=>p.log.push(p.log[2]),
 response:p=>p.log[2].method='Network.responseReceived',foreignSession:p=>p.rumWire.events[1].session='x',
 unissuedAck:p=>p.rumWire.events[3].cmd++,wrongHandle:p=>p.rumWire.events[2].handle='other',
 noBody:p=>p.log[1].params.request.hasPostData=false,wrongFrame:p=>p.log[1].params.frameId='else',
 wrongLoader:p=>p.log[1].params.loaderId='else',malformedCaller:p=>delete p.log[1].params.initiator.stack,
 wrongCaller:p=>p.log[1].params.initiator.stack.callFrames[0].url=doc,foreignPath:p=>p.log[1].params.request.url=doc,
 responseInsteadOfFailure:p=>p.log[2].params.errorText='net::ERR_FAILED',canceled:p=>p.log[2].params.canceled=true,
 unverifiedScript:p=>p.brokerDeliveries[0].ack=false,extraOperation:p=>p.operations.push({network:'r',method:'POST',url}),
 localOverlap:p=>p.localEvidence.push({id:'r'}),wrongOrder:p=>p.log.reverse(),duplicateWrite:p=>p.rumWire.events.push(p.rumWire.events[2]),
 differentSignals:p=>p.rumWire.events[1].signals[2]=true};
for(const [name,mutate] of Object.entries(invalid))test(name,()=>{const p=model();mutate(p);assert.throws(()=>splitRum(p));});

import {runInNewContext} from 'node:vm';
import {readFileSync} from 'node:fs';
test('the immutable script waits for the real XHR error and status zero',()=>{
  const source=readFileSync(new URL('../rum-closed/fixture-beacon.js',import.meta.url),'utf8');
  let listener,request,opens=0,sends=0;
  const dataset={};
  class XHR{
    constructor(){request=this;}
    open(verb,path){assert.equal(verb,'POST');assert.equal(path,'/cdn-cgi/rum?fixture');opens++;}
    send(body){assert.equal(body,'fixture');sends++;}
  }
  runInNewContext(source,{document:{documentElement:{dataset}},XMLHttpRequest:XHR,
    addEventListener:(name,fn,options)=>{assert.equal(name,'pb-fixture-rum');assert.equal(options.once,true);listener=fn;}});
  assert.equal(sends,0);listener();assert.equal(opens,1);assert.equal(sends,1);
  assert.equal(dataset.rumFailure,undefined);request.status=200;request.onerror();assert.equal(dataset.rumFailure,undefined);
  request.status=0;request.onerror();assert.equal(dataset.rumFailure,'observed');
});
test('versioned delivered Beacon and independently paired query keep exact destination and delivered resource linkage',()=>{
  const p=model();
  const u=beacon+'/v'+'a'.repeat(32)+'1'.repeat(13);
  p.operations[0].url=u;
  p.log[1].params.initiator.stack.callFrames[0].url=u;
  p.rumWire.events.find(e=>e.kind==='pause').url=p.log[1].params.request.url=doc.replace('/ja/','/cdn-cgi/rum?')+'v=2';
  assert.deepEqual(splitRum(p),[p.log[0]]);
});
