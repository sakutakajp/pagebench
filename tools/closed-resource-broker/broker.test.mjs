import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import {setImmediate as turn} from 'node:timers/promises';
import {gzipSync} from 'node:zlib';
import {openWorker} from './worker.mjs';
import {assets,doc,origin} from './resources.mjs';
import {Broker} from './broker.mjs';
import {decodeResponse} from './source.mjs';
import {gatewayFor,noForward} from './gateway.mjs';

const keys=Object.keys(assets);
const session='page',frame='main';
function ev(key,i){
  const [path,type]=assets[key],request={url:origin+path,method:'GET',headers:key==='PREFETCH'?{'Sec-Purpose':'prefetch'}:{}};
  return {start:{requestId:'n'+i,frameId:frame,loaderId:'l',documentURL:doc,request:structuredClone(request)},
    pause:{requestId:'f'+i,frameId:frame,networkId:'n'+i,resourceType:type,request},
    reply:{requestId:'n'+i,frameId:frame,loaderId:'l',response:{url:request.url,status:200,mimeType:assets[key][2]}}};
}
const end=(b,e)=>{b.event('Network.responseReceived',e.reply,session,session);b.event('Network.loadingFinished',{requestId:e.start.requestId},session,session);};
function fake(){const seen=[];return {seen,async read(key){seen.push(key);return {wireBytes:1,decodedBytes:1,responseHeaders:[],body:'YQ=='};}};}
async function one(b,key,i,alter=()=>{}){
  const e=ev(key,i);alter(e);b.start(e.start,session,session,frame);
  await b.pause(e.pause,session,session,frame,()=>Promise.resolve());end(b,e);
}
function get(proxy){
  return new Promise((ok,no)=>{
    const q=http.get(proxy,{path:doc,headers:{Host:new URL(doc).host},agent:false},r=>{r.resume();r.on('end',()=>ok(r.statusCode));});q.once('error',no);
  });
}
test('real Chromium gateway dispatch, actual private HTTP and separate ownerless browser route',async()=>{
  const w=await openWorker(),journal=[],proxy=await noForward((...fields)=>{journal.push(fields[0]);return true;});
  const commands=[], G=gatewayFor(w,()=>true);
  const wire=Object.assign(new EventTarget(),{readyState:WebSocket.OPEN,send(raw){
    const m=JSON.parse(raw);commands.push(m);queueMicrotask(()=>wire.onmessage(JSON.stringify({id:m.id,result:{}})));
  }});const g=new G(wire,()=>{});g.primary=session;g.sessions.set(session,{ready:true,frame});
  const event=(method,params)=>g.receive(JSON.stringify({method,params,sessionId:session}));
  let wireStats;
  try{
    assert.equal(await get(proxy.url),403);
    for(const [i,key] of keys.entries()){
      const e=ev(key,i);
      await event('Network.requestWillBeSent',e.start);await event('Fetch.requestPaused',e.pause);
      assert.equal(commands.at(-1).method,'Fetch.fulfillRequest');
      await event('Network.responseReceived',e.reply);await event('Network.loadingFinished',{requestId:e.start.requestId});
    }
    assert(g.broker.complete());assert.equal(g.broker.refusals,0);
    assert.deepEqual(commands.map(m=>m.method),Array(5).fill('Fetch.fulfillRequest'));
    const bodies=commands.map(m=>Buffer.from(m.params.body,'base64'));
    assert.match(bodies[0].toString(),/<link rel="prefetch"/);assert.match(bodies[1].toString(),/@font-face/);
    assert.match(bodies[2].toString(),/dataset.ready/);assert.equal(bodies[3].toString('ascii',0,4),'wOF2');
  }finally{await proxy.close();wireStats=await w.close();}
  assert.deepEqual(journal,['HTTP']);assert.equal(wireStats.received,5);assert.equal(wireStats.finished,5);
  assert.equal(wireStats.marked,1);assert.deepEqual(wireStats.byKind,Object.fromEntries(keys.map(k=>[k,1])));
  assert(wireStats.decodedBytes>wireStats.wireBytes);
  console.log(JSON.stringify({closed_source:wireStats,ownerless_proxy_status:403,ownerless_upstream:wireStats.received-5,
    gateway_commands:commands.length,broker:g.broker.counts,cdp:'CONTROLLED',renderer:'NOT_RUN'}));
});
for(const [label,change] of Object.entries({
  foreignFrame:e=>e.pause.frameId='other',foreignLoader:e=>e.start.loaderId='other',
  foreignDocument:e=>e.start.documentURL=doc+'?other',foreignID:e=>e.pause.networkId='other',
  body:e=>e.pause.request.postDataEntries=[],cookie:e=>e.pause.request.headers.Cookie='fixture',
  post:e=>e.pause.request.method='POST',redirect:e=>e.pause.redirectedRequestId='prior',
  query:e=>e.pause.request.url+='?x',wrongPort:e=>e.pause.request.url='http://127.0.0.1:1/fixture.js',
  otherAuthority:e=>e.pause.request.url='https://example.invalid/fixture.js',
  wrongType:e=>e.pause.resourceType='Document',startCredential:e=>e.start.request.headers.Authorization='fixture',
  pauseResponse:e=>e.pause.responseStatusCode=302,wrongStart:e=>e.start.request.url=doc,
})){
  test('pre-forward refusal '+label,async()=>{
    const src=fake(),denied=[],b=new Broker(src,(r,k)=>denied.push([r,k]));
    await one(b,'DOCUMENT',0);await assert.rejects(one(b,'SCRIPT',1,change));
    assert.deepEqual(src.seen,['DOCUMENT']);assert.equal(denied.length,1);assert(b.stopped);
  });
}
test('exact eligible URL without owned start and ownerless same authority fail before source',async()=>{
  for(const sid of [session,'ownerless']){
    const src=fake(),b=new Broker(src,()=>{}),e=ev('DOCUMENT',0);
    if(sid!=='page')b.start(e.start,session,session,frame);
    await assert.rejects(b.pause(e.pause,sid,session,frame,()=>{}));
    assert.equal(src.seen.length,0);
  }
});
test('natural prefetch requires marker; denied navigation twice; no cache or redirect adoption',async()=>{
  for(const mode of ['marker','nav','cached','early','duplicate']){
    const src=fake(),b=new Broker(src,()=>{});await one(b,'DOCUMENT',0);
    if(mode==='marker')await assert.rejects(one(b,'PREFETCH',1,e=>{e.pause.request.headers={};}));
    if(mode==='nav')await assert.rejects(one(b,'DOCUMENT',1));
    if(mode==='early')assert.throws(()=>end(b,ev('FONT',1)));
    if(mode==='duplicate')assert.throws(()=>end(b,ev('DOCUMENT',0)));
    if(mode==='cached'){
      const e=ev('FONT',1);b.start(e.start,session,session,frame);await b.pause(e.pause,session,session,frame,()=>{});
      e.reply.response.fromDiskCache=true;assert.throws(()=>end(b,e));
    }
    assert(!b.complete());assert.equal(b.refusals,1);
  }
});
test('401st pause cannot start HTTP or acquire a slot',async()=>{
  const src=await openWorker(),b=new Broker(src,()=>{});
  try {await one(b,'DOCUMENT',0);
  for(let i=1;i<400;i++)await one(b,'SCRIPT',i);
  const e=ev('STYLE',400);await assert.rejects(b.pause(e.pause,session,session,frame,()=>{}),/LIMIT/);
  assert.equal(b.counts.pauses,401);assert.equal(b.counts.started,400);
  }finally{const s=await src.close();assert.equal(s.received,400);assert.equal(s.finished,400);}
});
test('six reservations constrain real upstream calls until Chrome ACK and terminal; seventh waits',async()=>{
  const w=await openWorker(),b=new Broker(w,()=>{});
  try{
    await one(b,'DOCUMENT',0);
    const es=Array.from({length:7},(_,n)=>ev('SCRIPT',n+1));
    let acknowledge;const hold=new Promise(ok=>{acknowledge=ok;});
    for(const e of es)b.start(e.start,session,session,frame);
    const calls=es.map((e,i)=>b.pause(e.pause,session,session,frame,()=>i===0?hold:Promise.resolve()));
    await Promise.all(calls.slice(1,6));end(b,es[0]);await turn();
    assert.equal(b.counts.started,7);assert.equal(b.counts.peak,6);
    acknowledge();await Promise.all(calls);for(const e of es.slice(1))end(b,e);
    assert.equal(b.counts.finished,8);assert.equal(b.counts.peak,6);
  }finally{const s=await w.close();assert.equal(s.received,8);assert(s.peak<=6);}
});
test('gzip, MIME, response policy, cookie, size and cache are checked before fulfill',()=>{
  const body=Buffer.from('sample'),compressed=gzipSync(body);
  const h={'content-type':['text/css'],'content-encoding':['gzip'],'content-length':[String(compressed.length)],'cache-control':['no-store']};
  assert.equal(Buffer.from(decodeResponse('STYLE',200,h,compressed).body,'base64').toString(),'sample');
  for(const [status,delta,bytes] of [[302,{},compressed],[200,{location:['elsewhere']},compressed],[200,{'set-cookie':['sample']},compressed],
    [200,{'content-type':['text/html']},compressed],[200,{'cache-control':['max-age=500']},compressed],[200,{'content-encoding':['br']},compressed],
    [200,{'content-length':['0']},compressed],[200,{},Buffer.from('broken')]]){
    assert.throws(()=>decodeResponse('STYLE',status,{...h,...delta},bytes));
  }
  const bomb=gzipSync(Buffer.alloc(512*1024+1));assert.throws(()=>decodeResponse('STYLE',200,{...h,'content-length':[String(bomb.length)]},bomb));
});
test('Lighthouse resource proof requires five distinct ordered real-resource records',async()=>{
  const {auditNetwork}=await import('./report.mjs');
  const make=()=>keys.flatMap((k,i)=>{const e=ev(k,i);return [
    {method:'Network.requestWillBeSent',params:e.start},{method:'Network.responseReceived',params:e.reply},
    {method:'Network.loadingFinished',params:{requestId:e.start.requestId,encodedDataLength:0}}];});
  assert.deepEqual(auditNetwork(make()),Object.fromEntries(keys.map(k=>[k,0])));
  for(const mutate of [l=>l.pop(),l=>l.splice(3,3),l=>l.push(l[0]),l=>l[1].params.response.status=302,
    l=>l[1].params.response.fromPrefetchCache=true,l=>l[2].method='Network.loadingFailed',l=>l.reverse()]){
    const log=make();mutate(log);assert.throws(()=>auditNetwork(log));
  }
});
