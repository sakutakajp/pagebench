// One fresh ordinary Chrome, native Fetch dispositions, fixed loopback receiver.
// The extra non-scoring Lighthouse artifact is collected after sensitive
// instrumentation stops and before cleanup. It sends no network command.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {fullBinaryHash} from '../font-ab-closed/native.mjs';
import {GuardedB} from '../font-ab-closed/gateway.mjs';
import {DOCUMENT,FONT} from '../font-ab-closed/config.mjs';
import {openGuarded} from '../cdp-startup-diagnostic/fixture-runner.mjs';
import {snapshot} from '../connect-postflush-closed/net-guard.mjs';
import {fixture} from './fixtures.mjs';
import {withClosedBudget,validBudget,validBranches,validDispositions} from './budget.mjs';

const req=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
export const lhImport=path=>import(pathToFileURL(req.resolve(path)).href);
const metrics={fcp:['first-contentful-paint',10],lcp:['largest-contentful-paint',25],si:['speed-index',10],
  tbt:['total-blocking-time',30],cls:['cumulative-layout-shift',25]};
const statKeys=['documents','font_get','font_response_finished','document_response_finished','denied_font',
  'denied_other','connect_denied','upgrade_denied','upstream_connections','open_sockets','socket_errors','client_errors'];
const boolKeys=['trace_closed','trace_bound_before_probe','trace_seal_after_cleanup','lhr_trace','lhr_font',
  'network_font_200','font_terminal','font_binding_complete','font_single_ack','no_font_failure','guard_clean_before_cleanup','process_closed','profile_deleted','wire_closed','transport_closed',
  'http_counts_exact','io_closed','binary_unchanged'];
const stages=['START','BINARY','PACKAGE','OPEN','MEASURE','REPORT','VERIFY','COMPLETE'];
const probeStages=['NOT_STARTED','TRACE','FRAME_BEFORE','FONT_READ','FRAME_AFTER','COMPLETE'];
const exact=(x,keys)=>!!x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const count=(n,limit=65535)=>Number.isSafeInteger(n)&&n>=0&&n<=limit;
const zeroIO=()=>{const n=snapshot();return n.installed&&!n.blocked_connects&&!n.dns_attempts;};
const probeId='fixed-document-font';
const blankFace=()=>({phase:'NOT_STARTED',same_loader:false,named_loaded:null,css_selected:null,visible_text:null,
  font_bytes_match:null,transfer:'UNKNOWN',font_end_vs_fcp:'UNKNOWN',glyph_level:'UNVERIFIED'});
export const emptyNative=()=>({passed:false,phase:'START',chrome:null,protocol:null,sha256:null,lighthouse:null,metrics:null,
  trace_at_probe:null,trace_readback:null,budget:null,branches:null,dispositions:null,http:null,abort_acks:null,face:blankFace(),hook_calls:0,
  ...Object.fromEntries(boolKeys.map(k=>[k,null]))});

const traceKeys=['observation','adoptable','reads','completed','bytes','eof','close_confirmed','pending','uncommitted','late','fault'];
function validTraceProjection(t){
  if(!exact(t,traceKeys)||!['OWN_TRACE','NOT_OBSERVED'].includes(t.observation)||
     !['adoptable','eof','close_confirmed','fault'].every(k=>typeof t[k]==='boolean')||
     !count(t.reads,1024)||!count(t.completed,t.reads)||!count(t.bytes,33554432)||
     !count(t.pending,4)||!count(t.uncommitted,4)||!count(t.late,65535))return false;
  if(t.observation==='NOT_OBSERVED'&&(t.reads||t.completed||t.bytes||t.eof||t.close_confirmed||t.pending||t.uncommitted))return false;
  return true;
}
// Extract only bounded data from the inherited trace-read guard. A partial
// positive is useful evidence of where export stopped, never a sealed trace.
export function projectTrace(s){
  if(!s||!(s.failure===null||typeof s.failure==='string'&&s.failure.length>0))return null;
  const t={observation:s.observation,adoptable:s.adoptable,reads:s.reads,completed:s.completed,bytes:s.bytes,
    eof:s.eof,close_confirmed:s.close_confirmed,pending:s.pending,uncommitted:s.uncommitted,
    late:s.late_events,fault:s.failure!==null};
  return validTraceProjection(t)?t:null;
}
const fullyRead=t=>!!t&&t.observation==='OWN_TRACE'&&t.adoptable&&t.eof&&t.close_confirmed&&
  t.reads>0&&t.completed===t.reads&&t.bytes>0&&t.pending===0&&t.uncommitted===0&&!t.fault&&t.late===0;
