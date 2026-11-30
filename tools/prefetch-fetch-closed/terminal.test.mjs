import {after, before, test} from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import {mkdtempSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {setImmediate as turn} from 'node:timers/promises';
import {install, snapshot} from '../connect-postflush-closed/net-guard.mjs';
import {FIXTURE_URL} from '../cdp-startup-diagnostic/fixture-gateway.mjs';
import {PrefetchGateway, openPrefetchReceiver} from '../prefetch-contract-closed/prefetch.mjs';
import {withClosedBudget} from '../prefetch-contract-closed/budget.mjs';
import {withMeasuredShutdown} from '../prefetch-contract-closed/native.mjs';
import {openPrivateDenials} from '../prefetch-contract-closed/private-denials.mjs';

// The actual Slot52 measurement gateway, private denial writer and receiver.
// Only the CDP peer and its command/terminal order are simulated here.
const Gateway = withMeasuredShutdown(withClosedBudget(PrefetchGateway));
const itemUrl = new URL('/closed-prefetch.txt', FIXTURE_URL).href;
install();
let home, journal;
before(() => {
  home = mkdtempSync(join(tmpdir(), 'pb-terminal-'));
  journal = openPrivateDenials(home);
});
after(() => {
  try {
    const receipt = journal.finish({HTTP:0, CONNECT:0, UPGRADE:0, CDP:5});
    assert.equal(receipt.status, 'COMPLETE');
    assert.equal(receipt.cdp, 5);
    assert.equal(receipt.removed, true);
    assert.equal(snapshot().dns_attempts, 0);
    assert.equal(snapshot().blocked_connects, 0);
  } finally { rmSync(home, {recursive:true, force:true}); }
});

function event(kind) {
  const doc = kind === 'Document';
  return {
    requestId:doc ? 'doc-h' : 'item-h', networkId:doc ? 'doc-n' : 'item-n', frameId:'f', resourceType:kind,
    request:{url:doc ? FIXTURE_URL : itemUrl, method:'GET', headers:doc ? {} : {'Sec-Purpose':'prefetch'}},
  };
}

function controls(t) {
  const sent = [];
  const wire = Object.assign(new EventTarget(), {
    readyState:WebSocket.OPEN,
    send(raw) { sent.push(JSON.parse(raw)); },
    close() { this.readyState = WebSocket.CLOSING; },
  });
  const gateway = new Gateway(wire, () => {});
  gateway.primary = 'primary';
  gateway.sessions.set('primary', {frame:'f', ready:true});
  const send = (method, params, sessionId = gateway.primary) => wire.onmessage(JSON.stringify({method,params,sessionId}));
  const terminal = (method, requestId, sessionId) => send('Network.' + method, {requestId}, sessionId);
  const ack = cmd => wire.onmessage(JSON.stringify({id:cmd.id,sessionId:cmd.sessionId,result:{}}));
  async function pause(e, expected) {
    const n = sent.length;
    const settled = send('Fetch.requestPaused', e);
    await turn();
    assert.equal(sent.length, n + 1);
    const cmd = sent[n];
    assert.equal(cmd.method, expected);
    assert.equal(cmd.params.requestId, e.requestId);
    assert.equal(cmd.sessionId, gateway.primary);
    return {cmd, settled};
  }
  const start = e => send('Network.requestWillBeSent', {requestId:e.networkId,frameId:'f',loaderId:'l',type:e.resourceType,request:e.request});
  const response = e => send('Network.responseReceived', {
    requestId:e.networkId, frameId:'f',loaderId:'l',type:e.resourceType,
    response:{url:e.request.url,status:200,mimeType:e.resourceType==='Document'?'text/html':'text/plain'},
  });
  t.after(() => { gateway.sealMeasurementBudget(); gateway.beginCleanup(); gateway.dispose(); gateway.close(); });
  return {gateway,sent,start,pause,response,terminal,ack,budget:gateway.closedBudget};
}

async function completeDocument(c) {
  const doc = event('Document');
  await c.start(doc);
  const {cmd,settled} = await c.pause(doc, 'Fetch.continueRequest');
  await c.ack(cmd); await settled;
  await c.response(doc);
  await c.terminal('loadingFinished', doc.networkId);
  assert.equal(c.budget.snapshot().completed, 1);
}

function readFromFixture(server, e) {
  return new Promise((resolve, reject) => {
    const q = http.get(server.url, {path:e.request.url, agent:false,headers:{Host:new URL(FIXTURE_URL).host,...e.request.headers}}, res => {
      res.on('error',reject);
      res.on('end',() => resolve(res.statusCode));
      res.resume();
    });
    q.on('error',reject); q.setTimeout(1500,() => q.destroy(Error('FIXTURE_TIMEOUT')));
  });
}

test('issued item with real fixture 200 and matching terminal retains the reservation until continue ACK', async t => {
  const c = controls(t), server = await openPrefetchReceiver();
  t.after(() => server.close());
  for (const type of ['Document','Other']) {
    const e = event(type);
    await c.start(e);
    const {cmd,settled} = await c.pause(e,'Fetch.continueRequest');
    const completed = type==='Document' ? 0 : 1;
    await c.terminal('loadingFinished',e.networkId,'unrelated-session');
    await c.terminal('loadingFailed','untracked');
    assert.equal(c.budget.branches().fault,null);
    assert.equal(c.budget.snapshot().active,1);
    assert.equal(await readFromFixture(server,e),200);
    await c.response(e);
    await c.terminal('loadingFinished',e.networkId);
    assert.equal(c.budget.snapshot().active,1);
    assert.equal(c.budget.snapshot().completed,completed);
    assert.equal(c.gateway.counts.finished,completed + 1);
    await c.ack(cmd); await settled;
    assert.equal(c.budget.snapshot().active,0);
  }
  await server.close();
  assert.equal(server.stats().document_finished,1);
  assert.equal(server.stats().prefetch_finished,1);
  assert.equal(server.stats().marked_get,1);
  assert.equal(server.stats().errors,0);
  assert.equal(c.budget.complete(),true);
});

for (const method of ['loadingFinished','loadingFailed']) {
  test('denied item after abort ACK, matching '+method+' yields unissued fault without a continue',async t => {
    const c=controls(t);
    await completeDocument(c);
    const e=event('Fetch');
    await c.start(e);
    const {cmd,settled}=await c.pause(e,'Fetch.failRequest');
    assert.equal(c.gateway.decision.first_refused.branch,'PREFETCH_TYPE');
    assert.equal(cmd.params.errorReason,'BlockedByClient');
    await c.ack(cmd); await settled;
    assert.equal(c.budget.dispositions().complete,true);
    assert.equal(c.budget.branches().fault,null);
    await c.terminal(method,e.networkId);
    assert.deepEqual(c.budget.branches().fault,{code:'TERMINAL_BEFORE_ISSUE',window:'SETUP'});
    assert.deepEqual(c.budget.dispositions(),{pauses:2,issued:1,finished:1,denied:1,abort_sent:1,abort_ack:1,unresolved:0,complete:false});
    assert.equal(c.budget.snapshot().healthy,false);
    assert.deepEqual(c.sent.map(x=>x.method),['Fetch.continueRequest','Fetch.failRequest']);
  });
}

test('terminal during unacknowledged abort stops the pending command and late ACK cannot complete it',async t => {
  const c=controls(t);
  await completeDocument(c);
  const e=event('Fetch');
  const {cmd,settled}=await c.pause(e,'Fetch.failRequest');
  await c.terminal('loadingFailed',e.networkId);
  await settled; await c.ack(cmd);
  assert.equal(c.budget.branches().fault.code,'TERMINAL_BEFORE_ISSUE');
  assert.equal(c.budget.dispositions().abort_ack,0);
  assert.equal(c.budget.dispositions().unresolved,1);
  assert.equal(c.budget.dispositions().complete,false);
  assert.equal(c.gateway.stopping,true);
});

test('unmatched primary terminal does not release a handle and later id reuse is refused',async t => {
  const c=controls(t);
  await completeDocument(c);
  const e=event('Other');
  await c.terminal('loadingFinished',e.networkId);
  assert.equal(c.budget.branches().fault,null);
  assert.equal(c.budget.snapshot().issued,1);
  const {cmd,settled}=await c.pause(e,'Fetch.failRequest');
  await c.ack(cmd); await settled;
  assert.equal(c.budget.branches().first.cause,'TERMINAL_BEFORE_PAUSE');
  assert.equal(c.budget.branches().first.prior,'ORPHAN_TERMINAL');
  assert.equal(c.budget.complete(),false);
  assert.equal(c.budget.snapshot().issued,1);
});

test('duplicate primary terminal cannot account a second completion',async t => {
  const c=controls(t);
  await completeDocument(c);
  await c.terminal('loadingFinished',event('Document').networkId);
  assert.equal(c.budget.branches().fault.code,'DUPLICATE_TERMINAL');
  assert.equal(c.budget.snapshot().completed,1);
  assert.equal(c.budget.dispositions().complete,false);
  assert.equal(c.gateway.stopping,true);
});

test('new Fetch handle reusing completed network id is aborted even for a marked allowed item',async t => {
  const c=controls(t);
  await completeDocument(c);
  const e=event('Other');
  e.networkId=event('Document').networkId;
  const {cmd,settled}=await c.pause(e,'Fetch.failRequest');
  await c.ack(cmd); await settled;
  assert.equal(c.budget.branches().first.cause,'NETWORK_REUSED');
  assert.equal(c.budget.branches().first.prior,'COMPLETE');
  assert.equal(c.budget.snapshot().issued,1);
  assert.equal(c.budget.complete(),false);
});

test('issued item with matching failed terminal is a failure even after continue ACK',async t => {
  const c=controls(t);
  await completeDocument(c);
  const e=event('Other');
  await c.start(e);
  const {cmd,settled}=await c.pause(e,'Fetch.continueRequest');
  await c.ack(cmd); await settled;
  await c.terminal('loadingFailed',e.networkId);
  assert.equal(c.budget.branches().fault.code,'FAILED_TERMINAL');
  assert.equal(c.budget.snapshot().active,1);
  assert.equal(c.budget.snapshot().completed,1);
  assert.equal(c.budget.dispositions().complete,false);
  assert.equal(c.gateway.stopping,true);
});
