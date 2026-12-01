// Offline fixtures only. All CDP messages and HTTP completions in this file are modeled.
import assert from 'node:assert/strict';
import test from 'node:test';
import {Scheduler} from './scheduler.mjs';
import {styleHints} from './style-hints.mjs';
import {checkContentPairs} from './content-audit.mjs';
import {createHash} from 'node:crypto';

const origin='https://staging.hirameki.dev',doc=origin+'/ja/';
const owner={session:'s',frame:'f',loader:'l',witness:'OTHER_FETCH'};
const css=i=>i<=34;
const file=i=>'/_nuxt/asset-'+i+(css(i)?'.css':'.js');
const hint=i=>'<link rel="prefetch" as="'+(css(i)?'style':'script')+'" href="'+file(i)+'" crossorigin="">';
const wrap=contents=>'<template data-fixture>'+contents+'</template>';
const html=head=>Buffer.from('<!doctype html><html><head>'+head+'</head><body></body></html>');
const marked=html(wrap(hint(1)));
const src=origin+file(1);
function pair(i){
  const request={url:i?origin+file(i):doc,method:'GET',headers:i?{'sec-purpose':'prefetch'}:{}};
  return [{sessionId:'s',params:{requestId:'n'+i,documentURL:doc,frameId:'f',loaderId:'l',type:i?'Other':'Document',request}},
    {sessionId:'s',params:{networkId:'n'+i,requestId:'h'+i,frameId:'f',resourceType:i?'Fetch':'Document',request:structuredClone(request)}}];
}
test('one directly owned head template can corroborate its direct CSS spelling',()=>{
  assert.deepEqual([...styleHints(marked)],[src]);
  assert.deepEqual([...styleHints(html(hint(1)))],[src]);
});
for(const [name,source] of Object.entries({
  plain:'<template>'+hint(1)+'</template>',extra:wrap(hint(1)).replace('data-fixture','data-fixture inert'),
  multiple:wrap(hint(1))+wrap(hint(2)),body:'</head><body>'+wrap(hint(1)),
  nested:wrap(wrap(hint(1))),mixed:wrap(hint(1)+'<span></span>'),
  duplicate:wrap(hint(1)+hint(1)),across:hint(1)+wrap(hint(1)),alias:hint(1)+wrap(hint(1).replace('/asset-','/./asset-')),
  foreign:wrap(hint(1).replace('href="/','href="https://example.invalid/')),params:wrap(hint(1).replace('.css"', '.css?v=1"')),
  extraPath:wrap(hint(1).replace('/_nuxt/','/else/')),cross:wrap(hint(1).replace('crossorigin=""','crossorigin="use-credentials"'))
}))test('unsupported template declaration: '+name,()=>assert.ok(!styleHints(html(source)).has(src)));
test('template nodes count against the original document limit',()=>{
  assert.throws(()=>styleHints(html(wrap('<i></i>'.repeat(32768)))),/STYLE_HINT/);
});
test('an inert declaration alone or an invalid pair causes zero CSS reads',async()=>{
  const calls=[];
  const read=async op=>{calls.push(op.url);return {mime:'text/html',bytes:marked.length,body:marked.toString('base64')}};
  const scheduler=new Scheduler(owner,read,()=>{},()=>{},'offline');
  scheduler.add(...pair(0));await Promise.all([...scheduler.tasks]);
  for(const mutate of [(a,b)=>{b.params.request.headers={}},(a,b)=>{b.sessionId='other'},(a,b)=>{a.params.loaderId='other'},
      (a,b)=>{a.params.request.method=b.params.request.method='POST'},(a,b)=>{b.params.networkId='other'}]){
    const [a,b]=pair(1);mutate(a,b);assert.throws(()=>scheduler.add(a,b));
  }
  assert.deepEqual(calls,[doc]);scheduler.stop();
});
test('400 authenticated operations, six leases held through release, FIFO 7th, 401st denied before read',async()=>{
  const body=html(wrap(Array.from({length:249},(_,i)=>hint(i+1)).join(''))),reads=[],replies=[],faults=[];
  const pending=new Map();
  const scheduler=new Scheduler(owner,(op,signal,charge)=>new Promise(resolve=>{
    assert.ok(!signal.aborted);reads.push(op.handle);
    const data=op.url===doc?body:Buffer.from(' ');
    pending.set(op.handle,()=>{charge(data.length);resolve({bytes:data.length,mime:op.url===doc?'text/html':op.stylePrefetch?'text/css':'text/javascript',body:data.toString('base64')})});
  }),r=>replies.push(r.handle),f=>faults.push(f),'offline',()=>0);
  const tick=()=>new Promise(r=>setImmediate(r));
  scheduler.add(...pair(0));pending.get('h0')();await tick();
  for(let i=1;i<400;i++)scheduler.add(...pair(i));
  assert.equal(reads.length,6);assert.equal(scheduler.leases.size,6);assert.equal(scheduler.queue.length,394);
  assert.throws(()=>scheduler.add(...pair(400)),/REQUEST_TOTAL/);
  pending.get('h1')();await tick();assert.equal(reads.length,6);
  scheduler.release('h1','n1');assert.equal(reads.length,7);
  for(let i=0;i<400;i++){
    if(i===1)continue;
    if(i>0){pending.get('h'+i)();await tick();}
    scheduler.release('h'+i,'n'+i);
  }
  const receipt=scheduler.receipt();
  assert.deepEqual(reads,Array.from({length:400},(_,i)=>'h'+i));
  assert.deepEqual(faults,[]);assert.equal(new Set(replies).size,400);
  assert.equal(receipt.peak,6);assert.equal(receipt.httpPeak,6);assert.equal(receipt.resumed,394);assert.equal(receipt.queued,394);scheduler.stop();
});
test('independent checker at 249 marked script/style observations and original terminals',()=>{
  const body=html(wrap(Array.from({length:249},(_,i)=>hint(i+1)).join('')));
  const p={styleDocument:body.toString('base64'),stylePauses:[],contentPauses:[],operations:[],brokerDeliveries:[],log:[],
    frame:'f',loader:'l',witness:'OTHER_FETCH',rumWire:{before:owner,session:'s'},pairedPrefetchViews:249};
  p.operations.push({network:'n0',type:'Document',pauseType:'Document',pauseMarked:false,url:doc,mime:'text/html',bytes:body.length});
  p.brokerDeliveries.push({id:'n0',ack:true,documentBodyDigest:createHash('sha256').update(body).digest('hex')});
  for(let i=1;i<=249;i++){
    const [a,b]=pair(i),url=a.params.request.url,mime=css(i)?'text/css':'text/javascript';
    p.operations.push({network:'n'+i,url,mime,bytes:1,type:'Other',pauseType:'Fetch',pauseMarked:true,method:'GET'});
    p.brokerDeliveries.push({id:'n'+i,handle:'h'+i,reply:true,ack:true,response:true,disposed:true,terminal:true});
    if(css(i))p.stylePauses.push({...b,startSessionId:'s'});
    p.log.push({method:'Network.requestWillBeSent',params:a.params},{method:'Network.responseReceived',params:{requestId:'n'+i,type:'Other',frameId:'f',loaderId:'l',response:{url,mimeType:mime,status:200}}},
      {method:'Network.loadingFinished',params:{requestId:'n'+i,encodedDataLength:1}});
  }
  assert.equal(checkContentPairs(p),0);
  p.log.splice(2,1);assert.throws(()=>checkContentPairs(p),/TRACE_BIND/);
});
