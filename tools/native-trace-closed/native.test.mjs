import test from 'node:test';
import assert from 'node:assert/strict';
import {EventEmitter} from 'node:events';
import vm from 'node:vm';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
import {DOCUMENT,FONT} from '../font-ab-closed/config.mjs';
import {ClosedBudget} from './budget.mjs';
import {TraceReadBudget} from '../cdp-startup-diagnostic/trace-read-budget.mjs';
import {closedConfiguration,lhImport,makeObservation,emptyNative,validNative,checkTrace,projectTrace,projectReport,safeAfterNative} from './native.mjs';

const coords={requestedUrl:DOCUMENT,mainDocumentUrl:DOCUMENT,finalDisplayedUrl:DOCUMENT};
const ctx={gatherMode:'navigation',baseArtifacts:{URL:coords}};
function history(){
  return [{method:'Network.requestWillBeSent',params:{requestId:'d',frameId:'f',loaderId:'l',type:'Document',request:{url:DOCUMENT,method:'GET'}}},
    {method:'Network.responseReceived',params:{requestId:'d',response:{status:200,url:DOCUMENT,mimeType:'text/html'}}},
    {method:'Network.loadingFinished',params:{requestId:'d'}},
    {method:'Network.requestWillBeSent',params:{requestId:'n',frameId:'f',loaderId:'l',documentURL:DOCUMENT,type:'Font',request:{url:FONT,method:'GET'}}},
    {method:'Network.responseReceived',params:{requestId:'n',response:{status:200,url:FONT,mimeType:'font/woff2'}}},
    {method:'Network.loadingFinished',params:{requestId:'n'}}];
}
const auditWeights={'first-contentful-paint':10,'largest-contentful-paint':25,'speed-index':10,'total-blocking-time':30,'cumulative-layout-shift':25};
function syntheticReport(){
  return {lhr:{...coords,finalUrl:DOCUMENT,lighthouseVersion:'13.6.0',
    configSettings:{formFactor:'mobile',throttlingMethod:'provided',disableStorageReset:false,disableFullPageScreenshot:true,screenEmulation:{mobile:true,disabled:false}},
    categories:{performance:{score:0.81,auditRefs:Object.entries(auditWeights).map(([id,weight])=>({id,weight}))}},
    audits:{...Object.fromEntries(Object.keys(auditWeights).map(id=>[id,{score:0.8,scoreDisplayMode:'numeric',numericValue:0.5}])),
      'fixed-document-font':{scoreDisplayMode:'informative'}}},
    artifacts:{DevtoolsLog:history(),Trace:{traceEvents:[{name:'navigationStart',args:{data:{documentLoaderURL:DOCUMENT}}}]},FixedDocumentFont:true}};
}
test('pinned resolver keeps the five weighted audits and the probe; no BFCache navigation or full screenshot gatherer',async()=>{
  const {initializeConfig}=await lhImport('lighthouse/core/config/config.js');
  const cfg=await closedConfiguration(()=>{});
  const {resolvedConfig:r}=await initializeConfig('navigation',cfg,{logLevel:'silent'});
  assert.deepEqual(r.categories.performance.auditRefs.filter(x=>x.weight>0).map(x=>[x.id,x.weight]).sort(),Object.entries(auditWeights).sort());
  assert.deepEqual(r.artifacts.map(x=>x.id),['DevtoolsLog','Trace','NetworkUserAgent','Scripts','SourceMaps','Stacks','FixedDocumentFont']);
  assert.equal(r.settings.blankPage,'about:blank');assert.equal(r.settings.skipAboutBlank,false);
  const req=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
  assert.equal(req('lighthouse/package.json').version,'13.6.0');
  assert.equal(req('puppeteer-core/package.json').version,'25.18.1');
  assert.equal(req('devtools-protocol/package.json').version,'0.0.1727723');
  const protocol=req('devtools-protocol/json/browser_protocol.json');
  assert.deepEqual(protocol.version,{major:'1',minor:'3'});
  const page=protocol.domains.find(d=>d.domain==='Page');
  assert.equal(page.commands.find(q=>q.name==='getFrameTree').returns[0].$ref,'FrameTree');
  const props=page.types.find(t=>t.id==='Frame').properties;
  for(const name of ['id','loaderId','url'])assert(props.some(x=>x.name===name&&!x.optional));
  // Verify ordering inside the pinned real runner; the phase-driver test below
  // executes the same gatherer methods with modeled wire responses.
  const source=readFileSync(req.resolve('lighthouse/core/gather/navigation-runner.js'),'utf8');
  const body=source.slice(source.indexOf('async function _navigation('),source.indexOf('async function _cleanup({'));
  let cursor=-1;
  for(const op of ['await _navigate(navigationContext)','phaseState.baseArtifacts.URL = {',
    'finalDisplayedUrl: await navigationContext.driver.url()',"phase: 'stopSensitiveInstrumentation'",
    "phase: 'stopInstrumentation'",'await _cleanupNavigation(navigationContext)']){
    const next=body.indexOf(op);assert(next>cursor);cursor=next;
  }
});
test('real Lighthouse cleanup clears origin then disconnects caller-supplied page without a reload or navigation',async()=>{
  const {_cleanup}=await lhImport('lighthouse/core/gather/navigation-runner.js');
  const calls=[];
  await _cleanup({requestedUrl:DOCUMENT,resolvedConfig:{settings:{disableStorageReset:false,clearStorageTypes:['local_storage']}},
    driver:{defaultSession:{setNextProtocolTimeout(){},sendCommand:async m=>calls.push(m)},disconnect:async()=>calls.push('disconnect')}});
  assert.deepEqual(calls,['Storage.clearDataForOrigin','disconnect']);
});
function fakeTarget(change=''){
  const calls=[],windows=[];
  const traceReads=new TraceReadBudget(()=>{});
  let id=0,gets=0;
  const session=new EventEmitter();
  session.sendCommand=async(method,params={})=>{
    calls.push(method);
    const query={method,params,id:++id,sessionId:'P'};
    const ticket=traceReads.prepare(query,true);assert(ticket);traceReads.sent(ticket.ticket);
    const result=method==='IO.read'?{data:JSON.stringify(syntheticReport().artifacts.Trace),eof:true}:{};
    traceReads.reply({id:query.id,sessionId:'P',result});
    if(method==='Tracing.end'){
      const cp={stream:'synthetic'};
      traceReads.event({method:'Tracing.tracingComplete',params:cp,sessionId:'P'});
      session.emit('Tracing.tracingComplete',cp);
    }
    return result;
  };
  const g={traceReads,closedBudget:{markPhase:p=>windows.push(p)},sessions:new Map([['P',{frame:'f',ready:true}]]),
    primary:'P',stats:{fixture_documents:1,html200:true},events:{documentFrame:'f',documentLoader:'l'},
    async call(method,params){
      calls.push(method);
      if(method==='Page.getFrameTree'){
        gets++;
        return {frameTree:{frame:{id:'f',loaderId:change==='loader'&&gets>1?'other':'l',url:change==='blank'?'about:blank':DOCUMENT}}};
      }
      assert.equal(method,'Runtime.evaluate');
      assert(!params.expression.includes('fonts.load('));assert(!params.expression.includes('fetch('));
      const node={textContent:'Font comparison ABC 123',checkVisibility:()=>true,
        getBoundingClientRect:()=>({width:30,height:24,top:0,left:0,right:30,bottom:24})};
      const faces=[{family:'FixtureA',status:change==='unloaded'?'unloaded':'loaded'}];faces.status='loaded';
      // Execute the exact read-only renderer probe, with an in-memory DOM.
      const top={};const globals={top,self:top,location:{href:DOCUMENT},innerWidth:412,innerHeight:823,
        document:{URL:DOCUMENT,fonts:faces,querySelector:()=>node,querySelectorAll:()=>[node]},
        getComputedStyle:()=>({fontFamily:'FixtureA',fontSize:'24px'}),
        performance:{getEntriesByName:(n,k)=>k==='resource'?[{decodedBodySize:258624,transferSize:259000,responseEnd:30}]:[{startTime:80}]}};
      return {result:{value:vm.runInNewContext(params.expression,globals)}};
    }};
  return {g,session,calls,windows};
}
async function actualTrace(s){
  const {default:Trace}=await lhImport('lighthouse/core/gather/gatherers/trace.js');
  const t=new Trace(),c={driver:{defaultSession:s.session},gatherMode:'navigation',settings:{}};
  await t.startSensitiveInstrumentation(c);await t.stopSensitiveInstrumentation(c);
  assert.equal(t.getArtifact().traceEvents.length,1);
}
test('actual gatherer phase runner ends, reads and closes real Lighthouse trace reader before the bound read-only probe',async()=>{
  const s=fakeTarget(),r=emptyNative(),w=makeObservation(s.g,r);
  const {initializeConfig}=await lhImport('lighthouse/core/config/config.js');
  const c=(await initializeConfig('navigation',await closedConfiguration(w.afterTrace),{logLevel:'silent'})).resolvedConfig;
  const {collectPhaseArtifacts,getEmptyArtifactState,awaitArtifacts}=await lhImport('lighthouse/core/gather/runner-helpers.js');
  const rows=c.artifacts.filter(x=>['Trace','FixedDocumentFont'].includes(x.id));
  const a={...ctx,driver:{defaultSession:s.session},page:{},computedCache:new Map(),settings:c.settings,
    artifactDefinitions:rows,artifactState:getEmptyArtifactState()};
  for(const phase of ['startInstrumentation','startSensitiveInstrumentation','stopSensitiveInstrumentation','stopInstrumentation','getArtifact'])
    await collectPhaseArtifacts({...a,phase});
  const artifacts=await awaitArtifacts(a.artifactState);
  assert.equal(artifacts.FixedDocumentFont,true);assert.equal(artifacts.Trace.traceEvents.length,1);
  assert.deepEqual(s.calls,['Page.enable','Tracing.start','Tracing.end','IO.read','IO.close','Page.getFrameTree','Runtime.evaluate','Page.getFrameTree']);
  assert.equal(r.face.phase,'COMPLETE');assert(r.face.same_loader&&r.face.named_loaded&&r.face.css_selected&&r.face.visible_text);
  assert.equal(r.face.glyph_level,'UNVERIFIED');assert.equal(r.face.font_end_vs_fcp,'BEFORE');
  assert.deepEqual(r.trace_at_probe,{observation:'OWN_TRACE',adoptable:true,reads:1,completed:1,
    bytes:Buffer.byteLength(JSON.stringify(syntheticReport().artifacts.Trace)),eof:true,close_confirmed:true,
    pending:0,uncommitted:0,late:0,fault:false});
  s.g.traceReads.beginCleanup();s.g.traceReads.dispose();assert(w.finalSeal());
  assert.deepEqual(projectTrace(s.g.traceReads.snapshot()),r.trace_at_probe);
});
test('wrong loader, blank document and missing trace never publish a bound face',async()=>{
  for(const variant of ['loader','blank','no-trace','foreign']){
    const s=fakeTarget(variant),r=emptyNative(),w=makeObservation(s.g,r);
    if(variant!=='no-trace')await actualTrace(s);
    await assert.rejects(()=>w.afterTrace(variant==='foreign'?{...ctx,baseArtifacts:{URL:{...coords,requestedUrl:FONT}}}:ctx));
    assert(!r.face.same_loader);assert.equal(r.face.named_loaded,null);
    if(variant==='no-trace'||variant==='foreign')assert(!s.calls.includes('Runtime.evaluate'));
  }
});
test('a closed trace and visible selection do not invent a loaded face',async()=>{
  const s=fakeTarget('unloaded'),r=emptyNative(),w=makeObservation(s.g,r);await actualTrace(s);
  await w.afterTrace(ctx);assert(r.face.same_loader);assert.equal(r.face.named_loaded,false);
  assert.equal(r.face.glyph_level,'UNVERIFIED');assert(!r.passed);
});
test('unstarted trace that passes the legacy adoptable predicate cannot serve as an observed trace',()=>{
  const t=new TraceReadBudget(()=>{});assert(t.adoptable());assert(!checkTrace(t.snapshot()));
  const none=projectTrace(t.snapshot());assert.equal(none.observation,'NOT_OBSERVED');assert.equal(none.bytes,0);
  assert.equal(projectTrace(null),null);
  const sample={...t.snapshot(),observation:'OWN_TRACE',reads:2,completed:1,bytes:4,pending:1,uncommitted:0};
  assert.equal(projectTrace(sample).pending,1);assert(!checkTrace(sample));
  for(const bad of [{completed:3},{bytes:33554433},{late_events:65536},{failure:undefined},{eof:'private'}])
    assert.equal(projectTrace({...sample,...bad}),null);
  const fault=projectTrace({...sample,failure:'private test-only detail',late_events:1});
  assert(fault.fault);assert.equal(fault.late,1);assert(!JSON.stringify(fault).includes('private'));t.dispose();
});
test('report projection binds same-frame loader/request, native bytes/200 and metrics separately',()=>{
  const r=emptyNative();assert(projectReport(syntheticReport(),r));assert(r.lhr_font&&r.lhr_trace);
  assert.deepEqual(r.metrics,{fcp:1,lcp:1,si:1,tbt:1,cls:500000});
  for(const change of [p=>p.artifacts.DevtoolsLog.at(-2).params.response.fromDiskCache=true,
    p=>p.artifacts.DevtoolsLog[3].params.loaderId='other',p=>p.artifacts.DevtoolsLog.pop()]){
    const report=syntheticReport();change(report);projectReport(report,r);assert.equal(r.lhr_font,false);
  }
  const report=syntheticReport();report.lhr.categories.performance.auditRefs[0].weight=99;
  assert.throws(()=>projectReport(report,r));
});
test('public values are bounded; cold native qualification requires decoded font bytes and positive transfer',async()=>{
  const base=emptyNative();assert(validNative(base));assert(!safeAfterNative(base));
  const ledger=new ClosedBudget();
  for(const [id,url,type] of [['d',DOCUMENT,'Document'],['f',FONT,'Font']]){
    const row=ledger.begin({requestId:'handle'+id,networkId:id,request:{url},resourceType:type},'s','s');
    await ledger.acquire(row);ledger.acknowledge(row);assert(ledger.terminal(id,'s','s',true));
  }
  ledger.cleanup();
  const good=emptyNative(),target=fakeTarget();await actualTrace(target);
  const observation=makeObservation(target.g,good);await observation.afterTrace(ctx);
  Object.assign(good,{phase:'COMPLETE',chrome:'Chrome/158.0.0.1',sha256:'a'.repeat(64),protocol:'1.3',
    trace_readback:projectTrace(target.g.traceReads.snapshot()),budget:ledger.snapshot(),dispositions:ledger.dispositions(),
    branches:ledger.branches(),abort_acks:0,passed:true,
    http:{documents:1,font_get:1,font_response_finished:1,document_response_finished:1,denied_font:0,denied_other:0,
      connect_denied:0,upgrade_denied:0,upstream_connections:0,open_sockets:0,socket_errors:0,client_errors:0}});
  for(const key of ['trace_seal_after_cleanup','network_font_200','font_terminal','font_binding_complete','font_single_ack','no_font_failure','guard_clean_before_cleanup','process_closed','profile_deleted',
    'wire_closed','transport_closed','http_counts_exact','io_closed','binary_unchanged'])good[key]=true;
  projectReport(syntheticReport(),good);
  assert(validNative(good));
  for(const [field,value] of [['transfer','ZERO'],['transfer','UNKNOWN'],['font_bytes_match',false],['font_bytes_match',null]]){
    const x=structuredClone(good);x.face[field]=value;assert(!validNative(x));x.passed=false;assert(validNative(x));
  }
  for(const field of ['font_binding_complete','font_single_ack','no_font_failure','guard_clean_before_cleanup']){
    const x=structuredClone(good);x[field]=false;assert(!validNative(x));x.passed=false;assert(validNative(x));
  }
  for(const field of ['eof','reads','pending','close_confirmed','late','bytes','completed']){
    const x=structuredClone(good);x.trace_readback[field]=typeof good.trace_readback[field]==='boolean'?false:good.trace_readback[field]+1;
    assert(!validNative(x));
  }
  for(const change of [r=>r.passed=true,r=>r.face.glyph_level='PROVEN',r=>r.phase='arbitrary',r=>r.foo='raw',
    r=>r.chrome='Chrome/1.2.3.4 raw',r=>r.face.font_end_vs_fcp='arbitrary',r=>r.trace_closed=true,
    r=>r.trace_seal_after_cleanup=true,r=>r.trace_readback={raw:'unknown'},
    r=>r.protocol='1.3 details']){
    const r=emptyNative();change(r);assert(!validNative(r));
  }
});
