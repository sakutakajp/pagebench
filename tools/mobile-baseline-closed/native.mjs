// There is no staging constructor. Both browser transports point to an
// http.Server which either serves fixed literals or returns 403, never forwards.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {fullBinaryHash, naturalReadback, naturalWait} from '../font-ab-closed/native.mjs';
import {fixture} from '../font-ab-closed/fixture.mjs';
import {DOCUMENT, FONT} from '../font-ab-closed/config.mjs';
import {openGuarded} from '../cdp-startup-diagnostic/fixture-runner.mjs';
import {snapshot} from '../connect-postflush-closed/net-guard.mjs';
import {fontGateway} from './relay.mjs';
import {withClosedBudget,BUDGET_PATHS,BUDGET_REASONS} from './budget.mjs';

const req = createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const modes = ['NATIVE','RELAY'];
const profile = 'MOBILE_PROVIDED_COLD';
const audits = {fcp:'first-contentful-paint',lcp:'largest-contentful-paint',
  tbt:'total-blocking-time',si:'speed-index',cls:'cumulative-layout-shift'};
export const closedSettings=()=>({formFactor:'mobile',throttlingMethod:'provided',disableStorageReset:false,
  disableFullPageScreenshot:true,onlyAudits:Object.values(audits)});
const weights = {fcp:10,lcp:25,tbt:30,si:10,cls:25};
const stages = ['NOT_RUN','ENV','BINARY','LIGHTHOUSE_PACKAGE','OPEN','NAVIGATE','REPORT','FONT','TRACE','CLEANUP','DONE'];
const stops = ['NOT_RUN','NONE','BINARY_UNAVAILABLE_OR_INVALID','ENVIRONMENT','DUPLICATE_FONT_ID',
  'CHROME_SANDBOX_FAILED','BOUND_PAGE','ROOT_GUARD','REFUSAL','CLEANUP','BUDGET_OR_BINDING','UNKNOWN'];
const order = ['BEFORE','AFTER','COINCIDENT','UNKNOWN'];
const reasons=['FONT','OTHER_HTTP','CONNECT','UPGRADE','GUARD_ACK'];
const counterKeys=['doc_finished','browser_font_get','browser_font_finished','relay_font_get','relay_font_finished',
  'native_ack','fulfill_ack','font_terminal','pauses','peak','completed'];
const booleanKeys=['font_network_200','font_named_loaded','glyphs_from_fixture','font_loading_failed','coverage',
  'trace','budget_complete','process_closed','profile_deleted','wire_closed','transport_closed','zero_upstream','safe_io'];
const owns=(v,k)=>Object.prototype.hasOwnProperty.call(v,k);
const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&
  Object.keys(v).length===keys.length&&keys.every(k=>owns(v,k));
const int=(n,max)=>Number.isSafeInteger(n)&&n>=0&&n<=max;
const networkClean=()=>{const n=snapshot();return n.installed && !n.blocked_connects && !n.dns_attempts;};