export const checkTrace=s=>fullyRead(projectTrace(s));
function frameMatch(tree,g){
  const f=tree?.frameTree?.frame,session=g.sessions.get(g.primary);
  if(!f||f.parentId||tree.frameTree.childFrames?.length||f.url!==DOCUMENT||!f.id||!f.loaderId||
    !session?.ready||f.id!==session.frame||g.events.documentFrame!==f.id||g.events.documentLoader!==f.loaderId||
    g.stopping||g.stats.fatal||g.stats.fixture_documents!==1||!g.stats.html200)return null;
  return {id:f.id,loader:f.loaderId};
}
// Only read existing page state. Never call document.fonts.load/check, request
// an inspector stylesheet, create a world, reconfigure CSS or fetch a font.
function faceRead(documentUrl,fontUrl){
  if(location.href!==documentUrl || document.URL!==documentUrl || self!==top) return null;
  const p=document.querySelector('p.a'),faces=[...document.fonts];
  if(!p||document.querySelectorAll('p.a').length!==1||faces.length!==1)return null;
  const style=getComputedStyle(p),rect=p.getBoundingClientRect();
  const resources=performance.getEntriesByName(fontUrl,'resource');
  const f=resources.length===1?resources[0]:null;
  const paints=performance.getEntriesByName('first-contentful-paint','paint');
  const paint=paints.length===1?paints[0].startTime:null;
  const end=f?.responseEnd;
  return {named_loaded:document.fonts.status==='loaded'&&faces[0].family==='FixtureA'&&faces[0].status==='loaded',
    css_selected:/^["']?FixtureA["']?$/.test(style.fontFamily)&&style.fontSize==='24px',
    visible_text:p.textContent==='Font comparison ABC 123'&&p.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})&&
      rect.width>0&&rect.height>0&&rect.top<innerHeight&&rect.bottom>0&&rect.left<innerWidth&&rect.right>0,
    font_bytes_match:f?f.decodedBodySize===258624:null,transfer:!f?'UNKNOWN':f.transferSize>0?'POSITIVE':f.transferSize===0?'ZERO':'UNKNOWN',
    font_end_vs_fcp:!Number.isFinite(paint)||!Number.isFinite(end)||paint<=0||end<=0?'UNKNOWN':
      Math.abs(end-paint)<=2?'COINCIDENT':end<paint?'BEFORE':'AFTER'};
}
const rendererKeys=['named_loaded','css_selected','visible_text','font_bytes_match','transfer','font_end_vs_fcp'];
const validRead=r=>exact(r,rendererKeys)&&rendererKeys.slice(0,3).every(k=>typeof r[k]==='boolean')&&
  [null,true,false].includes(r.font_bytes_match)&&['UNKNOWN','ZERO','POSITIVE'].includes(r.transfer)&&
  ['UNKNOWN','COINCIDENT','BEFORE','AFTER'].includes(r.font_end_vs_fcp);

