import assert from 'node:assert/strict';
import test from 'node:test';
import {Scheduler} from './scheduler.mjs';
import {memorySource} from './burst-source.mjs';
const ua='test',doc='https://staging.hirameki.dev/ja/',owner={frame:'f',loader:'l',session:'s'};
const spin=()=>new Promise(ok=>setImmediate(ok));
function pair(id,url=id===0?doc:'https://staging.hirameki.dev/_nuxt/a'+id+'.js',type=id===0?'Document':'Script',headers={}){
  const req={url,method:'GET',headers};
  return [{sessionId:'s',params:{requestId:'n'+id,type,frameId:'f',loaderId:'l',documentURL:doc,request:req}},
   {sessionId:'s',params:{requestId:'h'+id,networkId:'n'+id,resourceType:type,frameId:'f',request:req}}];
}
function harness(){
  let clock=0;const reads=[],issues=[],faults=[],pending=new Map();
  const read=(op,signal,charge)=>new Promise((res,rej)=>{
    reads.push(op.handle);pending.set(op.handle,()=>{charge(1);res({bytes:1})});
    signal.addEventListener('abort',()=>rej(Error('CANCELLED')),{once:true});
  });
  const q=new Scheduler(owner,read,v=>issues.push(v.handle),(why,h)=>{if(!q.closed){faults.push([why,h]);q.stop()}},ua,()=>clock);
  return {q,reads,issues,faults,respond:async i=>{pending.get('h'+i)();await spin()},release:i=>q.release('h'+i,'n'+i),time:t=>{clock=t;q.expire()}};
}
test('eager parser, document still unterminated, six leases, seventh waits, ordered drain',async()=>{
 const h=harness();h.q.add(...pair(0));for(let i=1;i<=10;i++)h.q.add(...pair(i));
 assert.deepEqual(h.reads,['h0']);await h.respond(0);assert.equal(h.reads.length,6);
 for(let i=5;i>=1;i--)await h.respond(i);
 assert.equal(h.reads.length,6);for(let i=5;i>=1;i--)h.release(i);
 assert.deepEqual(h.reads,Array.from({length:11},(_,i)=>'h'+i));
 for(let i=6;i<=10;i++){await h.respond(i);h.release(i)}h.release(0);
 const r=h.q.receipt();assert.equal(r.peak,6);assert.equal(r.ops,11);assert.equal(r.resumed,r.queued);
});
test('authenticated wait cannot read on timeout, premature or mismatched release, or cancellation',async()=>{
 for(const mode of ['deadline','early','foreign','cancel']){
  const h=harness();h.q.add(...pair(0));await h.respond(0);
  for(let i=1;i<=6;i++)h.q.add(...pair(i));
  assert.equal(h.reads.length,6);
  if(mode==='deadline'){h.time(20000);assert.deepEqual(h.faults,[['QUEUE_DEADLINE','h6']]);}
  if(mode==='early')assert.throws(()=>h.release(1),/PERMIT_STATE/);
  if(mode==='foreign')assert.throws(()=>h.q.release('h0','n1'),/PERMIT_STATE/);
  h.q.stop();assert.throws(()=>h.release(0),/PERMIT_STATE/);assert.equal(h.reads.length,6);await spin();
 }
 const h=harness();h.q.add(...pair(0));h.time(16000);assert.equal(h.faults[0][0],'PERMIT_DEADLINE');
});
test('total and retained payload bounds independent of concurrency; invalid pairs cannot queue',async()=>{
 const h=harness();h.q.add(...pair(0));await h.respond(0);
 for(const mutate of [v=>v[1].sessionId='x',v=>v[0].params.loaderId='x',v=>v[0].params.request.method='POST',
  v=>v[0].params.request.url='https://unapproved.invalid/',v=>v[1].params.request.headers.Cookie='dummy']){
  const p=pair(2);mutate(p);assert.throws(()=>h.q.add(...p));assert.equal(h.q.ids.size,1);
 }
 for(let i=1;i<400;i++)h.q.add(...pair(i));
 assert.throws(()=>h.q.add(...pair(400)),/REQUEST_TOTAL/);assert.throws(()=>h.q.add(...pair(1)),/REPLAY/);
 assert.equal(h.q.queue.length,394);assert.equal(h.reads.length,6);h.q.stop();await spin();
});
test('eighteen fixed representations through actual bounded scheduler; all reads, one genuine marker',async()=>{
 const f=await memorySource(20), replies=[];let failure;
 const q=new Scheduler(owner,f.read,r=>replies.push(r),(s)=>{failure=s;q.stop()},ua);
 for(const [i,url] of f.urls.entries()){
  const type=url===doc?'Document':url.endsWith('future.js')?'Fetch':url.endsWith('.css')?'Stylesheet':url.endsWith('woff2')?'Font':url.endsWith('.svg')?'Image':'Script';
  q.add(...pair(i,url,type,type==='Fetch'?{'Sec-Purpose':'prefetch'}:{}));
 }
 for(let i=0;i<500&&q.leases.size;i++){
  await new Promise(ok=>setTimeout(ok,2));
  while(replies.length){const r=replies.shift();q.release(r.handle,'n'+r.handle.slice(1))}
 }
 assert.equal(failure,undefined);f.verify();const proof=q.receipt();
 assert.equal(proof.ops,18);assert.equal(proof.peak,6);assert.equal(proof.httpPeak,6);assert(proof.queued>0&&proof.resumed===proof.queued);
});
