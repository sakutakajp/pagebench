import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {once} from 'node:events';
import {pathToFileURL} from 'node:url';
import {readFile} from 'node:fs/promises';
import {GuardedB} from '../font-ab-closed/gateway.mjs';
import {DOCUMENT} from '../font-ab-closed/config.mjs';
import {withClosedBudget} from './budget.mjs';
import {cleanShutdown,validShutdown,withMeasuredShutdown} from './native.mjs';
import {install as installLoopbackGuard,snapshot} from '../connect-postflush-closed/net-guard.mjs';

const req=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const {WebSocketServer}=req('ws');
const {default:puppeteer}=await import(pathToFileURL(req.resolve('puppeteer-core')).href);
installLoopbackGuard();

// Actual pinned browser transport, real localhost socket and close callback.
// The fixed peer supplies protocol replies, without Chrome, a site, or DNS.
async function trial(t,mode){
  const server=new WebSocketServer({host:'127.0.0.1',port:0});
  await once(server,'listening');
  let peer;const requests=[];
  server.once('connection',p=>{
    peer=p;
    p.on('message',data=>{
      const m=JSON.parse(data);
      requests.push(m.method);
      const result=m.method==='Target.getBrowserContexts'?{browserContextIds:[]}:{};
      p.send(JSON.stringify({id:m.id,result,...(m.sessionId?{sessionId:m.sessionId}:{})}));
    });
  });
  const socket=new WebSocket('ws://127.0.0.1:'+server.address().port);
  t.after(async()=>{peer?.terminate();socket.close();await new Promise(resolve=>server.close(resolve));});
  await once(socket,'open');
  let emergencies=0;
  const Gateway=mode==='legacy'?withClosedBudget(GuardedB):withMeasuredShutdown(withClosedBudget(GuardedB));
  const g=new Gateway(socket,()=>{emergencies++;});
  const browser=await puppeteer.connect({transport:g,defaultViewport:null,protocolTimeout:2000});
  assert.equal(req('puppeteer-core/package.json').version,'25.18.1');
  g.primary='P';g.sessions.set('P',{ready:true,frame:'F'});
  await g.receive(JSON.stringify({sessionId:'P',method:'Fetch.requestPaused',params:{frameId:'F',resourceType:'Document',
    networkId:'n',requestId:'h',request:{url:DOCUMENT,method:'GET',headers:{}}}}));
  const terminal=JSON.stringify({sessionId:'P',method:'Network.loadingFinished',params:{requestId:'n'}});
  await g.receive(terminal);
  assert(requests.includes('Fetch.continueRequest'));assert(g.closedBudget.complete());assert.equal(g.stats.fatal,null);
  const before=g.closedBudget.snapshot();
  const closed=new Promise(resolve=>socket.addEventListener('close',resolve,{once:true}));
  if(mode==='peer-loss'){peer.terminate();await closed;assert.equal(g.stats.fatal,'CDP_LOST');}
  g.sealMeasurementBudget?.();
  if(mode==='late-terminal'){peer.send(terminal);await once(socket,'message');}
  if(mode==='post-seal-other'){peer.send(JSON.stringify({method:'Network.dataReceived',params:{},sessionId:'P'}));await once(socket,'message');}
  g.beginCleanup();g.dispose();
  if(mode==='unexpected-fail')g.fail('FIXTURE_RESPONSE');
  browser.disconnect();
  await closed;
  return {before,after:g.closedBudget.snapshot(),evidence:g.shutdownEvidence?.(),dispositions:g.closedBudget.dispositions(),
    faults:g.closedBudget.branches(),emergencies,fatal:g.stats.fatal};
}
test('production fixture and pinned Puppeteer issue dispose then disconnect synchronously',async()=>{
  const source=await readFile(new URL('../cdp-startup-diagnostic/fixture-runner.mjs',import.meta.url),'utf8');
  assert(source.includes('gateway?.beginCleanup?.();proxy?.disable?.();gateway?.dispose();browser?.disconnect();cleanupResult=await cleanupDiagnostic('));
});
test('previous gateway becomes unhealthy only after ordinary physical WebSocket teardown',async t=>{
  const x=await trial(t,'legacy');
  assert.equal(x.before.healthy,true);assert.deepEqual(x.after,{...x.before,healthy:false});
  assert.equal(x.emergencies,0);assert.equal(x.fatal,null);assert(x.dispositions.complete);assert.equal(x.faults.fault,null);
});
test('measured shutdown binds anticipated stop to client disconnect and a clean physical close',async t=>{
  const x=await trial(t,'normal');
  assert(validShutdown(x.evidence));assert(cleanShutdown(x.evidence,x.after));assert.equal(x.after.healthy,false);
  assert.equal(x.emergencies,0);assert.strictEqual(x.evidence.disconnect_stops,1);assert.equal(x.fatal,null);
  assert.equal(x.evidence.wire_close,'ORDERLY');
  assert.equal(snapshot().blocked_connects,0);assert.equal(snapshot().dns_attempts,0);
  for(const patch of [{phase:'SEALED'},{wire_close:'UNOBSERVED'},{other_stop:true},{measurement:null},{wire_error:true},{disconnect_stops:2},{unexpected:'unapproved'}])
    assert.equal(cleanShutdown({...x.evidence,...patch},x.after),false);
  assert.equal(cleanShutdown(x.evidence,{...x.after,coverage:'INCOMPLETE'}),false);
});
test('physical peer loss before intentional close is fatal and cannot be reclassified',async t=>{
  const x=await trial(t,'peer-loss');
  assert(x.emergencies>0);assert.equal(x.evidence.other_stop,true);assert.equal(x.evidence.wire_close,'UNEXPECTED');
  assert.equal(cleanShutdown(x.evidence,x.after),false);
});
test('a late duplicate terminal arrives from the physical peer and faults the real ledger',async t=>{
  const x=await trial(t,'late-terminal');
  assert.equal(x.evidence.late_message,true);assert.equal(x.faults.fault.code,'DUPLICATE_TERMINAL');
  assert.equal(cleanShutdown(x.evidence,x.after),false);
});
test('late traffic without a counter delta and a post-dispose fault each preclude passing',async t=>{
  const a=await trial(t,'post-seal-other');assert(a.evidence.late_message);assert.equal(cleanShutdown(a.evidence,a.after),false);
  const b=await trial(t,'unexpected-fail');assert(b.evidence.other_stop);assert.equal(cleanShutdown(b.evidence,b.after),false);
});