export function makeObservation(g,r){
  let token=null;
  async function afterTrace(context){
    if (++r.hook_calls!==1 || context?.gatherMode!=='navigation' || context.baseArtifacts?.URL?.mainDocumentUrl!==DOCUMENT ||
       context.baseArtifacts?.URL?.requestedUrl!==DOCUMENT || context.baseArtifacts?.URL?.finalDisplayedUrl!==DOCUMENT)throw Error('CONTEXT');
    const face=r.face;
    face.phase='TRACE';
    r.trace_at_probe=projectTrace(g.traceReads.snapshot());
    r.trace_closed=fullyRead(r.trace_at_probe);
    if(!r.trace_closed)throw Error('TRACE');
    token=g.traceReads.seal();r.trace_bound_before_probe=g.traceReads.validSeal(token)&&checkTrace(token);
    if(!r.trace_bound_before_probe)throw Error('TRACE_SEAL');
    g.closedBudget.markPhase('FONT_OBSERVATION');
    const call=(m,p={})=>g.call(m,p,g.primary);
    face.phase='FRAME_BEFORE';
    const first=frameMatch(await call('Page.getFrameTree'),g);
    if(!first)throw Error('FRAME');
    face.phase='FONT_READ';
    const reply=await call('Runtime.evaluate',{expression:'('+faceRead.toString()+')('+JSON.stringify(DOCUMENT)+','+JSON.stringify(FONT)+')',
      returnByValue:true,silent:true,awaitPromise:false,includeCommandLineAPI:false,timeout:1500});
    const v=reply?.result?.value;
    if(reply.exceptionDetails||!validRead(v))throw Error('FONT_READ');
    face.phase='FRAME_AFTER';
    const last=frameMatch(await call('Page.getFrameTree'),g);
    if(!last||last.id!==first.id||last.loader!==first.loader)throw Error('FRAME');
    Object.assign(face,v,{same_loader:true,phase:'COMPLETE'});
    g.closedBudget.markPhase('LIGHTHOUSE');
  }
  return {afterTrace,finalSeal:()=>!!token&&g.traceReads.validSeal(token)&&checkTrace(g.traceReads.snapshot())};
}
export async function closedConfiguration(observe){
  const [{default:Gatherer},{Audit}]=await Promise.all([
    lhImport('lighthouse/core/gather/base-gatherer.js'),lhImport('lighthouse/core/audits/audit.js')]);
  class FontGatherer extends Gatherer {
    meta={supportedModes:['navigation']};
    async stopInstrumentation(ctx){await observe(ctx);}
    getArtifact(){return true;}
  }
  class FontAudit extends Audit {
    static get meta(){return {id:probeId,title:'Fixed document observation',description:'Read-only closed fixture observation.',
      scoreDisplayMode:'informative',requiredArtifacts:['FixedDocumentFont']};}
    static audit(){return {score:null};}
  }
  return {extends:'lighthouse:default',settings:{formFactor:'mobile',throttlingMethod:'provided',disableStorageReset:false,
    disableFullPageScreenshot:true,onlyAudits:[...Object.values(metrics).map(x=>x[0]),probeId]},
    artifacts:[{id:'FixedDocumentFont',gatherer:FontGatherer}],audits:[FontAudit]};
}
function boundFont(log){
  if(!Array.isArray(log)||log.length>16000)return false;
  const startOf=(m,type,url)=>m.method==='Network.requestWillBeSent'&&m.params?.type===type&&
    m.params?.request?.url===url&&m.params?.request?.method==='GET'&&!m.params.redirectResponse;
  const docs=log.filter(m=>startOf(m,'Document',DOCUMENT)),fonts=log.filter(m=>startOf(m,'Font',FONT));
  if(docs.length!==1||fonts.length!==1)return false;
  const d=docs[0].params,f=fonts[0].params;
  if(!f.frameId||f.frameId!==d.frameId||!f.loaderId||f.loaderId!==d.loaderId||f.documentURL!==DOCUMENT)return false;
  return [[d,DOCUMENT],[f,FONT]].every(([p,url])=>{
    if(!p.requestId)return false;
    const a=log.filter(m=>m.params?.requestId===p.requestId);
    const resp=a.filter(m=>m.method==='Network.responseReceived'),end=a.filter(m=>m.method==='Network.loadingFinished');
    const r=resp[0]?.params.response;
    return a.filter(m=>m.method==='Network.requestWillBeSent').length===1&&resp.length===1&&end.length===1&&
      a.findIndex(m=>m.method==='Network.requestWillBeSent')<a.indexOf(resp[0])&&a.indexOf(resp[0])<a.indexOf(end[0])&&
      !a.some(m=>m.method==='Network.loadingFailed')&&r?.status===200&&r.url===url&&!r.fromServiceWorker&&
      !r.fromDiskCache&&!r.fromPrefetchCache&&r.mimeType===(url===FONT?'font/woff2':'text/html');
  });
}
export function projectReport(report,r){
  const h=report?.lhr;
  if(!h||h.runtimeError||h.lighthouseVersion!=='13.6.0'||
    [h.requestedUrl,h.finalUrl,h.finalDisplayedUrl].some(u=>u!==DOCUMENT)||
    h.configSettings?.formFactor!=='mobile'||h.configSettings.throttlingMethod!=='provided'||
    h.configSettings.screenEmulation?.mobile!==true||h.configSettings.screenEmulation.disabled!==false||
    h.configSettings.disableFullPageScreenshot!==true||h.configSettings.disableStorageReset!==false)throw Error('REPORT');
  const category=h.categories?.performance;
  if(!Number.isFinite(category?.score)||category.score<0||category.score>1)throw Error('REPORT');
  const refs=category.auditRefs.filter(x=>x.weight>0);
  const values={};
  for(const [key,[id,weight]] of Object.entries(metrics)){
    const a=h.audits[id];
    if(!a||refs.length!==5||refs.filter(x=>x.id===id&&x.weight===weight).length!==1||a.scoreDisplayMode!=='numeric'||
      !Number.isFinite(a.score)||a.score<0||a.score>1||!Number.isFinite(a.numericValue)||a.numericValue<0||a.numericValue>1e6)throw Error('METRIC');
    values[key]=Math.round(a.numericValue*(key==='cls'?1e6:1));
  }
  r.metrics=values;r.lighthouse=h.lighthouseVersion;r.lhr_font=boundFont(report.artifacts?.DevtoolsLog);
  const events=report.artifacts?.Trace?.traceEvents;
  r.lhr_trace=Array.isArray(events)&&events.length>0&&events.some(e=>e.name==='navigationStart'&&e.args?.data?.documentLoaderURL===DOCUMENT);
  return report.artifacts?.FixedDocumentFont===true&&h.audits[probeId]?.scoreDisplayMode==='informative';
}
function complete(c){
  return c.phase==='COMPLETE'&&c.protocol==='1.3'&&fullyRead(c.trace_at_probe)&&fullyRead(c.trace_readback)&&
    traceKeys.every(k=>c.trace_at_probe[k]===c.trace_readback[k])&&c.metrics&&c.lighthouse==='13.6.0'&&c.lhr_font&&c.lhr_trace&&
    c.hook_calls===1&&c.face.phase==='COMPLETE'&&c.face.same_loader&&c.face.named_loaded&&c.face.css_selected&&c.face.visible_text&&
    c.face.font_bytes_match===true&&c.face.transfer==='POSITIVE'&&
    c.dispositions?.complete&&c.branches?.fault===null&&c.budget?.healthy&&c.budget.coverage==='COMPLETE'&&c.budget.pauses===2&&c.budget.completed===2&&c.budget.active===0&&
    c.budget.queued===0&&c.budget.denials===0&&c.branches?.coverage==='COMPLETE'&&c.branches.total===0&&c.abort_acks===0&&
    c.http?.documents===1&&c.http.document_response_finished===1&&c.http.font_get===1&&c.http.font_response_finished===1&&
    ['denied_font','denied_other','connect_denied','upgrade_denied'].every(k=>c.http[k]===0)&&
    c.sha256&&c.chrome&&boolKeys.every(k=>c[k]===true);
}
export function validNative(v){
  if(!exact(v,Object.keys(emptyNative()))||!stages.includes(v.phase)||typeof v.passed!=='boolean'||
    v.sha256!==null&&!(typeof v.sha256==='string'&&/^[a-f0-9]{64}$/.test(v.sha256))||
    v.chrome!==null&&!(typeof v.chrome==='string'&&/^Chrome\/\d{1,6}\.\d{1,6}\.\d{1,6}\.\d{1,6}$/.test(v.chrome))||
    ![null,'13.6.0'].includes(v.lighthouse)||![null,'1.3','OTHER_OR_UNKNOWN'].includes(v.protocol)||
    [v.trace_at_probe,v.trace_readback].some(t=>t!==null&&!validTraceProjection(t))||
    v.trace_closed===true&&!fullyRead(v.trace_readback)||v.trace_closed===false&&fullyRead(v.trace_readback)||
    v.trace_bound_before_probe===true&&!fullyRead(v.trace_at_probe)||
    v.trace_seal_after_cleanup===true&&(!fullyRead(v.trace_readback)||!fullyRead(v.trace_at_probe))||boolKeys.some(k=>![null,true,false].includes(v[k]))||
    v.http!==null&&(!exact(v.http,statKeys)||statKeys.some(k=>!count(v.http[k])))||
    v.metrics!==null&&(!exact(v.metrics,Object.keys(metrics))||Object.keys(metrics).some(k=>!count(v.metrics[k],k==='cls'?1e12:1e6)))||
    v.budget!==null&&!validBudget(v.budget)||v.branches!==null&&!validBranches(v.branches)||v.dispositions!==null&&!validDispositions(v.dispositions)||
    v.budget&&v.branches&&v.budget.denials!==v.branches.total||
    v.budget&&v.dispositions&&['pauses','issued'].some(k=>v.dispositions[k]!==v.budget[k])||
    v.budget&&v.dispositions&&(v.budget.denials!==v.dispositions.denied||v.budget.completed!==v.dispositions.finished)||
    v.abort_acks!==null&&!count(v.abort_acks)||!count(v.hook_calls,2))return false;
  const f=v.face;
  if(!exact(f,Object.keys(blankFace()))||!probeStages.includes(f.phase)||typeof f.same_loader!=='boolean'||
     f.glyph_level!=='UNVERIFIED'||['named_loaded','css_selected','visible_text','font_bytes_match'].some(k=>![null,true,false].includes(f[k]))||
     !['UNKNOWN','ZERO','POSITIVE'].includes(f.transfer)||!['UNKNOWN','COINCIDENT','BEFORE','AFTER'].includes(f.font_end_vs_fcp))return false;
  return v.passed===Boolean(complete(v));
}
export function expectedNativeDenials(v){
  if(!validNative(v)||!v.http||!v.budget||!v.http_counts_exact||v.budget.denials>=65535)return null;
  return {HTTP:v.http.denied_font+v.http.denied_other,CONNECT:v.http.connect_denied,UPGRADE:v.http.upgrade_denied,CDP:v.budget.denials};
}
export function safeAfterNative(v){
  return !!(validNative(v)&&v.chrome&&v.sha256&&v.process_closed&&v.profile_deleted&&v.wire_closed&&
    v.transport_closed&&v.io_closed&&v.binary_unchanged&&v.trace_readback!==null&&v.dispositions?.complete&&v.dispositions.unresolved===0&&
    v.branches?.fault===null&&v.budget.active===0&&v.budget.queued===0&&v.abort_acks===v.dispositions.abort_ack&&
    v.http&&!v.http.upstream_connections&&!v.http.socket_errors&&!v.http.open_sockets&&!v.http.client_errors&&expectedNativeDenials(v));
}
class NativeFont extends GuardedB{
  fontFinished=false;
  fontFailure=false;
  protocol=null;
  async call(method,...args){
    const result=await super.call(method,...args);
    if(method==='Browser.getVersion')this.protocol=result?.protocolVersion==='1.3'?'1.3':'OTHER_OR_UNKNOWN';
    return result;
  }
  async receive(raw){
    if(typeof raw==='string'&&raw.length<=1048576){
      let m;try{m=JSON.parse(raw);}catch{}
      if(m?.sessionId===this.primary&&this.fontActive.has(m.params?.requestId)){
        if(m.method==='Network.loadingFinished')this.fontFinished=true;
        if(m.method==='Network.loadingFailed')this.fontFailure=true;
      }
    }
    return super.receive(raw);
  }
}
export async function runNative(){
  const r=emptyNative();let ctx,source,timer,watch,wireClosed=false,wireEnd;
  try{
    if(process.getuid()===0||process.env.CHROME_PATH!=='/opt/google/chrome/chrome'||
      Object.keys(process.env).some(k=>!['HOME','TMPDIR','PATH','LANG','LC_ALL','CHROME_PATH'].includes(k))||!zeroIO())throw Error('ENV');
    r.phase='BINARY';r.sha256=await fullBinaryHash();
    r.phase='PACKAGE';const {default:lighthouse}=await lhImport('lighthouse');
    r.phase='OPEN';ctx=await openGuarded(withClosedBudget(NativeFont),async()=>source=await fixture('B_PRELOAD_CSS'));
    wireEnd=new Promise(resolve=>ctx.gateway.wire.addEventListener('close',()=>{wireClosed=true;resolve();},{once:true}));
    if(!/^Chrome\/\d{1,6}\.\d{1,6}\.\d{1,6}\.\d{1,6}$/.test(ctx.chrome)||ctx.gateway.fetchEnabled!==1||ctx.gateway.fetchOmitted!==0)throw Error('OPEN');
    r.chrome=ctx.chrome;r.protocol=ctx.gateway.protocol;if(r.protocol!=='1.3')throw Error('PROTOCOL');
    watch=makeObservation(ctx.gateway,r);
    const config=await closedConfiguration(watch.afterTrace);
    ctx.gateway.closedBudget.markPhase('LIGHTHOUSE');
    r.phase='MEASURE';
    const timeout=new Promise((_,reject)=>{timer=setTimeout(()=>{ctx.gateway.fail('FIXTURE_STOP');reject(Error('DEADLINE'));},90000);});
    const report=await Promise.race([lighthouse(DOCUMENT,{logLevel:'silent'},config,ctx.page),timeout]);
    clearTimeout(timer);ctx.gateway.closedBudget.markPhase('POST_LIGHTHOUSE');
    r.phase='REPORT';if(!projectReport(report,r))throw Error('GATHERER');
    r.phase='VERIFY';r.binary_unchanged=r.sha256===await fullBinaryHash();if(r.binary_unchanged)r.phase='COMPLETE';
  }catch{/* Publish only observed fixed states. */}
  finally{
    clearTimeout(timer);
    if(ctx){
      const g=ctx.gateway,font=g.events.snapshot();
      r.guard_clean_before_cleanup=!g.stats.fatal&&!g.stopping;
      r.font_binding_complete=font.coverage==='COMPLETE_BOUNDED_WINDOW'&&!font.overflow&&
        font.network_font_starts===1&&font.font_pauses===1&&font.logical_font_ids===1&&
        font.duplicate==='NONE_OBSERVED'&&font.redirect==='NONE_OBSERVED';
      r.font_single_ack=r.font_binding_complete&&font.first_continue==='ACKED';
      r.no_font_failure=g.fontFailure?false:r.font_binding_complete&&g.fontFinished&&
        g.closedBudget.branches().fault===null?true:null;
      // Capture independently even if no hook or report survived.
      if(r.binary_unchanged===null)try{r.binary_unchanged=r.sha256===await fullBinaryHash();}catch{r.binary_unchanged=false;}
      try{
        const clean=await ctx.cleanup();
        await Promise.race([wireEnd,new Promise(res=>{const t=setTimeout(res,1000);t.unref();})]);
        const codes=clean.stages.map(x=>x.code);
        r.process_closed=codes.includes('PROCESS_EXIT_CONFIRMED');
        r.profile_deleted=codes.includes('PROFILE_DELETED');r.wire_closed=codes.includes('WIRE_CLOSED')&&wireClosed;
        const h=source.snapshot();r.http=Object.fromEntries(statKeys.map(k=>[k,h[k]]));
        r.http_counts_exact=h.overflow===false;r.transport_closed=clean.status==='complete'&&h.closed&&h.forwarding==='ABSENT'&&
          !h.open_sockets&&!h.upstream_connections&&!h.client_errors&&!h.socket_errors;
      }catch{r.transport_closed=false;}
      r.trace_readback=projectTrace(g.traceReads.snapshot());
      r.trace_closed=fullyRead(r.trace_readback);
      r.trace_seal_after_cleanup=watch?.finalSeal()??false;
      r.network_font_200=g.fontHttp200;r.font_terminal=g.fontFinished;r.abort_acks=g.abortAck;
      r.budget=g.closedBudget.snapshot();r.branches=g.closedBudget.branches();r.dispositions=g.closedBudget.dispositions();
    }
    r.io_closed=zeroIO();r.passed=Boolean(complete(r));
  }
  if(!validNative(r))throw Error('FIXED_SCHEMA');
  return r;
}
