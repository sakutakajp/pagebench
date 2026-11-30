import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import {once} from 'node:events';
import {ClosedBudget,withClosedBudget,validBudget,BUDGET_REASONS,BUDGET_PATHS} from './budget.mjs';
import {install,snapshot as network} from '../connect-postflush-closed/net-guard.mjs';
install();
const session='primary';
function event(i,lane='Document') {return {requestId:'handle-'+i,networkId:'network-'+i,
  frameId:'frame',resourceType:lane,request:{method:'GET',url:i%2?'http://fixture.invalid/native':'http://fixture.invalid/font'}};}
function pause(b,i){return b.begin(event(i),session,session);}
async function bounded(promise,ms=5000){
  let timer;try{return await Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error('CONTROL_TIMEOUT')),ms);})]);}
  finally{clearTimeout(timer);}
}
function deferred(){let yes,no;const promise=new Promise((r,j)=>{yes=r;no=j;});return {promise,yes,no};}

test('ACK and bound terminal are both required in either order, foreign sessions release nothing', async()=>{
  for(const terminalFirst of [true,false]){
    const b=new ClosedBudget(),r=pause(b,1);await b.acquire(r);
    assert(b.terminal(r.network,'other',session,true));
    if(terminalFirst)b.terminal(r.network,session,session,true);else b.acknowledge(r);
    assert.equal(b.snapshot().active,1);assert(!b.complete());
    if(terminalFirst)b.acknowledge(r);else b.terminal(r.network,session,session,true);
    assert(b.complete());assert.equal(b.snapshot().active,0);
    assert.equal(b.begin({...event(2),networkId:r.network},session,session).error,'BINDING');
    assert.equal(b.begin({...event(2),requestId:r.handle},session,session).error,'BINDING');
  }
});
test('terminal ambiguity, failed/early terminals, unconfirmed and late cleanup cannot pass',async()=>{
  const b=new ClosedBudget(),r=pause(b,1);assert(!b.terminal(r.network,session,session,true));assert(!b.complete());
  const c=new ClosedBudget(),s=pause(c,0);await c.acquire(s);c.acknowledge(s);assert(!c.terminal(s.network,session,session,false));assert(!c.complete());
  const d=new ClosedBudget();assert(d.terminal('old',session,session,true));
  assert.equal(d.begin({...event(1),networkId:'old'},session,session).error,'BINDING');
  const e=new ClosedBudget(),t=pause(e,0);await e.acquire(t);e.acknowledge(t);e.cleanup();assert(!e.complete());
  const f=new ClosedBudget(),u=pause(f,0);await f.acquire(u);f.acknowledge(u);f.terminal(u.network,session,session,true);assert(f.complete());f.cleanup();
  const late=pause(f,1);assert.equal(late.error,'STOPPED');f.deny(late,late.error);assert(!f.complete());
});
test('queued reservations are atomically revoked on denial; redacted counts reconcile',async()=>{
  const b=new ClosedBudget();
  for(let i=0;i<6;i++)await b.acquire(pause(b,i));
  const wait=b.acquire(pause(b,7));
  const raw='https://private.invalid/VERY_SECRET?auth=VALUE';
  const r=b.begin({...event(8),request:{url:raw}},session,session);
  b.deny(r,'METHOD_OR_CREDENTIAL');b.deny(r,'UNKNOWN');
  await assert.rejects(wait,/STOPPED/);
  const s=b.snapshot();assert(validBudget(s));assert.equal(s.peak,6);assert.equal(s.queued,0);assert.equal(s.denials,1);
  assert.equal(s.paths[BUDGET_PATHS.indexOf('OTHER_REDACTED')],1);
  assert.equal(s.reasons[BUDGET_REASONS.indexOf('METHOD_OR_CREDENTIAL')],1);
  assert(!JSON.stringify(s).includes('private'));assert(!JSON.stringify(s).includes('SECRET'));assert(!JSON.stringify(s).includes('VALUE'));
});
test('the shared gateway meters 400 real loopback reads over both synthetic dispositions, blocks 401 before IO',async()=>{
  const driver=new Map(),held=[],sockets=new Set();
  let current=0,peak=0,native=0,relay=0,received=0,closed=0;
  const firstSix=deferred(),seventh=deferred();
  const server=http.createServer((req,res)=>{
    assert.equal(req.method,'GET');assert(['/native','/relay'].includes(req.url));
    if(req.url==='/native')native++;else relay++;
    current++;received++;peak=Math.max(peak,current);
    res.once('finish',()=>{current--;closed++;});
    if(received<=6)held.push(()=>res.end('ok'));else res.end('ok');
    if(received===6)firstSix.yes();if(received===7)seventh.yes();
  });
  server.on('connection',s=>{sockets.add(s);s.once('close',()=>sockets.delete(s));});
  server.listen(0,'127.0.0.1');await once(server,'listening');
  // The wire driver stands in for Chrome. Every issued disposition triggers
  // one actual HTTP GET and a modeled loadingFinished only after HTTP EOF.
  class Driver {
    primary=session;stopping=false;abortAck=0;localReason=null;
    fail(){this.stopping=true;}
    beginCleanup(){}
    async receive(raw){
      const m=JSON.parse(raw);
      if(m.method==='Fetch.requestPaused')return this.request(m.params,m.sessionId);
    }
    async request(e,id){
      driver.set(e.requestId,e);
      return this.call(e.resourceType==='Font'?'Fetch.fulfillRequest':'Fetch.continueRequest',{requestId:e.requestId},id);
    }
    async call(cmd,p) {
      if(cmd==='Fetch.failRequest')return {};
      const e=driver.get(p.requestId);
      await new Promise((resolve,reject)=>{
        const get=http.get({host:'127.0.0.1',port:server.address().port,agent:false,path:cmd==='Fetch.fulfillRequest'?'/relay':'/native'},r=>{
          r.resume();r.once('error',reject);r.once('end',()=>r.statusCode===200&&r.complete?resolve():reject(Error('HTTP')));
        });
        get.setTimeout(3000,()=>get.destroy(Error('TIMEOUT')));get.once('error',reject);
      });
      await this.receive(JSON.stringify({method:'Network.loadingFinished',sessionId:session,params:{requestId:e.networkId}}));
      return {};
    }
  }
  const Gateway=withClosedBudget(Driver),g=new Gateway();
  const send=i=>g.receive(JSON.stringify({method:'Fetch.requestPaused',params:event(i,i%2?'Document':'Font'),sessionId:session}));
  try{
    const first=Promise.all(Array.from({length:7},(_,i)=>send(i)));first.catch(()=>{});await bounded(firstSix.promise);
    assert.equal(received,6);assert.equal(g.closedBudget.snapshot().queued,1);
    held.shift()();await bounded(seventh.promise);for(const done of held.splice(0))done();await bounded(first);
    for(let i=7;i<400;i++)await send(i);
    assert.equal(closed,400);assert.equal(native,200);assert.equal(relay,200);assert.equal(peak,6);
    assert(g.closedBudget.complete());await send(400);
    const s=g.closedBudget.snapshot();assert(validBudget(s));assert.equal(s.pauses,401);assert.equal(s.issued,400);assert.equal(s.completed,400);
    assert.equal(s.peak,6);assert.equal(s.denials,1);assert.equal(s.reasons[BUDGET_REASONS.indexOf('LIMIT')],1);
    assert.equal(g.abortAck,1);assert(g.stopping);assert(!g.closedBudget.complete());assert.equal(received,400);
  }finally{
    for(const done of held.splice(0))done();const close=once(server,'close');
    const peers=Array.from(sockets,s=>once(s,'close'));server.close();server.closeAllConnections();await bounded(Promise.all([close,...peers]));
  }
  assert.equal(current,0);assert.equal(sockets.size,0);assert.equal(network().dns_attempts,0);assert.equal(network().blocked_connects,0);
});
test('foreign pause, invalid frame policy, and overflow never supply an allowance',async()=>{
  class Base{
    primary=session;stopping=false;abortAck=0;localReason='SCOPE';io=0;
    fail(){this.stopping=true;}
    request(e,id){return this.call('Fetch.failRequest',{requestId:e.requestId},id);}
    async call(cmd){assert.equal(cmd,'Fetch.failRequest');this.io++;}
    receive(raw){const m=JSON.parse(raw);return this.request(m.params,m.sessionId);}
  }
  const G=withClosedBudget(Base);
  const g=new G();await g.receive(JSON.stringify({method:'Fetch.requestPaused',sessionId:'other',params:event(1)}));
  assert.equal(g.closedBudget.snapshot().denials,1);assert.equal(g.io,0);assert(g.stopping);
  const a=new G();await a.request(event(2),session);assert.equal(a.io,1);assert.equal(a.closedBudget.snapshot().denials,1);assert(!a.closedBudget.complete());
  const b=new ClosedBudget();
  for(let i=0;i<65536;i++){const r=pause(b,i);b.deny(r,'STOPPED');}
  assert(validBudget(b.snapshot()));assert.equal(b.snapshot().coverage,'INCOMPLETE');assert.equal(b.snapshot().pauses,65535);assert(!b.complete());
});