function blank(mode) {
  return {mode,stage:'NOT_RUN',stop:'NOT_RUN',chrome:null,sha256:null,profile,lighthouse:null,metrics:null,
    font_end_vs_fcp:'UNKNOWN',font_end_vs_lcp:'UNKNOWN',lcp_fixture_text:null,timing_body_bytes:null,
    timing_transfer:null,lighthouse_network_font:null,denied:null,denied_paths:null,denied_reasons:null,denied_pairs:null,denial_coverage:null,duplicate:null,binding:null,
    ...Object.fromEntries([...counterKeys,...booleanKeys].map(k=>[k,null])),passed:false};
}
export const emptyFontReceipt=()=>({passed:false,cells:modes.map(blank)});
export function metricsFrom(lhr) {
  if(lhr?.runtimeError || lhr?.lighthouseVersion!=='13.6.0' ||
    [lhr.requestedUrl,lhr.finalUrl,lhr.finalDisplayedUrl].some(u=>u!==DOCUMENT) ||
    lhr.configSettings?.formFactor!=='mobile'||lhr.configSettings.throttlingMethod!=='provided'||
    lhr.configSettings.screenEmulation?.mobile!==true || lhr.configSettings.screenEmulation.disabled!==false ||
    lhr.configSettings.disableStorageReset!==false || lhr.configSettings.disableFullPageScreenshot!==true ||
    !Number.isFinite(lhr.categories?.performance?.score)||lhr.categories.performance.score<0||
    lhr.categories.performance.score>1) throw Error('REPORT');
  const refs=lhr.categories.performance.auditRefs.filter(r=>r.weight>0);
  const result={};
  for(const [key,id] of Object.entries(audits)){
    const a=lhr.audits?.[id],matches=refs.filter(r=>r.id===id&&r.weight===weights[key]);
    if(matches.length!==1||refs.length!==5||a?.scoreDisplayMode!=='numeric'||
      !Number.isFinite(a.score)||a.score<0||a.score>1||!Number.isFinite(a.numericValue)||
      a.numericValue<0||a.numericValue>1000000)throw Error('METRIC');
    // Fixed numerical projection; milliseconds for all except CLS (millionths).
    result[key]=Math.round(a.numericValue*(key==='cls'?1000000:1));
  }
  return result;
}
export function customGlyphs(fonts){
  return Array.isArray(fonts) && fonts.length===1 && fonts[0].isCustomFont===true &&
    fonts[0].postScriptName==='DejaVuSans' && int(fonts[0].glyphCount,128) && fonts[0].glyphCount>0;
}
async function glyphProbe(g){
  const send=(cmd,p={})=>g.call(cmd,p,g.primary);
  await send('DOM.enable');
  await send('CSS.enable');
  const {root}=await send('DOM.getDocument',{depth:0});
  const {nodeId}=await send('DOM.querySelector',{nodeId:root.nodeId,selector:'p.a'});
  if(!Number.isSafeInteger(nodeId)||nodeId<1)return false;
  const {fonts}=await send('CSS.getPlatformFontsForNode',{nodeId});
  return customGlyphs(fonts);
}
// Same renderer clock as both paint entries. These are temporal relations,
// never a claim that a resource caused a paint, task, or layout shift.
async function rendererTiming(font){
  const fonts=performance.getEntriesByName(font,'resource');
  const fcp=performance.getEntriesByName('first-contentful-paint','paint');
  const nav=performance.getEntriesByType('navigation');
  const out={fcp:'UNKNOWN',lcp:'UNKNOWN',text:null,body:null,transfer:null};
  if(nav.length!==1||fonts.length!==1||fonts[0].responseEnd<=0)return out;
  const f=fonts[0];
  out.body=f.decodedBodySize===258624;
  out.transfer=f.transferSize===0?'ZERO':f.transferSize>0?'POSITIVE':null;
  const compare=t=>!Number.isFinite(t)||t<=0?'UNKNOWN':Math.abs(t-f.responseEnd)<=2?'COINCIDENT':f.responseEnd<t?'BEFORE':'AFTER';
  if(fcp.length===1)out.fcp=compare(fcp[0].startTime);
  if(!PerformanceObserver.supportedEntryTypes.includes('largest-contentful-paint'))return out;
  const lcp=await new Promise(resolve=>{
    let ob;const timer=setTimeout(()=>{ob.disconnect();resolve(null);},300);
    ob=new PerformanceObserver(list=>{const last=list.getEntries().at(-1);if(last){clearTimeout(timer);ob.disconnect();resolve(last);}});
    ob.observe({type:'largest-contentful-paint',buffered:true});
  });
  if(lcp){out.lcp=compare(lcp.startTime);out.text=lcp.element===document.querySelector('p.a');}
  return out;
}
function qualifies(c){
  const native=c.mode==='NATIVE';
  return c.stage==='DONE' && c.stop==='NONE' && c.sha256!==null && c.chrome!==null &&
    c.lighthouse==='13.6.0' && c.metrics!==null && c.lighthouse_network_font && c.trace && c.coverage && c.budget_complete &&
    c.font_terminal===1 && c.font_network_200 && c.font_named_loaded && c.glyphs_from_fixture &&
    c.font_loading_failed===false && c.doc_finished===1 && c.browser_font_get===Number(native) &&
    c.browser_font_finished===Number(native) && c.relay_font_get===Number(!native) &&
    c.relay_font_finished===Number(!native) && c.native_ack===Number(native) && c.fulfill_ack===Number(!native) &&
    c.pauses===2 && c.completed===2 && c.peak>=1 && c.peak<=6 && c.denied!==null && c.denial_coverage==='COMPLETE' && c.denied_paths?.every(n=>n===0) && c.denied_reasons?.every(n=>n===0) && c.denied_pairs?.every(n=>n===0) &&
    reasons.every(k=>c.denied[k]===0) && c.process_closed && c.profile_deleted && c.wire_closed &&
    c.transport_closed && c.zero_upstream && c.safe_io;
}
function completeGroup(cells){
  return cells.every(c=>c.passed) && cells[0].chrome===cells[1].chrome && cells[0].sha256===cells[1].sha256;
}
export function validateFontReceipt(v){
  if(!exact(v,['passed','cells']) || !Array.isArray(v.cells) || v.cells.length!==2)return false;
  for(let i=0;i<2;i++){
    const c=v.cells[i];
    if(!exact(c,Object.keys(blank(modes[i]))) || c.mode!==modes[i] || c.profile!==profile ||
      !stages.includes(c.stage)||!stops.includes(c.stop)||
      ![null,'NONE_OBSERVED','SAME_FETCH_HANDLE_REDELIVERY','SAME_NETWORK_NEW_FETCH_BEFORE_RESPONSE','DUPLICATE_OTHER_OR_UNKNOWN'].includes(c.duplicate)||
      ![null,'UNKNOWN','PRIMARY_FRAME_REQUEST_METADATA_MATCH','UNKNOWN_OR_CONFLICT'].includes(c.binding)||
      c.sha256!==null&&!(typeof c.sha256==='string'&&/^[a-f0-9]{64}$/.test(c.sha256))||
      c.chrome!==null&&!(typeof c.chrome==='string'&&/^Chrome\/\d{1,6}\.\d{1,6}\.\d{1,6}\.\d{1,6}$/.test(c.chrome))||
      ![null,'13.6.0'].includes(c.lighthouse)||!order.includes(c.font_end_vs_fcp)||!order.includes(c.font_end_vs_lcp)||
      ![null,'ZERO','POSITIVE'].includes(c.timing_transfer)||![null,'COMPLETE','INCOMPLETE'].includes(c.denial_coverage)||
      [[c.denied_paths,BUDGET_PATHS.length],[c.denied_reasons,BUDGET_REASONS.length],[c.denied_pairs,BUDGET_PATHS.length*BUDGET_REASONS.length]].some(([a,n])=>
        a!==null&&(!Array.isArray(a)||a.length!==n||a.some(x=>!int(x,65535))))||
      c.denied!==null&&(!exact(c.denied,reasons)||reasons.some(k=>!int(c.denied[k],1000)))||
      c.metrics!==null&&(!exact(c.metrics,Object.keys(audits))||Object.keys(audits).some(k=>!int(c.metrics[k],k==='cls'?1e12:1e6)))||
      counterKeys.some(k=>c[k]!==null&&!int(c[k],1000))||
      [...booleanKeys,'timing_body_bytes','lcp_fixture_text','lighthouse_network_font'].some(k=>c[k]!==null&&typeof c[k]!=='boolean')||
      c.passed!==Boolean(qualifies(c)))return false;
  }
  return v.passed===completeGroup(v.cells);
}
function summarizeFixture(c,t,s,g){
  c.doc_finished=t.document_response_finished;
  c.browser_font_get=t.font_get;c.browser_font_finished=t.font_response_finished;
  c.relay_font_get=s?.font_get??0;c.relay_font_finished=s?.font_response_finished??0;
  const all=s?[s,t]:[t],sum=k=>all.reduce((n,p)=>n+p[k],0);
  c.denied={FONT:sum('denied_font'),OTHER_HTTP:sum('denied_other'),
    CONNECT:sum('connect_denied'),UPGRADE:sum('upgrade_denied'),GUARD_ACK:g.abortAck};
  // Older fixture's denied_other includes documents. Do not assign that bucket
  // to any particular document or path.
  c.transport_closed=all.every(p=>p.closed&&!p.open_sockets&&!p.socket_errors&&!p.client_errors&&!p.overflow);
  c.zero_upstream=all.every(p=>p.upstream_connections===0&&p.forwarding==='ABSENT');
}
export function seenByLighthouse(log){
  if(!Array.isArray(log)||log.length>16000)return false;
  const starts=log.filter(e=>e?.method==='Network.requestWillBeSent'&&e.params?.type==='Font'&&e.params.request?.url===FONT);
  if(starts.length!==1)return false;
  const p=starts[0].params;
  if(typeof p.requestId!=='string'||!p.requestId||p.redirectResponse||p.request.method!=='GET'||
     p.documentURL!==DOCUMENT)return false;
  const events=log.filter(e=>e?.params?.requestId===p.requestId);
  const replies=events.filter(e=>e.method==='Network.responseReceived');
  const terminals=events.filter(e=>e.method==='Network.loadingFinished');
  return events.filter(e=>e.method==='Network.requestWillBeSent').length===1 &&
    replies.length===1 && replies[0].params.response?.url===FONT && replies[0].params.response.status===200 &&
    replies[0].params.response.mimeType==='font/woff2' && !replies[0].params.response.fromServiceWorker &&
    terminals.length===1 && events.indexOf(starts[0])<events.indexOf(replies[0]) &&
    events.indexOf(replies[0])<events.indexOf(terminals[0]) &&
    !events.some(e=>e.method==='Network.loadingFailed');
}
function environmentOK(){
  const allowed=['PATH','LANG','LC_ALL','TMPDIR','HOME','CHROME_PATH'];
  return typeof process.getuid==='function'&&process.getuid()!==0 &&
    Object.keys(process.env).every(k=>allowed.includes(k)) &&
    process.env.CHROME_PATH==='/opt/google/chrome/chrome' && networkClean();
}
async function measure(c,expected){
  let b,source,transport,seal,deadline,wasClean=false,validReport=false,originalStage;
  try{
    c.stage='ENV';if(!environmentOK())throw Error('ENVIRONMENT');
    c.stage='BINARY';c.sha256=await fullBinaryHash();if(expected&&c.sha256!==expected.sha256)throw Error('BINARY');
    c.stage='LIGHTHOUSE_PACKAGE';
    const {default:lighthouse}=await import(pathToFileURL(req.resolve('lighthouse')).href);
    c.stage='OPEN';
    if(c.mode==='RELAY')source=await fixture('B_PRELOAD_CSS');
    const G=withClosedBudget(fontGateway(source?Number(new URL(source.url).port):null));
    b=await openGuarded(G,async()=>transport=await fixture('B_PRELOAD_CSS'));
    if(!/^Chrome\/\d{1,6}\.\d{1,6}\.\d{1,6}\.\d{1,6}$/.test(b.chrome)||
       expected&&b.chrome!==expected.chrome||b.gateway.fetchEnabled!==1||b.gateway.fetchOmitted!==0)throw Error('OPEN');
    c.chrome=b.chrome;
    c.stage='NAVIGATE';
    const settings=closedSettings();
    const timeout=new Promise((_,reject)=>{deadline=setTimeout(()=>{
      b.gateway.fail('FIXTURE_STOP');reject(Error('DEADLINE'));
    },90000);});
    const report=await Promise.race([lighthouse(DOCUMENT,{logLevel:'silent'},
      {extends:'lighthouse:default',settings},b.page),timeout]);
    clearTimeout(deadline);
    c.stage='REPORT';c.metrics=metricsFrom(report.lhr);c.lighthouse=report.lhr.lighthouseVersion;
    c.lighthouse_network_font=seenByLighthouse(report.artifacts?.DevtoolsLog);
    c.stage='FONT';await b.page.evaluate(naturalWait);
    const face=await b.page.evaluate(naturalReadback);
    c.font_named_loaded=face.ready&&face.uses===1&&face.loaded===true;
    c.glyphs_from_fixture=await glyphProbe(b.gateway);
    const timing=await b.page.evaluate(rendererTiming,FONT);
    c.font_end_vs_fcp=timing.fcp;c.font_end_vs_lcp=timing.lcp;c.lcp_fixture_text=timing.text;
    c.timing_transfer=timing.transfer;c.timing_body_bytes=timing.body;
    c.stage='TRACE';seal=b.gateway.traceReads.seal();
    if(c.sha256!==await fullBinaryHash())throw Error('BINARY');
    validReport=true;
  }catch(e){
    originalStage=c.stage;
    c.stop=c.stage==='BINARY'?'BINARY_UNAVAILABLE_OR_INVALID':c.stage==='ENV'?'ENVIRONMENT':
      ['CHROME_SANDBOX_FAILED','BOUND_PAGE','ROOT_GUARD'].includes(e?.fixed?.phase)?e.fixed.phase:'UNKNOWN';
  }finally{
    clearTimeout(deadline);
    let cleanup;
    try{cleanup=await b?.cleanup();}catch{c.stop='CLEANUP';}
    try{await source?.close();}catch{c.stop='CLEANUP';}
    c.safe_io=networkClean();
    const g=b?.gateway,t=transport?.snapshot(),s=source?.snapshot();
    if(g){
      const ledger=g.closedBudget.snapshot(), events=g.events.snapshot();
      c.pauses=ledger.pauses;c.completed=ledger.completed;c.peak=ledger.peak;
      c.denied_paths=ledger.paths;c.denied_reasons=ledger.reasons;c.denied_pairs=ledger.by_reason_path;c.denial_coverage=ledger.coverage;
      c.budget_complete=g.closedBudget.complete();
      c.duplicate=events.duplicate;c.binding=events.binding;
      c.coverage=events.coverage==='COMPLETE_BOUNDED_WINDOW'&&!events.overflow;
      c.trace=!!seal&&seal.observation==='OWN_TRACE'&&seal.eof&&seal.close_confirmed&&g.traceReads.validSeal(seal);
      c.font_terminal=g.fontFinish;c.native_ack=g.nativeFontAcks;c.fulfill_ack=g.fulfillAcks;
      c.font_loading_failed=g.fontFailure?true:g.fontFinish===1?false:null;c.font_network_200=g.fontHttp200;
      if(t)summarizeFixture(c,t,s,g);
      const codes=cleanup?.stages?.map(s=>s.code)??[];
      c.process_closed=codes.includes('PROCESS_EXIT_CONFIRMED');c.profile_deleted=codes.includes('PROFILE_DELETED');
      c.wire_closed=codes.includes('WIRE_CLOSED');
      wasClean=cleanup?.status==='complete'&&c.process_closed&&c.profile_deleted&&c.wire_closed&&
        c.transport_closed&&c.zero_upstream&&c.safe_io;
      if(!wasClean){c.stop='CLEANUP';originalStage??='CLEANUP';}
      else if(g.localReason==='DUPLICATE_FONT_ID'&&g.abortAck===1){c.stop='DUPLICATE_FONT_ID';}
      else if(c.denied&&Object.values(c.denied).some(n=>n>0)){c.stop='REFUSAL';}
      else if(!c.budget_complete||g.stats.fatal){c.stop='BUDGET_OR_BINDING';}
      else if(validReport){c.stage='DONE';c.stop='NONE';c.passed=Boolean(qualifies(c));if(!c.passed)c.stop='UNKNOWN';}
    }
    if(originalStage)c.stage=originalStage;
  }
  return isolatedNext(c);
}
function isolatedNext(c){
  if(c.passed)return true;
  if(!c.sha256||!c.chrome||!c.process_closed||!c.profile_deleted||!c.wire_closed||
     !c.transport_closed||!c.zero_upstream||!c.safe_io||!c.denied||c.denied.FONT||
     !c.denied_paths||!c.denied_reasons||!c.denied_pairs)return false;
  // The closed server never forwards background traffic. Keep every such
  // refusal in the strict verdict; it does not authorize a request anywhere.
  if(c.stop==='REFUSAL' && c.denied.GUARD_ACK===0 &&
     ['OTHER_HTTP','CONNECT','UPGRADE'].some(k=>c.denied[k]>0)) {
    return Boolean(qualifies({...c,stage:'DONE',stop:'NONE',
      denied:Object.fromEntries(reasons.map(k=>[k,0]))}));
  }
  const r=BUDGET_REASONS.indexOf('BINDING'),p=BUDGET_PATHS.indexOf('FIXED_FONT');
  return c.stop==='DUPLICATE_FONT_ID' && c.denied.GUARD_ACK===1 &&
    c.duplicate==='SAME_NETWORK_NEW_FETCH_BEFORE_RESPONSE' && c.binding==='PRIMARY_FRAME_REQUEST_METADATA_MATCH' &&
    c.denied_paths.every((v,i)=>v===Number(i===p)) &&
    c.denied_reasons.every((v,i)=>v===Number(i===r)) &&
    c.denied_pairs.every((v,i)=>v===Number(i===r*BUDGET_PATHS.length+p));
}
export function safeNextFont(value){
  return validateFontReceipt(value) && value.cells.every(isolatedNext) &&
    value.cells[0].chrome===value.cells[1].chrome && value.cells[0].sha256===value.cells[1].sha256;
}
export async function runFontCells(){
  const result=emptyFontReceipt();
  if(await measure(result.cells[0],null))await measure(result.cells[1],result.cells[0]);
  result.passed=completeGroup(result.cells);
  if(!validateFontReceipt(result))throw Error('FIXED_SCHEMA');
  return result;
}
