import test from 'node:test';
import assert from 'node:assert/strict';
import http from 'node:http';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {main} from './entry.mjs';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {PrefetchGateway,openPrefetchReceiver,validPrefetch,expectedPrefetchDenials,runPrefetch} from './prefetch.mjs';
import {PrefetchGateway as Prior} from '../prefetch-contract-closed/prefetch.mjs';
import {withClosedBudget} from '../prefetch-contract-closed/budget.mjs';
import {withMeasuredShutdown} from '../prefetch-contract-closed/native.mjs';
import {openPrivateDenials} from '../prefetch-contract-closed/private-denials.mjs';
import {install,snapshot} from '../connect-postflush-closed/net-guard.mjs';
install();

const doc='http://127.0.0.1:47500/fixture',item='http://127.0.0.1:47500/closed-prefetch.txt';
const events=(itemEvent=false)=>({requestId:itemEvent?'H2':'H1',networkId:itemEvent?'N2':'N1',frameId:'F',
  resourceType:itemEvent?'Other':'Document',request:{url:itemEvent?item:doc,method:'GET',headers:itemEvent?{'Sec-Purpose':'prefetch'}:{}}});
function control(G=PrefetchGateway,onCommand=async()=>{}){
  const issued=[];
  const wire=Object.assign(new EventTarget(),{readyState:WebSocket.OPEN,send(raw){
    const m=JSON.parse(raw);issued.push(m.method);
    Promise.resolve().then(()=>onCommand(m)).then(()=>wire.onmessage(JSON.stringify({id:m.id,result:{}})),()=>wire.onmessage(JSON.stringify({id:m.id,error:{code:-1}})));
  },close(){this.readyState=WebSocket.CLOSING;}});
  const g=new G(wire,()=>{});g.primary='S';g.sessions.set('S',{frame:'F',ready:true});
  const dispatch=(method,params,sessionId='S')=>g.receive(JSON.stringify({sessionId,method,params}));
  return {g,issued,dispatch,wire};
}
function get(server,path,headers={}){
  return new Promise((ok,bad)=>{
    const q=http.get(server.url,{path,headers:{Host:'127.0.0.1:47500',...headers},agent:false},r=>{
      let text='';r.setEncoding('utf8');r.on('data',s=>text+=s);r.on('error',bad);r.on('end',()=>ok([r.statusCode,text]));
    });q.on('error',bad);q.setTimeout(1500,()=>q.destroy(Error('timeout')));
  });
}
async function completeDoc(c){
  const e=events();
  await c.dispatch('Network.requestWillBeSent',{requestId:e.networkId,frameId:'F',loaderId:'L',type:'Document',request:e.request});
  await c.dispatch('Fetch.requestPaused',e);
  await c.dispatch('Network.responseReceived',{requestId:e.networkId,frameId:'F',loaderId:'L',type:'Document',
    response:{status:200,url:doc,mimeType:'text/html'}});
  await c.dispatch('Network.loadingFinished',{requestId:e.networkId});
}
const fetchPause=()=>({...events(true),resourceType:'Fetch'});
const start=()=>({requestId:'N2',frameId:'F',loaderId:'L',documentURL:doc,request:{url:item,method:'GET',headers:{}}});
const terminal=(c,method,params)=>c.dispatch(method,{requestId:'N2',...params});
const response=()=>({frameId:'F',loaderId:'L',response:{status:200,url:item,mimeType:'text/plain'}});