test('fixed projection rejects extra data, sparse vectors and inconsistent cross-counts',()=>{
  const b=new ClosedBudget(),r=pause(b,0);b.deny(r,'SCOPE');const v=b.snapshot();
  assert(validBudget(v));assert(!validBudget({...v,raw:'untrusted'}));
  assert(!validBudget({...v,paths:Array(4)}));assert(!validBudget({...v,by_reason_path:Array(36).fill(0)}));
  assert(!validBudget({...v,healthy:true}));assert(!validBudget({...v,active:1}));
});

import {after} from 'node:test';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {validBranches,validDispositions} from './budget.mjs';
import {DOCUMENT,FONT} from '../font-ab-closed/config.mjs';
import {fixture} from '../font-ab-closed/fixture.mjs';
import {GuardedB} from '../font-ab-closed/gateway.mjs';
import {openPrivateDenials} from './private-denials.mjs';

// Real fixture policy dispatch and CDP command routing. Only Chrome's wire is
// modeled. Positive control additionally routes each continue to actual HTTP.
function actualGateway(onCommand=async()=>{}) {
  let gateway;
  const commands=[];
  const wire={send(raw){
    const cmd=JSON.parse(raw);
    commands.push(cmd.method);
    Promise.resolve().then(()=>onCommand(cmd)).then(
      ()=>gateway.receive(JSON.stringify({id:cmd.id,result:{}})),
      ()=>gateway.receive(JSON.stringify({id:cmd.id,error:{code:-1}})));
  }};
  const Guard=withClosedBudget(GuardedB);
  gateway=new Guard(wire,()=>{});
  gateway.primary=session;gateway.sessions.set(session,{frame:'frame',ready:true});
  return {gateway,commands};
}
function pauseWire(g,handle,networkId,type,url){
  return g.receive(JSON.stringify({method:'Fetch.requestPaused',sessionId:session,params:{
    requestId:handle,networkId,frameId:'frame',resourceType:type,request:{method:'GET',url,headers:{}}
  }}));
}
function finishedWire(g,networkId){
  return g.receive(JSON.stringify({method:'Network.loadingFinished',sessionId:session,params:{requestId:networkId}}));
}
function getFixture(proxy,url){
  return new Promise((resolve,reject)=>{
    const q=http.get(proxy.url,{agent:false,path:url,headers:{host:'127.0.0.1:47500'}},r=>{
      r.resume();r.on('end',()=>r.complete&&r.statusCode===200?resolve():reject(Error('FIXTURE')));
      r.on('error',reject);
    });
    q.on('timeout',()=>q.destroy(Error('TIMEOUT')));q.setTimeout(2500);q.on('error',reject);
  });
}
let home,receipt,expected=0;
function journal(){
  if(!receipt){home=mkdtempSync(join(tmpdir(),'pb-budget-control-'));receipt=openPrivateDenials(home);}
}
after(()=>{
  if(receipt)try {assert.equal(receipt.finish({HTTP:0,CONNECT:0,UPGRADE:0,CDP:expected}).status,'COMPLETE');}
  finally{rmSync(home,{recursive:true,force:true});}
});
test('two completed real fixture GETs, one CDP abort: plain duplicate navigation vs masked network identity collision',async()=>{
  journal();
  for(const reuse of [false,true]){
    const p=await fixture('B_PRELOAD_CSS');
    const {gateway:g,commands}=actualGateway(c=>{
      if(c.method==='Fetch.failRequest')return;
      assert.equal(c.method,'Fetch.continueRequest');
      const url=c.params.requestId==='one'?DOCUMENT:c.params.requestId==='two'?FONT:null;
      assert(url);return getFixture(p,url);
    });
    try{
      g.closedBudget.markPhase('LIGHTHOUSE');
      await pauseWire(g,'one','documentNetwork','Document',DOCUMENT);await finishedWire(g,'documentNetwork');
      await pauseWire(g,'two','fontNetwork','Font',FONT);await finishedWire(g,'fontNetwork');
      g.closedBudget.markPhase('FONT_OBSERVATION');
      await pauseWire(g,'three',reuse?'documentNetwork':'newDocumentNetwork','Document',DOCUMENT);
      assert.deepEqual(commands,['Fetch.continueRequest','Fetch.continueRequest','Fetch.failRequest']);
      const f=g.closedBudget.branches();assert(validBranches(f));expected++;
      assert.deepEqual(f.first,{cause:reuse?'NETWORK_REUSED':'POLICY_REJECT',phase:'POLICY',window:'FONT_OBSERVATION',
        command:'ABORT',route:'FIXED_DOCUMENT',kind:'Document',prior:reuse?'COMPLETE':'NONE',policy:'NAVIGATION'});
      g.beginCleanup();
      const d=g.closedBudget.dispositions();assert(validDispositions(d));
      assert.deepEqual(d,{pauses:3,issued:2,finished:2,denied:1,abort_sent:1,abort_ack:1,unresolved:0,complete:true});
      assert(!g.closedBudget.complete());
      const old=g.closedBudget.snapshot();assert.equal(old.reasons[BUDGET_REASONS.indexOf(reuse?'BINDING':'SCOPE')],1);
      assert.equal(old.coverage,'INCOMPLETE');assert.equal(g.closedBudget.branches().coverage,'COMPLETE');
      assert.equal(p.snapshot().font_response_finished,1);assert.equal(p.snapshot().document_response_finished,1);
      assert.equal(p.snapshot().receipts,2);assert.equal(p.snapshot().upstream_connections,0);
    }finally{await p.close();}
  }
});

