// Inert protocol inputs; no CDP values are injected into the native fixture.
import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {EventEmitter} from 'node:events';
import {Readable} from 'node:stream';
import {Scheduler} from './scheduler.mjs';
import {verifyPair} from './operations.mjs';
import {readResponse} from './https.mjs';
import {checkStylePairs} from './style-audit.mjs';
import {styleHints} from './style-hints.mjs';
const origin='https://staging.hirameki.dev', doc=origin+'/ja/', asset=origin+'/_nuxt/future.css';
const owner={session:'s',frame:'f',loader:'l',witness:'OTHER_FETCH'};
const tag='<link rel="prefetch" as="style" crossorigin="" href="/_nuxt/future.css">';
function bytes(s){return Buffer.from('<!doctype html><html><head>'+s+'</head><body></body></html>')}
function pair(url=asset,n='n'){
  const request={url,method:'GET',headers:url===doc?{}:{'Sec-Purpose':'prefetch'}};
  const a={sessionId:'s',params:{requestId:n,frameId:'f',loaderId:'l',documentURL:doc,type:url===doc?'Document':'Other',request}};
  const b={sessionId:'s',params:{requestId:'h'+n,networkId:n,frameId:'f',resourceType:url===doc?'Document':'Fetch',request:structuredClone(request)}};
  return [a,b];
}
function evidence(){
  const [a,b]=pair(),html=bytes(tag),o={network:'n',url:asset,type:'Other',pauseType:'Fetch',pauseMarked:true,method:'GET',mime:'text/css',bytes:5};
  const p={operations:[{network:'d',type:'Document',url:doc,mime:'text/html',bytes:html.length},o],
    styleDocument:html.toString('base64'),stylePauses:[{...b,startSessionId:'s'}],frame:'f',loader:'l',witness:'OTHER_FETCH',rumWire:{before:owner,session:'s'},
    brokerDeliveries:[{id:'d',ack:true,documentBodyDigest:createHash('sha256').update(html).digest('hex')},{id:'n',handle:'hn',ack:true,reply:true,response:true,disposed:true,terminal:true}],
    log:[{method:'Network.requestWillBeSent',params:a.params},{method:'Network.responseReceived',params:{requestId:'n',frameId:'f',loaderId:'l',type:'Other',response:{url:asset,status:200,mimeType:'text/css'}}},
      {method:'Network.loadingFinished',params:{requestId:'n',encodedDataLength:5}}]};
  return p;
}
test('existing registry, marker, private original lifecycle and immutable document agree',()=>{
  const p=evidence(),before=structuredClone(p);assert.deepEqual([...checkStylePairs(p,p.operations)],['n']);assert.deepEqual(p,before);
});
for(const [name,change] of Object.entries({
  tamperedDoc:p=>p.styleDocument=bytes('').toString('base64'),docAck:p=>p.brokerDeliveries[0].ack=false,noPause:p=>p.stylePauses=[],
  noMarker:p=>p.stylePauses[0].params.request.headers={},wrongNetwork:p=>p.stylePauses[0].params.networkId='other',frame:p=>p.log[0].params.frameId='x',
  loader:p=>p.log[0].params.loaderId='x',session:p=>p.stylePauses[0].sessionId='x',handle:p=>p.brokerDeliveries[1].handle='x',
  ack:p=>p.brokerDeliveries[1].ack=false,responseType:p=>p.log[1].params.type='Fetch',mime:p=>p.log[1].params.response.mimeType='text/javascript',
  disk:p=>p.log[1].params.response.fromDiskCache=true,status:p=>p.log[1].params.response.status=500,
  wrongURL:p=>p.log[1].params.response.url=doc,noTerminal:p=>p.log.pop(),duplicate:p=>p.log.push(p.log[1]),
  failed:p=>p.log[2].method='Network.loadingFailed',short:p=>p.log[2].params.encodedDataLength=0
}))test('independent audit rejects '+name,()=>{const p=evidence();change(p);assert.throws(()=>checkStylePairs(p,p.operations));});
for(const [name,source] of Object.entries({wrongAs:tag.replace('as="style"','as="script"'),media:tag.replace('as=', 'media="print" as='),
  wrongRel:tag.replace('prefetch','preload'),cross:tag.replace('crossorigin=""','crossorigin="use-credentials"'),
  duplicate:tag+tag,alias:tag+tag.replace('/_nuxt/future','/_nuxt/./future'),inert:'<template>'+tag+'</template>',
  body:'</head><body>'+tag,otherFile:tag.replace('.css','.js'),noHint:'',base:'<base href="/">'+tag,duplicateAttribute:tag.replace('as=', 'as="style" as=')})){
  test('before any asset read '+name,async()=>{
    const reads=[];const sched=new Scheduler(owner,async(op,_sig,charge)=>{
      reads.push(op.url);const buf=bytes(source);charge(buf.length);return {responseCode:200,mime:'text/html',bytes:buf.length,body:buf.toString('base64')};
    },()=>{},()=>{},'fixture');
    sched.add(...pair(doc,'d'));await Promise.all([...sched.tasks]);
    assert.throws(()=>sched.add(...pair()),/STYLE_HINT/);assert.deepEqual(reads,[doc]);sched.stop();
  });
}
test('valid direct head hint admitted and verified again before FIFO read',async()=>{
  const requests=[];const sched=new Scheduler(owner,async op=>{
    requests.push(op.url);const v=op.url===doc?bytes(tag):Buffer.from('a { }');
    return {responseCode:200,mime:op.url===doc?'text/html':'text/css',bytes:v.length,body:v.toString('base64')};
  },()=>{},()=>{},'fixture');
  assert.throws(()=>sched.add(...pair()),/STYLE_DOCUMENT/);
  sched.add(...pair(doc,'d'));await Promise.all([...sched.tasks]);sched.add(...pair());await Promise.all([...sched.tasks]);
  assert.deepEqual(requests,[doc,asset]);assert.deepEqual([...styleHints(bytes(tag))],[asset]);sched.stop();
});
for(const [name,mutate] of Object.entries({query:(a,b)=>a.params.request.url=b.params.request.url=asset+'?v=2',
  fragment:(a,b)=>a.params.request.url=b.params.request.url=asset+'#',otherOrigin:(a,b)=>a.params.request.url=b.params.request.url=asset.replace('staging.','image.'),
  nested:(a,b)=>a.params.request.url=b.params.request.url=asset.replace('future','sub/future'),
  head:(a,b)=>a.params.request.method=b.params.request.method='HEAD',post:(a,b)=>a.params.request.method=b.params.request.method='POST',
  marker:(a,b)=>b.params.request.headers={},reverse:(a,b)=>{a.params.type='Fetch';b.params.resourceType='Other'}})){
  test('deny before source '+name,()=>{const v=pair();mutate(...v);assert.throws(()=>verifyPair(...v,owner));});
}
test('same official HTTP adapter with a memory response: original marker and exact CSS MIME',async()=>{
  const op=verifyPair(...pair(),owner);
  for(const mime of ['text/css','text/javascript','application/json']){
    let attempts=0;
    const read=readResponse(op,new AbortController().signal,()=>{},{ua:'fixture',request:(options,reply)=>{
      attempts++;assert.equal(options.headers['sec-purpose'],'prefetch');assert.equal(options.method,'GET');
      const stream=Readable.from([Buffer.from('a { }')]);
      Object.assign(stream,{statusCode:200,headersDistinct:{'content-type':[mime]},rawHeaders:['content-type',mime],complete:true,trailers:{}});
      const req=new EventEmitter();req.destroy=()=>{};req.end=()=>reply(stream);return req;
    }});
    if(mime==='text/css')assert.equal((await read).bytes,5);else await assert.rejects(read,/STYLE_MIME/);
    assert.equal(attempts,1);
  }
});
