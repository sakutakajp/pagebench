import test from 'node:test';
import assert from 'node:assert/strict';
import {existsSync,mkdtempSync,readFileSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import http from 'node:http';
import {Worker} from 'node:worker_threads';
import {once} from 'node:events';
import net from 'node:net';
import {fixture} from './fixtures.mjs';
import {openPrefetchReceiver} from './prefetch.mjs';
import {openPrivateDenials,recordSocketDenial,validDenialReceipt,socketShape} from './private-denials.mjs';
import {ClosedBudget} from './budget.mjs';
import {DOCUMENT,FONT} from '../font-ab-closed/config.mjs';
import {install,snapshot} from '../connect-postflush-closed/net-guard.mjs';
install();
const HOST='127.0.0.1:47500';
const OTHER='background-test.invalid',SECRET='secret_marker_test';
const docURL=new URL(DOCUMENT),fontURL=new URL(FONT);
function send(receiver,target,host=HOST,method='GET'){
  return new Promise((resolve,reject)=>{
    const q=http.request(receiver.url,{method,path:target,headers:{Host:host},agent:false},r=>{
      r.resume();r.on('error',reject);r.on('end',()=>r.complete?resolve(r.statusCode):reject(Error('INCOMPLETE')));
    });q.on('error',reject);q.setTimeout(2000,()=>q.destroy(Error('TIMEOUT')));q.end();
  });
}
function connect(receiver,target,host){
  return new Promise((resolve,reject)=>{
    // Always connect to the actual receiver's ephemeral loopback port. The
    // synthetic request-target never goes to a resolver or any other host.
    const s=net.createConnection({host:'127.0.0.1',port:Number(new URL(receiver.url).port)});
    let status='';s.once('connect',()=>s.write('CONNECT '+target+' HTTP/1.1\r\nHost: '+host+'\r\n\r\n'));
    s.setEncoding('utf8');s.on('data',x=>{status=(status+x).slice(0,100);});
    s.once('error',reject);s.once('end',()=>resolve(status.startsWith('HTTP/1.1 403')));
    s.setTimeout(2000,()=>s.destroy(Error('TIMEOUT')));
  });
}
test('strict authority, Host and path classification; alternate spellings, credentials and missing inputs stay ambiguous',()=>{
  const classify=(layer,url,host)=>socketShape(layer,{url,headers:{host}});
  assert.deepEqual(classify('HTTP',DOCUMENT,HOST),{target:'FIXTURE_HTTP',host:'MATCH',shape:'DOCUMENT_PATH'});
  assert.deepEqual(classify('HTTP',fontURL.pathname,HOST),{target:'FIXTURE_HTTP',host:'FROM_HOST_ONLY',shape:'FONT_PATH'});
  assert.deepEqual(classify('HTTP','http://'+OTHER+fontURL.pathname,HOST),{target:'OTHER_HTTP',host:'CONFLICT',shape:'FONT_PATH'});
  assert.deepEqual(classify('HTTP','/'+SECRET+'?'+SECRET,OTHER),{target:'OTHER_HTTP',host:'FROM_HOST_ONLY',shape:'OTHER_REDACTED'});
  assert.equal(classify('HTTP','http://'+OTHER+'/fixture?'+SECRET,OTHER).shape,'OTHER_REDACTED');
  const duplicateHost={url:DOCUMENT,headers:{host:HOST},headersDistinct:{host:[HOST,OTHER]}};
  assert.equal(socketShape('HTTP',duplicateHost).host,'UNKNOWN');
  assert.equal(socketShape('HTTP',{...duplicateHost,url:docURL.pathname}).target,'UNKNOWN');
  for(const raw of ['http://name:pass@'+OTHER+'/fixture','http://127.1:47500/fixture','http://0x7f000001:47500/fixture','https://'+OTHER+'/fixture','//'+OTHER+'/fixture'])
    assert.equal(classify('HTTP',raw,HOST).target,'UNKNOWN');
  assert.equal(classify('CONNECT','127.0.0.1:443','127.0.0.1:443').target,'FIXTURE_HOST_DIFFERENT_PORT');
  assert.equal(classify('CONNECT',HOST,HOST).target,'FIXTURE_CONNECT');
  assert.deepEqual(classify('CONNECT',OTHER+':443',OTHER+':443'),{target:'OTHER_HOST_443',host:'MATCH',shape:'NO_PATH'});
  for(const raw of [undefined,'','x'.repeat(2049),OTHER,OTHER+':65536'])assert.equal(classify('CONNECT',raw,HOST).target,'UNKNOWN');
});
test('distinct socket arrivals, denied outcomes, native HTTP progress and upstream zero reconcile independently at both receivers',async()=>{
  const home=mkdtempSync(join(tmpdir(),'pb-denial-shape-'));
  let a,b;
  try{
    const journal=openPrivateDenials(home);a=await fixture('B_PRELOAD_CSS');b=await openPrefetchReceiver();
    // Falsifier: a certified fixed document request with wrong METHOD contributes
    // to the exact same legacy denied_other bin as a foreign HTTP URL.
    assert.equal(await send(a,DOCUMENT,HOST,'POST'),403);
    assert.equal(await send(a,'http://'+OTHER+'/'+SECRET+'?'+SECRET,OTHER),403);
    assert(await connect(a,OTHER+':443',OTHER+':443'));
    assert.equal(await send(a,DOCUMENT),200);assert.equal(await send(a,FONT),200);
    // Emulate the fixed-document-looking path on a nonfixture host, and a
    // mismatched Host header. Neither request fetches anything.
    assert.equal(await send(a,'http://'+OTHER+docURL.pathname,HOST),403);
    assert(await connect(a,'127.0.0.1:443','127.0.0.1:443'));
    assert(await connect(b,HOST,HOST));
    assert.equal(await send(b,'/'+SECRET,HOST),403);
    assert.equal(await send(b,DOCUMENT),200);
    assert.equal(await send(b,'http://'+OTHER+'/closed-prefetch.txt',OTHER),403);
    // Calls through the inherited budget must hit this exact journal instance.
    const budget=new ClosedBudget(),row=budget.begin({networkId:'fixed',requestId:'fixed',resourceType:'Font',request:{url:FONT}},'s','s');
    budget.deny(row,'FIXED_ROUTE','POLICY','ABORT','FIXED_ROUTE');
    await a.close();await b.close();const sa=a.snapshot(),sb=b.stats();
    assert.equal(sa.denied_other,3);assert.equal(sa.denied_font,0);assert.equal(sa.connect_denied,2);
    assert.equal(sa.documents,1);assert.equal(sa.document_response_finished,1);assert.equal(sa.font_response_finished,1);
    assert.equal(sa.open_sockets+sb.open,0);assert.equal(sa.upstream_connections,0);
    assert.equal(snapshot().dns_attempts,0);assert.equal(snapshot().blocked_connects,0);
    const path=join(home,'closed-denials.fixed'),file=readFileSync(path,'utf8');
    assert(!file.includes(SECRET)&&!file.includes(OTHER)&&!file.includes(HOST));
    const expected={HTTP:sa.denied_other+sb.denied_http,CONNECT:sa.connect_denied+sb.denied_connect,UPGRADE:0,CDP:1};
    const r=journal.finish(expected);assert.equal(r.status,'COMPLETE');assert.equal(r.socket.coverage,'COMPLETE');
    assert.equal(r.events,9);assert(!existsSync(path));assert(validDenialReceipt(r));
    const has=filter=>r.socket.groups.some(g=>Object.entries(filter).every(([k,v])=>g[k]===v)&&g.count===1);
    assert(has({layer:'HTTP',bucket:'FIXED_DOCUMENT',reason:'METHOD',target:'FIXTURE_HTTP',phase:'BEFORE_DOCUMENT'}));
    assert(has({layer:'HTTP',shape:'OTHER_REDACTED',reason:'HOST',target:'OTHER_HTTP',host:'MATCH',phase:'BEFORE_DOCUMENT'}));
    assert(has({layer:'HTTP',shape:'DOCUMENT_PATH',target:'OTHER_HTTP',host:'CONFLICT',phase:'AFTER_DOCUMENT'}));
    assert(has({layer:'CONNECT',target:'OTHER_HOST_443',phase:'BEFORE_DOCUMENT'}));
    assert(has({layer:'CONNECT',target:'FIXTURE_HOST_DIFFERENT_PORT',phase:'AFTER_DOCUMENT'}));
    assert(has({layer:'CONNECT',target:'FIXTURE_CONNECT',phase:'BEFORE_DOCUMENT'}));
    assert(has({layer:'HTTP',shape:'PREFETCH_PATH',target:'OTHER_HTTP',phase:'AFTER_DOCUMENT'}));
    assert(!JSON.stringify(r).includes(SECRET)&&!JSON.stringify(r).includes(OTHER)&&!JSON.stringify(r).includes(HOST));
    const g=r.socket.groups[0];
    for(const groups of [[...r.socket.groups,g],r.socket.groups.slice(1),[{...g,raw:SECRET}],Array(7)])
      assert(!validDenialReceipt({...r,socket:{coverage:'COMPLETE',groups}}));
    assert.equal(recordSocketDenial('CONNECT','TUNNEL_DENIED','MISSING',{},'UNKNOWN'),false);
    assert.equal(journal.receipt().status,'INCOMPLETE');
  }finally{await a?.close();await b?.close();rmSync(home,{recursive:true,force:true});}
});


test('loss of socket-only evidence cannot certify original journal counts as complete or enable a receiver',async()=>{
  // A fresh isolate gets its own original singleton; no inherited token or
  // network client. The original journal stays real and uses a private file.
  const home=mkdtempSync(join(tmpdir(),'pb-denial-loss-'));
  try{
    const worker=new Worker(`
      const {parentPort,workerData:w}=require('node:worker_threads');
      (async()=>{
        const mod=await import(w.mod);
        const j=mod.openPrivateDenials(w.home);
        const baseRecorded=mod.recordDenial('HTTP','ROUTE','OTHER_REDACTED');
        const invalid=mod.recordSocketDenial('HTTP','ROUTE','OTHER_REDACTED',
          {url:'/test',headers:{host:'127.0.0.1:47500'}},'not-an-allowed-phase');
        const ready=mod.journalReady(), outcome=j.finish({HTTP:2,CONNECT:0,UPGRADE:0,CDP:0});
        parentPort.postMessage({baseRecorded,invalid,ready,verified:mod.validDenialReceipt(outcome),outcome});
      })().catch(()=>process.exitCode=1);`,{eval:true,env:{},workerData:{home,mod:new URL('./private-denials.mjs',import.meta.url).href}});
    let result;
    worker.once('message',message=>{result=message;});
    const [code]=await once(worker,'exit');assert.equal(code,0);
    assert(result);assert(result.baseRecorded);assert(!result.invalid);assert(!result.ready);assert(result.verified);
    assert.equal(result.outcome.events,2);assert.equal(result.outcome.status,'INCOMPLETE');assert(result.outcome.removed);
    assert.deepEqual(result.outcome.socket,{coverage:'INCOMPLETE',groups:[]});
  }finally{rmSync(home,{recursive:true,force:true});}
});