test('invalid network and terminal-before-pause differ despite identical fixed path and abort ACK',async()=>{
  journal();
  for(const old of [false,true]){
    const {gateway:g,commands}=actualGateway();
    if(old)await finishedWire(g,'earlier');
    await pauseWire(g,'h',old?'earlier':undefined,'Document',DOCUMENT);expected++;
    const f=g.closedBudget.branches().first;
    assert.equal(f.cause,old?'TERMINAL_BEFORE_PAUSE':'NETWORK_INVALID');
    assert.equal(f.prior,old?'ORPHAN_TERMINAL':'NONE');
    assert.equal(f.command,old?'CONTINUE':'ABORT');assert.equal(f.policy,old?'NONE':'IDENTITY');
    assert.deepEqual(commands,['Fetch.failRequest']);assert.equal(g.abortAck,1);
  }
});

test('active versus completed handles cannot be revived, and a reused handle cannot attest an independent abort',async()=>{
  journal();
  for(const ended of [false,true]){
    const {gateway:g}=actualGateway();
    await pauseWire(g,'h','n','Document',DOCUMENT);if(ended)await finishedWire(g,'n');
    await pauseWire(g,'h','n2','Document',DOCUMENT);expected++;
    const b=g.closedBudget.branches();assert.equal(b.first.cause,'HANDLE_REUSED');
    assert.equal(b.first.prior,ended?'COMPLETE':'ACK_ONLY');
    const d=g.closedBudget.dispositions();assert.equal(d.abort_ack,1);assert.equal(d.complete,false);
  }
});

