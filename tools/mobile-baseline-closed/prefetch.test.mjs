import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import {PrefetchGateway,openPrefetchReceiver,validPrefetch,safeNextPrefetch,runPrefetch} from './prefetch.mjs';
import {install,snapshot} from '../connect-postflush-closed/net-guard.mjs';
import {withClosedBudget} from './budget.mjs';

install();
const doc='http://127.0.0.1:47500/fixture',item='http://127.0.0.1:47500/closed-prefetch.txt';
const host='127.0.0.1:47500';
function localGet(server,path,headers={},method='GET'){
  return new Promise((resolve,reject)=>{
    const q=http.request(server.url,{path,method,headers:{Host:host,...headers},agent:false,timeout:1500},r=>{
      let body='';r.setEncoding('utf8');r.on('error',reject);r.on('data',b=>body+=b);
      r.on('end',()=>resolve({status:r.statusCode,body}));
    });
    q.on('error',reject);q.on('timeout',()=>q.destroy(Error('TIMEOUT')));q.end();
  });
}
test('real local receiver counts the exact marked GET separately from independent rejections',async()=>{
  const s=await openPrefetchReceiver();
  try{
    assert.equal((await localGet(s,item,{'Sec-Purpose':'prefetch'})).status,403);
    const d=await localGet(s,doc);assert.equal(d.status,200);assert.match(d.body,/<link rel="prefetch"/);
    assert.doesNotMatch(d.body,/\bfetch\s*\(|<script|XMLHttpRequest|\.src\s*=/i);
    for(const [path,h,m] of [[item,{},'GET'],[item,{'Sec-Purpose':'not-prefetch'},'GET'],
         [item,{'Sec-Purpose':'prefetch',Cookie:'DUMMY'},'GET'],[item,{'Sec-Purpose':'prefetch'},'POST'],
         ['/private?t=SYNTHETIC',{},'GET']]){
      assert.equal((await localGet(s,path,h,m)).status,403);
    }
    assert.equal((await localGet(s,item,{'Sec-Purpose':'prefetch'})).status,200);
    assert.equal((await localGet(s,item,{'Sec-Purpose':'prefetch'})).status,403);
  }finally{await s.close();}
  assert.deepEqual(s.stats(),{documents:1,document_finished:1,marked_get:1,prefetch_finished:1,denied_http:7,
    denied_connect:0,denied_upgrade:0,errors:0,open:0,closed:true,overflow:false});
  assert.doesNotMatch(JSON.stringify(s.stats()),/SYNTHETIC|127\.0|private|DUMMY/);assert.equal(snapshot().blocked_connects,0);
});

test('actual two request gateway plus quota with synthetic Chrome event and ACK transport',async()=>{
  const commands=[];
  const wire={send(raw){const m=JSON.parse(raw);commands.push(m.method);
    queueMicrotask(()=>wire.onmessage(JSON.stringify({id:m.id,result:{}})));}};
  const G=withClosedBudget(PrefetchGateway),g=new G(wire,()=>{});
  g.primary='S';g.sessions.set('S',{frame:'F',ready:true});
  const dispatch=(method,params)=>g.receive(JSON.stringify({sessionId:'S',method,params}));
  for(const [i,url,type] of [[1,doc,'Document'],[2,item,'Other']]){
    const id='N'+i,request={method:'GET',url,headers:i===2?{'Sec-Purpose':'prefetch'}:{}};
    await dispatch('Network.requestWillBeSent',{requestId:id,request,frameId:'F',loaderId:'L',type});
    await dispatch('Fetch.requestPaused',{networkId:id,requestId:'H'+i,request,frameId:'F',resourceType:type});
    await dispatch('Network.responseReceived',{requestId:id,frameId:'F',loaderId:'L',type,
      response:{status:200,url,mimeType:i===2?'text/plain':'text/html'}});
    await dispatch('Network.loadingFinished',{requestId:id});
  }
  assert.deepEqual(commands,['Fetch.continueRequest','Fetch.continueRequest']);
  const c=g.counts;assert.deepEqual(c,{doc:1,prefetch:1,responses:2,finished:2,aborted:0,unknown_refusals:0});
  assert(g.closedBudget.complete());
  // Shapes below are synthetic and are never written by runPrefetch().
  const pass={passed:true,phase:'COMPLETE',chrome:'Chrome/1.2.3.4',binary_sha256:'a'.repeat(64),observed:true,
    http:{documents:1,document_finished:1,marked_get:1,prefetch_finished:1,denied_http:0,denied_upgrade:0,
      denied_connect:0,errors:0,open:0,closed:true,overflow:false},pauses:c,budget:g.closedBudget.snapshot(),cleanup:'COMPLETE'};
  assert(validPrefetch(pass));assert(safeNextPrefetch(pass));
  for(const [field,value] of [['observed',false],['phase','PRIVATE'],['http',{...pass.http,raw:'PRIVATE'}],
    ['http',{...pass.http,marked_get:0}],['http',{...pass.http,denied_connect:1}],['budget',{...pass.budget,active:1}],
    ['cleanup','UNKNOWN'],['pauses',{...pass.pauses,finished:1}]]){
    assert.equal(validPrefetch({...pass,[field]:value}),false);
  }
  await dispatch('Fetch.requestPaused',{networkId:'new',requestId:'refused',frameId:'F',resourceType:'Other',
      request:{url:item,method:'GET',headers:{}}});
  assert.equal(commands.at(-1),'Fetch.failRequest');assert.equal(g.closedBudget.snapshot().denials,1);assert(g.stopping);
});

test('unscrubbed environment cannot start runPrefetch',async()=>{
  process.env.PB_UNEXPECTED_FIXTURE_KEY='SYNTHETIC';
  try{
    const r=await runPrefetch();assert(validPrefetch(r));assert.equal(r.phase,'ENVIRONMENT');assert.equal(r.passed,false);
    assert.equal(r.http,null);assert.equal(r.pauses,null);assert.equal(r.budget,null);assert.equal(safeNextPrefetch(r),false);
    assert.doesNotMatch(JSON.stringify(r),/SYNTHETIC/);
  }finally{delete process.env.PB_UNEXPECTED_FIXTURE_KEY;}
});