test('bounded prior and current real gateway decide differently only on the newly bound Fetch shape',async()=>{
  for(const [G,branch] of [[Prior,'PREFETCH_TYPE'],[PrefetchGateway,'ALLOW']]){
    const c=control(G);await completeDoc(c);await c.dispatch('Network.requestWillBeSent',start());
    await c.dispatch('Fetch.requestPaused',fetchPause());assert.equal(c.g.decision.first_item.branch,branch);
    assert.equal(c.issued.at(-1),branch==='ALLOW'?'Fetch.continueRequest':'Fetch.failRequest');
    if(G===PrefetchGateway)assert.equal(c.g.decision.fetch_binding,'BOUND_BEFORE_RELEASE');
  }
  for(const type of ['Other','Prefetch']){
    const c=control();await completeDoc(c);await c.dispatch('Fetch.requestPaused',{...fetchPause(),resourceType:type});
    assert.equal(c.g.decision.first_item.branch,'ALLOW');assert.equal(c.g.decision.fetch_binding,'NOT_EVALUATED');
  }
});
const cases=[
  ['missing start',()=>{},'none'],['foreign start',()=>{},'foreign'],['start identity reused',()=>{},'reuse'],
  ['start ID',n=>n.requestId='N3'],['start URL',n=>n.request.url=doc+'?x'],['document URL',n=>n.documentURL=doc+'?x'],
  ['start method',n=>n.request.method='POST'],['start loader',n=>n.loaderId='X'],['start frame',n=>n.frameId='X'],
  ['redirected start',n=>n.redirectResponse={}],['redirect indicator',n=>n.redirectHasExtraInfo=true],
  ['credential at start',n=>n.request.headers={Authorization:'DO_NOT_PRINT'}],['body at start',n=>n.request.postDataEntries=[]],
  ['conflicting start purpose',n=>n.request.headers={Purpose:'other'}],['missing start headers',n=>delete n.request.headers],
  ['foreign pause',()=>{},'foreign-pause'],['pause frame',(n,p)=>p.frameId='X'],['pause network ID',(n,p)=>p.networkId='N3'],
  ['missing handle',(n,p)=>p.requestId=''],['wrong method',(n,p)=>p.request.method='POST'],
  ['redirected pause',(n,p)=>p.redirectedRequestId='prior'],['wrong item URL',(n,p)=>p.request.url=item+'?x'],
  ['response stage',(n,p)=>p.responseStatusCode=200],['credential at pause',(n,p)=>p.request.headers.Cookie='DO_NOT_PRINT'],
  ['body at pause',(n,p)=>p.request.postDataEntries=[]],['unmarked',(n,p)=>p.request.headers={}],
  ['malformed marker',(n,p)=>p.request.headers={'Sec-Purpose':'prefetch,other'}],
  ['contradictory markers',(n,p)=>p.request.headers={Purpose:'prefetch','Sec-Purpose':'other'}],
  ['other route',(n,p)=>p.request.url=doc],['another type',(n,p)=>p.resourceType='XHR']
];
for(const [name,mutate,mode] of cases){
  test('closed guarded Fetch refuses '+name,async()=>{
    const c=control();await completeDoc(c);const n=start(),p=fetchPause();mutate(n,p);
    if(mode==='reuse')await c.dispatch('Network.requestWillBeSent',{...n,request:{...n.request,url:doc+'?other'}});
    if(mode!=='none')await c.dispatch('Network.requestWillBeSent',n,mode==='foreign'?'X':'S');
    await c.dispatch('Fetch.requestPaused',p,mode==='foreign-pause'?'X':'S');
    assert.deepEqual(c.issued.filter(x=>x==='Fetch.continueRequest'),['Fetch.continueRequest']);assert(c.g.stopping);
    assert.doesNotMatch(JSON.stringify(c.g.decision),/DO_NOT_PRINT|127\.0/);
  });
}
test('controlled CDP commands drive the actual gateway, marked HTTP GET, dual terminals and cleanup',async()=>{
  const home=mkdtempSync(join(tmpdir(),'pb-bound-receipt-'));
  try{
    const journal=openPrivateDenials(home);
    const background=process.env.PB_SYNTHETIC_HTTP_403==='1';
    if(!background){
      // The private journal can be opened only once per process. Run the
      // independent receipt and its parent aggregation in a fresh child.
      execFileSync(process.execPath,['--unhandled-rejections=strict','--test','--test-name-pattern=controlled CDP commands',fileURLToPath(import.meta.url)],
        {env:{PATH:'/usr/bin:/bin',LANG:'C',PB_SYNTHETIC_HTTP_403:'1'},stdio:'pipe',timeout:12000});
    }
    {
      const proxy=await openPrefetchReceiver(), G=withMeasuredShutdown(withClosedBudget(PrefetchGateway));
      const c=control(G,async m=>{
        if(m.method!=='Fetch.continueRequest')return;
        const second=m.params.requestId==='H2';
        const [code,html]=await get(proxy,second?item:doc,second?fetchPause().request.headers:{});
        assert.equal(code,200);
        if(!second){assert.match(html,/<link rel="prefetch" href="\/closed-prefetch.txt">/);assert.doesNotMatch(html,/<script|\bfetch\s*\(/i);}
      });
      try{
        if(background)assert.equal((await get(proxy,'/denied-control'))[0],403);
        await completeDoc(c);await c.dispatch('Network.requestWillBeSent',start());
        await c.dispatch('Fetch.requestPaused',fetchPause());await terminal(c,'Network.responseReceived',response());
        assert.equal(c.g.counts.responses,2);assert.equal(c.g.counts.finished,1);
        await terminal(c,'Network.loadingFinished');assert.equal(c.g.counts.finished,2);
        c.g.sealMeasurementBudget();c.g.beginCleanup();c.g.dispose();c.g.close();
        const close=new Event('close');Object.assign(close,{wasClean:true,code:1000});c.wire.dispatchEvent(close);
      }finally{await proxy.close();}
      const r={passed:!background,phase:'COMPLETE',chrome:'Chrome/1.2.3.4',binary_sha256:'a'.repeat(64),observed:true,
        http:proxy.stats(),pauses:c.g.counts,budget:c.g.closedBudget.snapshot(),decision:c.g.decision,
        branches:c.g.closedBudget.branches(),dispositions:c.g.closedBudget.dispositions(),cleanup:'COMPLETE',shutdown:c.g.shutdownEvidence()};
      assert.equal(r.http.marked_get,1);assert.equal(r.http.prefetch_finished,1);assert.equal(r.dispositions.finished,2);
      assert.equal(r.http.denied_http,+background);assert.equal(r.decision.fetch_binding,'BOUND_BEFORE_RELEASE');
      assert(validPrefetch(r));assert(!validPrefetch({...r,passed:background}));
      assert(!validPrefetch({...r,decision:{...r.decision,fetch_binding:'UNCONFIRMED'}}));
      assert(!validPrefetch({...r,pauses:{...r.pauses,finished:1}}));
      assert(!validPrefetch({...r,http:{...r.http,prefetch_finished:0}}));
      const wanted=expectedPrefetchDenials(r);
      assert.deepEqual(wanted,{HTTP:+background,CONNECT:0,UPGRADE:0,CDP:0});
      const denials=journal.finish(wanted);assert.equal(denials.status,'COMPLETE');
      assert.deepEqual(denials,journal.receipt());assert.equal(denials.events,+background);
      let result;
      const strict=await main({admission:()=>({sha:'a'.repeat(40),run:'123',attempt:1}),binaryReady:()=>true,
        run:async phase=>{assert.equal(phase,'PREFETCH');return {cell:r,denials};},write:v=>{result=v;}});
      assert.equal(strict,!background);assert.equal(result.closed_passed,!background);
      assert.equal(result.stage,'COMPLETE');assert.equal(result.prefetch.cell.observed,true);assert.equal(result.score_adopted,false);
    }
  }finally{rmSync(home,{recursive:true,force:true});}
});
test('missing, wrong, cached, failed, and repeated terminals do not corroborate delivery',async()=>{
  for(const issue of ['status','cache','ID','loader','url','failed','duplicate']){
    const c=control();await completeDoc(c);await c.dispatch('Network.requestWillBeSent',start());await c.dispatch('Fetch.requestPaused',fetchPause());
    const p=response();if(issue==='status')p.response.status=302;if(issue==='cache')p.response.fromPrefetchCache=true;
    if(issue==='ID')p.requestId='N3';if(issue==='loader')p.loaderId='X';if(issue==='url')p.response.url=doc;
    await terminal(c,'Network.responseReceived',p);await terminal(c,issue==='failed'?'Network.loadingFailed':'Network.loadingFinished');
    if(issue==='duplicate')await terminal(c,'Network.loadingFinished');assert(c.g.stopping);
  }
});
test('actual budget blocks pause 401 and waits for a slot at six in flight',async()=>{
  async function fill(c,count,hold){
    const b=c.g.closedBudget,rows=[];
    for(let i=0;i<count;i++){
      const row=b.begin({...fetchPause(),requestId:'BH'+i,networkId:'BN'+i},'S','S');
      await b.acquire(row);b.acknowledge(row);if(!hold)b.terminal(row.network,'S','S',true);rows.push(row);
    }
    return rows;
  }
  const full=control(withClosedBudget(PrefetchGateway));await fill(full,399,false);await completeDoc(full);
  await full.dispatch('Network.requestWillBeSent',start());await full.dispatch('Fetch.requestPaused',fetchPause());
  assert.equal(full.g.closedBudget.snapshot().pauses,401);assert.equal(full.g.closedBudget.branches().first.cause,'PAUSE_401');
  assert.deepEqual(full.issued,['Fetch.continueRequest','Fetch.failRequest']);
  const busy=control(withClosedBudget(PrefetchGateway));await completeDoc(busy);const rows=await fill(busy,6,true);
  await busy.dispatch('Network.requestWillBeSent',start());const held=busy.dispatch('Fetch.requestPaused',fetchPause());
  assert.equal(busy.g.closedBudget.snapshot().queued,1);assert.deepEqual(busy.issued,['Fetch.continueRequest']);
  for(const row of rows)busy.g.closedBudget.terminal(row.network,'S','S',true);
  await held;assert.equal(busy.g.closedBudget.snapshot().peak,6);assert.equal(busy.issued.length,2);
});
test('actual entry rejects a foreign environment before constructing a browser',async()=>{
  const before=snapshot();process.env.PB_TEST_ONLY='fixed';
  try{const r=await runPrefetch();assert(validPrefetch(r));assert.equal(r.phase,'ENVIRONMENT');assert.deepEqual(snapshot(),before);}
  finally{delete process.env.PB_TEST_ONLY;}
});