test('a mismatched command never goes on the wire; no context cannot be counted as a decided path',async()=>{
  journal();
  class Fault{
    primary=session;abortAck=0;stopping=false;
    constructor(mode){this.mode=mode;}
    fail(){this.stopping=true;}
    async receive(raw){const m=JSON.parse(raw);return this.request(m.params,m.sessionId);}
    request(e,s){return this.call('Fetch.continueRequest',{requestId:this.mode==='HANDLE'?'bad':e.requestId},this.mode==='SESSION'?'else':s);}
    call(){assert.fail('unexpected wire command');}
  }
  const G=withClosedBudget(Fault);
  for(const m of ['HANDLE','SESSION']){
    const g=new G(m);
    await assert.rejects(pauseWire(g,'h','n','Document',DOCUMENT));expected++;
    assert.equal(g.closedBudget.branches().first.cause,'COMMAND_'+m+'_MISMATCH');
    assert.equal(g.closedBudget.dispositions().abort_ack,0);assert(!g.closedBudget.dispositions().complete);
  }
  const orphan=new G('HANDLE');
  await assert.rejects(orphan.call('Fetch.continueRequest',{requestId:'arbitrary'},session));
  assert.deepEqual(orphan.closedBudget.branches().fault,{code:'UNBOUND_COMMAND',window:'SETUP'});
  assert.equal(orphan.closedBudget.branches().total,0);
});

test('a failed abort ACK, unrecognised raw fields or forged completed disposition never yields proof',async()=>{
  journal();
  const {gateway:g}=actualGateway(async cmd=>{if(cmd.method==='Fetch.failRequest')throw Error('controlled fixture failure');});
  await pauseWire(g,'h',undefined,'Document',DOCUMENT);expected++;
  const d=g.closedBudget.dispositions();assert.equal(d.abort_sent,1);assert.equal(d.abort_ack,0);
  assert.equal(d.unresolved,1);assert.equal(d.complete,false);assert(!g.closedBudget.complete());
  assert(!validDispositions({...d,complete:true}));assert(!validDispositions({...d,abort_sent:2}));const b=g.closedBudget.branches();
  assert(validBranches(b));assert(!validBranches({...b,first:{...b.first,private:'not permitted'}}));
  assert(!validBranches({...b,first:{...b.first,window:'arbitrary'}}));
});
