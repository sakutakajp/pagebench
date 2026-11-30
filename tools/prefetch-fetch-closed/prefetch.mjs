// Separate native positive. Both HTTP payloads are local constants. No resolver,
// upstream socket, client-selected route or JavaScript-initiated fetch exists.
import {openPrefetchReceiver} from '../prefetch-contract-closed/prefetch.mjs';
export {openPrefetchReceiver};
import {setTimeout as delay} from 'node:timers/promises';
import {openGuarded} from '../cdp-startup-diagnostic/fixture-runner.mjs';
import {FixtureGateway,FIXTURE_URL as DOCUMENT} from '../cdp-startup-diagnostic/fixture-gateway.mjs';
import {fullBinaryHash} from '../font-ab-closed/native.mjs';
import {snapshot} from '../connect-postflush-closed/net-guard.mjs';
import {withClosedBudget, validBudget, validBranches, validDispositions} from '../prefetch-contract-closed/budget.mjs';
import {withMeasuredShutdown,validShutdown,cleanShutdown} from '../prefetch-contract-closed/native.mjs';


const ITEM = new URL('/closed-prefetch.txt', DOCUMENT).href;
const HTTP_KEYS = ['documents','document_finished','marked_get','prefetch_finished','denied_http','denied_connect','denied_upgrade','errors','open'];
const CDP_KEYS = ['doc','prefetch','responses','finished','aborted','unknown_refusals'];
const phaseValues=['BINARY','ENVIRONMENT','OPEN','NAVIGATION','DELIVERY','COMPLETE','CLEANUP'];
const init = keys => Object.fromEntries(keys.map(k=>[k,0]));
const exact = (o,keys) => !!o && typeof o==='object' && !Array.isArray(o) &&
  Object.keys(o).length===keys.length && keys.every(k=>Object.hasOwn(o,k));
const ints = (o,keys) => keys.every(k=>Number.isInteger(o[k]) && o[k]>=0 && o[k]<=401);
const marker = headers => Object.entries(headers||{}).some(([k,v])=>
  ['sec-purpose','purpose'].includes(k.toLowerCase()) && typeof v==='string' &&
    v.split(/[;,]/).some(t=>t.trim().toLowerCase()==='prefetch'));
const unsafe = headers => Object.keys(headers||{}).some(k=>
  /^(cookie|authorization|proxy-authorization|x-api-key|x-goog-api-key|transfer-encoding|content-length)$/i.test(k));
function route(url) { return url===DOCUMENT ? 'DOC' : url===ITEM ? 'ITEM' : 'UNKNOWN'; }

// Only the two fixed routes may be released. State for Network start uniqueness is bounded.
// Each pause passes its own exact scheme/port/path/type/method/frame checks.
const validId=v=>typeof v==='string'&&v.length>0&&v.length<=256;
function safeGet(req) {
  return req?.method==='GET' && !req.hasPostData && !Object.hasOwn(req,'postData') &&
    !Object.hasOwn(req,'postDataEntries') && req.headers && typeof req.headers==='object' &&
    !Array.isArray(req.headers) && !unsafe(req.headers);
}
function purposes(headers){
  return Object.entries(headers||{}).filter(([k])=>['purpose','sec-purpose'].includes(k.toLowerCase()));
}
function strictMarkers(headers,required){
  const pairs=purposes(headers);
  return (!required||pairs.length>0)&&new Set(pairs.map(([k])=>k.toLowerCase())).size===pairs.length&&
    pairs.every(([,v])=>typeof v==='string'&&v.trim().toLowerCase()==='prefetch');
}
const outcomes=['ALLOW','STOPPED','SESSION','FRAME','STAGE_OR_REDIRECT','METHOD','BODY','HEADERS','IDENTITY',
  'OUTSIDE_FIXED_ROUTES','DOCUMENT_TYPE','REPEAT_DOCUMENT','PREFETCH_TYPE','PREFETCH_OWNER','PREFETCH_MARKER','BEFORE_DOCUMENT','REPEAT_PREFETCH'];
const routeLabels=['DOC','ITEM','DECLARED_DATA_ICON','DEFAULT_ICON','OTHER_REDACTED','MISSING'];
const kindLabels=['Document','Prefetch','Other','Fetch','XHR','Image','Script','Font','Stylesheet','MISSING','UNLISTED'];
const reasonFor = branch => ({
  STOPPED:'STOPPED', SESSION:'SCOPE', FRAME:'SCOPE', STAGE_OR_REDIRECT:'STAGE_OR_REDIRECT',
  METHOD:'METHOD_OR_CREDENTIAL', BODY:'METHOD_OR_CREDENTIAL', HEADERS:'METHOD_OR_CREDENTIAL',
  IDENTITY:'IDENTITY'
})[branch] ?? 'FIXED_ROUTE';
function routeLabel(url){
  const kind=route(url);
  if(kind!=='UNKNOWN')return kind;
  if(url==='data:,')return 'DECLARED_DATA_ICON';
  if(url==='http://127.0.0.1:47500/favicon.ico')return 'DEFAULT_ICON';
  return typeof url==='string'&&url.length?'OTHER_REDACTED':'MISSING';
}
function markerState(headers){
  if(marker(headers))return 'PRESENT';
  return Object.keys(headers||{}).some(k=>['purpose','sec-purpose'].includes(k.toLowerCase()))?'NONMATCHING':'ABSENT';
}
function detail(e,frame,doc,branch){
  const type=e.resourceType;
  return {branch,route:routeLabel(e.request?.url),
    frame:!frame||!e.frameId?'MISSING':frame===e.frameId?'MATCH':'DIFFERENT',
    method:typeof e.request?.method!=='string'?'MISSING':e.request.method==='GET'?'GET':'OTHER',
    type:!type?'MISSING':kindLabels.includes(type)&&!['MISSING','UNLISTED'].includes(type)?type:'UNLISTED',
    marker:markerState(e.request?.headers),document:doc?'PAUSE_ACCEPTED':'NO_ACCEPTED_PAUSE'};
}
function validDetail(v){
  return exact(v,['branch','route','frame','method','type','marker','document'])&&outcomes.includes(v.branch)&&
    routeLabels.includes(v.route)&&['MATCH','DIFFERENT','MISSING'].includes(v.frame)&&['GET','OTHER','MISSING'].includes(v.method)&&
    kindLabels.includes(v.type)&&['PRESENT','NONMATCHING','ABSENT'].includes(v.marker)&&
    ['PAUSE_ACCEPTED','NO_ACCEPTED_PAUSE'].includes(v.document);
}
function validDecision(v){
  return exact(v,['first_refused','first_item','fetch_binding'])&&
    v.fetch_binding===(v.first_item?.type!=='Fetch'?'NOT_EVALUATED':v.first_item.branch==='ALLOW'?'BOUND_BEFORE_RELEASE':'UNCONFIRMED')&&
    (v.first_refused===null||validDetail(v.first_refused)&&v.first_refused.branch!=='ALLOW')&&
    (v.first_item===null||validDetail(v.first_item)&&v.first_item.route==='ITEM');
}

export class PrefetchGateway extends FixtureGateway {
  abortAck=0;
  #rows=new Map();
  #handles=new Set();
  #counts=init(CDP_KEYS);
  #failed=false;
  #loader=null;
  #decision={first_refused:null,first_item:null,fetch_binding:'NOT_EVALUATED'};
  get decision(){return structuredClone(this.#decision);}
  #starts=new Map();
  #seenStarts=new Set();
  #ambiguousStarts=false;
  #documentOwner=null;
  #itemOwner=null;
  #fetchBound(e,frame){
    const doc=this.#documentOwner, item=this.#itemOwner;
    return !this.#ambiguousStarts && !!doc && !!item && this.sessions.get(this.primary)?.ready===true &&
      doc.frame===frame && item.frame===frame && item.loader===doc.loader &&
      this.#rows.get(doc.id)?.kind==='DOC' && this.#starts.get(doc.id)==='DOC' &&
      this.#starts.get(e.networkId)==='ITEM' && e.networkId===item.id && e.networkId!==doc.id;
  }
  get counts(){return {...this.#counts};}
  fetchPatterns(){return [{urlPattern:'*',requestStage:'Request'}];}
  fail(code){
    if(!this.stopping && !this.#failed){this.#counts.unknown_refusals++;this.#failed=true;}
    return super.fail(code);
  }
  async request(e,id){
    const kind=route(e.request?.url);
    const frame=this.sessions.get(this.primary)?.frame;
    const req=e.request;
    // One row at the deciding predicate. Independent fixture/CDP budget still
    // checks scope, stable identities, releases and terminal dispositions.
    let branch='ALLOW';
    if(this.stopping)branch='STOPPED';
    else if(!this.primary||id!==this.primary)branch='SESSION';
    else if(!frame||e.frameId!==frame)branch='FRAME';
    else if(e.redirectedRequestId||Object.hasOwn(e,'responseStatusCode')||Object.hasOwn(e,'responseErrorReason'))branch='STAGE_OR_REDIRECT';
    else if(req?.method!=='GET')branch='METHOD';
    else if(Object.hasOwn(req,'postData')||req.hasPostData)branch='BODY';
    else if(unsafe(req.headers))branch='HEADERS';
    else if(!validId(e.networkId)||!validId(e.requestId)||this.#rows.has(e.networkId)||this.#handles.has(e.requestId))branch='IDENTITY';
    else if(kind==='UNKNOWN')branch='OUTSIDE_FIXED_ROUTES';
    else if(kind==='DOC'&&e.resourceType!=='Document')branch='DOCUMENT_TYPE';
    else if(kind==='DOC'&&this.#counts.doc)branch='REPEAT_DOCUMENT';
    else if(kind==='ITEM'&&!['Other','Prefetch','Fetch'].includes(e.resourceType))branch='PREFETCH_TYPE';
    else if(kind==='ITEM'&&!marker(req.headers))branch='PREFETCH_MARKER';
    else if(kind==='ITEM'&&this.#counts.doc!==1)branch='BEFORE_DOCUMENT';
    else if(kind==='ITEM'&&this.#counts.prefetch)branch='REPEAT_PREFETCH';
    else if(kind==='ITEM'&&e.resourceType==='Fetch'){
      if(!strictMarkers(req.headers,true))branch='PREFETCH_MARKER';
      else if(!safeGet(req)||Object.hasOwn(e,'redirectedRequestId')||!this.#fetchBound(e,frame))branch='PREFETCH_OWNER';
    }
    const observed=detail(e,frame,this.#counts.doc,branch);
    if(kind==='ITEM'&&!this.#decision.first_item){
      this.#decision.first_item=observed;
      if(e.resourceType==='Fetch')this.#decision.fetch_binding=branch==='ALLOW'?'BOUND_BEFORE_RELEASE':'UNCONFIRMED';
    }
    if(branch!=='ALLOW'){
      this.#decision.first_refused??=observed;
      this.localReason=reasonFor(branch);
      this.#failed=true;this.#counts.aborted=Math.min(401,this.#counts.aborted+1);
      try{await this.call('Fetch.failRequest',{requestId:e.requestId,errorReason:'BlockedByClient'},id);}
      finally{this.fail('FIXTURE_STOP');}
      return;
    }
    this.#rows.set(e.networkId,{kind,response:false,end:false});
    this.#handles.add(e.requestId);
    this.#counts[kind==='DOC'?'doc':'prefetch']++;
    await this.call('Fetch.continueRequest',{requestId:e.requestId},id);
  }
  async receive(raw){
    if(!this.stopping&&typeof raw==='string'&&raw.length<=1048576){
      let m;
      try{m=JSON.parse(raw);}catch{}
      if(this.primary&&m?.sessionId===this.primary){
        const p=m.params||{}, row=this.#rows.get(p.requestId), frame=this.sessions.get(this.primary)?.frame;
        if(m.method==='Network.requestWillBeSent'){
          const kind=route(p.request?.url);
          // Pin ownership before dispatch. Missing/duplicate/overflow start history
          // blocks the added Fetch shape even when its raw URL happens to match.
          if(!validId(p.requestId)||this.#seenStarts.has(p.requestId)||this.#seenStarts.size>=400){
            this.#ambiguousStarts=true;
            if(this.#rows.has(p.requestId)){this.fail('FIXTURE_STOP');return;}
          }else this.#seenStarts.add(p.requestId);
          if(kind!=='UNKNOWN'){
            if(!frame||p.frameId!==frame||!p.loaderId||!p.requestId||p.redirectResponse||
                this.#starts.has(p.requestId)||this.#starts.size>=2){this.fail('FIXTURE_STOP');return;}
            const sound=safeGet(p.request)&&validId(p.frameId)&&validId(p.loaderId)&&
              !Object.hasOwn(p,'redirectResponse')&&p.redirectHasExtraInfo!==true;
            if(kind==='DOC'){
              this.#loader=p.loaderId;
              if(this.#documentOwner)this.#ambiguousStarts=true;
              if(sound)this.#documentOwner={id:p.requestId,frame:p.frameId,loader:p.loaderId};
            }else if(sound && p.documentURL===DOCUMENT &&
                strictMarkers(p.request.headers,false)){
              if(this.#itemOwner)this.#ambiguousStarts=true;
              this.#itemOwner={id:p.requestId,frame:p.frameId,loader:p.loaderId};
            }
            if(this.#loader!==p.loaderId){this.fail('FIXTURE_STOP');return;}
            this.#starts.set(p.requestId,kind);
          }
        }
        if(row&&m.method==='Network.responseReceived'){
          if(!frame||p.frameId!==frame||p.loaderId!==this.#loader||!this.#loader||this.#starts.get(p.requestId)!==row.kind||
              row.response||p.response?.url!==(row.kind==='DOC'?DOCUMENT:ITEM)||p.response.status!==200||
              p.response.mimeType!==(row.kind==='DOC'?'text/html':'text/plain')||p.response.fromDiskCache||
              p.response.fromPrefetchCache||p.response.fromServiceWorker){this.fail('FIXTURE_RESPONSE');return;}
          row.response=true;this.#counts.responses++;
        }
        if(row&&m.method==='Network.loadingFailed'){this.fail('FIXTURE_RESPONSE');return;}
        if(row&&m.method==='Network.loadingFinished'){
          if(!row.response||row.end){this.fail('FIXTURE_RESPONSE');return;}
          row.end=true;this.#counts.finished++;
        }
      }
    }
    return super.receive(raw);
  }
}
function delivered(r){
  const h=r.http,c=r.pauses,item=r.decision?.first_item;
  if(!item||item.branch!=='ALLOW'||item.route!=='ITEM'||item.marker!=='PRESENT'||item.frame!=='MATCH'||
      item.method!=='GET'||item.document!=='PAUSE_ACCEPTED'||
      !['Other','Prefetch','Fetch'].includes(item.type)||
      item.type==='Fetch'&&r.decision.fetch_binding!=='BOUND_BEFORE_RELEASE')return false;
  return h?.documents===1&&h.document_finished===1&&h.marked_get===1&&h.prefetch_finished===1&&
    c?.doc===1&&c.prefetch===1&&c.responses===2&&c.finished===2;
}
function safeClosed(r){
  const b=r.budget, h=r.http, c=r.pauses;
  return Boolean(r.dispositions?.complete&&r.branches?.coverage==='COMPLETE'&&r.cleanup==='COMPLETE' && h?.closed&&!h.open&&!h.errors&&!h.overflow&&
    !h.denied_http&&!h.denied_connect&&!h.denied_upgrade&&c&&!c.aborted&&!c.unknown_refusals&&
    b&&cleanShutdown(r.shutdown,b)&&b.coverage==='COMPLETE'&&!b.denials&&!b.active&&!b.queued&&b.pauses===b.completed);
}
function accepted(r){
  const h=r.http,c=r.pauses,first=r.decision?.first_item;
  if(!first||first.branch!=='ALLOW'||first.route!=='ITEM'||first.method!=='GET'||
      !['Other','Prefetch','Fetch'].includes(first.type)||first.marker!=='PRESENT'||
      first.frame!=='MATCH'||first.document!=='PAUSE_ACCEPTED'||r.decision.first_refused!==null)return false;
  return Boolean(r.observed&&r.dispositions?.complete&&r.branches?.coverage==='COMPLETE'&&r.decision?.first_item?.branch==='ALLOW'&&safeClosed(r)&&r.budget.pauses===2&&r.budget.issued===2&&r.budget.peak<=2&&r.chrome&&r.binary_sha256&&r.phase==='COMPLETE'&&r.cleanup==='COMPLETE'&&delivered(r)&&
    h.closed&&!h.open&&!h.errors&&!h.overflow&&!h.denied_http&&!h.denied_connect&&!h.denied_upgrade&&
    !c.aborted&&!c.unknown_refusals);
}
export function validPrefetch(r){
  return exact(r,['passed','phase','chrome','binary_sha256','observed','http','pauses','budget','cleanup','decision','dispositions','branches','shutdown'])&&
    typeof r.passed==='boolean'&&typeof r.observed==='boolean'&&phaseValues.includes(r.phase)&&
    ['NOT_STARTED','UNKNOWN','FAILED','COMPLETE'].includes(r.cleanup)&&
    (r.chrome===null||typeof r.chrome==='string'&&/^Chrome\/\d{1,6}\.\d{1,6}\.\d{1,6}\.\d{1,6}$/.test(r.chrome))&&
    (r.binary_sha256===null||typeof r.binary_sha256==='string'&&/^[a-f0-9]{64}$/.test(r.binary_sha256))&&
    (r.http===null||exact(r.http,[...HTTP_KEYS,'closed','overflow'])&&ints(r.http,HTTP_KEYS)&&
      typeof r.http.closed==='boolean'&&typeof r.http.overflow==='boolean')&&
    (r.shutdown===null||validShutdown(r.shutdown))&&
    (r.budget===null ? r.shutdown===null && r.decision===null && r.dispositions===null && r.branches===null :
      validBudget(r.budget)&&validBranches(r.branches)&&validDispositions(r.dispositions)&&validDecision(r.decision)&&
      r.pauses!==null&&r.branches.total===r.budget.denials&&r.dispositions.denied===r.budget.denials&&
      r.dispositions.pauses===r.budget.pauses&&r.dispositions.issued===r.budget.issued&&
      r.dispositions.finished===r.budget.completed&&!!r.pauses.aborted===(r.decision.first_refused!==null))&&
    (r.pauses===null||exact(r.pauses,CDP_KEYS)&&ints(r.pauses,CDP_KEYS))&&
    (!r.observed||delivered(r))&&r.passed===accepted(r);
}
export function expectedPrefetchDenials(r){
  const h=r?.http,b=r?.budget,d=r?.dispositions;
  // Compare denial observations with the journal even when the guard properly
  // stopped. An incomplete *resource* lifecycle and a lost denial are distinct.
  if(!validPrefetch(r)||r.cleanup!=='COMPLETE'||!h?.closed||h.open||h.errors||h.overflow||
      !b||!d?.complete||d.unresolved!==0||r.branches.fault!==null||r.branches.coverage!=='COMPLETE'||
      r.pauses.unknown_refusals!==0||b.denials>=65535||r.branches.total!==b.denials||d.denied!==b.denials)return null;
  return {HTTP:h.denied_http,CONNECT:h.denied_connect,UPGRADE:h.denied_upgrade,CDP:b.denials};
}
export function safeNextPrefetch(r){
  if(!validPrefetch(r)||!r.chrome||!r.binary_sha256||!safeClosed(r))return false;
  if(r.passed)return true;
  // The only incomplete delivery that may start a separate profile is a
  // fully received document with no speculative request at either boundary.
  return r.phase==='DELIVERY' && !r.observed && r.http.documents===1 &&
    r.http.document_finished===1 && r.http.marked_get===0 && r.http.prefetch_finished===0 &&
    r.pauses.doc===1 && r.pauses.prefetch===0 && r.pauses.responses===1 && r.pauses.finished===1 &&
    r.budget.pauses===1 && r.budget.issued===1;
}
export async function runPrefetch(){
  const r={passed:false,phase:'ENVIRONMENT',chrome:null,binary_sha256:null,observed:false,http:null,pauses:null,budget:null,decision:null,shutdown:null,dispositions:null,branches:null,cleanup:'NOT_STARTED'};
  let ctx,proxy,observedClose=false,wireClose;
  try{
    if(process.getuid()===0||process.env.CHROME_PATH!=='/opt/google/chrome/chrome'||
        Object.keys(process.env).some(k=>!['PATH','LANG','LC_ALL','CHROME_PATH','HOME','TMPDIR'].includes(k)))return r;
    if(!snapshot().installed || snapshot().blocked_connects || snapshot().dns_attempts)return r;
    r.phase='BINARY';r.binary_sha256=await fullBinaryHash();
    r.phase='OPEN';r.cleanup='UNKNOWN';ctx=await openGuarded(withMeasuredShutdown(withClosedBudget(PrefetchGateway)),async()=>proxy=await openPrefetchReceiver());
    r.chrome=ctx.chrome;wireClose=new Promise(resolve=>ctx.gateway.wire.addEventListener('close',()=>{observedClose=true;resolve();},{once:true}));
    r.phase='NAVIGATION';await ctx.page.goto(DOCUMENT,{waitUntil:'load',timeout:15000});
    r.phase='DELIVERY';const end=performance.now()+7000;
    while(!ctx.gateway.stopping&&ctx.gateway.counts.finished<2&&performance.now()<end)await delay(25);
    r.http=proxy.stats();r.pauses=ctx.gateway.counts;r.decision=ctx.gateway.decision;
    r.observed=Boolean(!ctx.gateway.stopping&&delivered(r));
    if(r.observed && !snapshot().blocked_connects&&!snapshot().dns_attempts&&r.binary_sha256===await fullBinaryHash())r.phase='COMPLETE';
  }catch(e){
    if(!ctx&&r.phase==='OPEN'&&e?.fixed?.cleanup==='complete')r.cleanup='COMPLETE';
  }finally{
    if(ctx){
      try{
        ctx.gateway.sealMeasurementBudget();
        const cleanup=await ctx.cleanup();
        await Promise.race([wireClose,delay(500)]);
        const codes=new Set(cleanup.stages.map(s=>s.code));
        r.cleanup=cleanup.status==='complete'&&observedClose&&
          ['PROCESS_EXIT_CONFIRMED','PROFILE_DELETED','PROXY_CLOSED','WIRE_CLOSED'].every(c=>codes.has(c))?'COMPLETE':'FAILED';
      }catch{r.cleanup='FAILED';}
      r.pauses=ctx.gateway.counts;r.budget=ctx.gateway.closedBudget.snapshot();r.shutdown=ctx.gateway.shutdownEvidence();r.decision=ctx.gateway.decision;
      r.dispositions=ctx.gateway.closedBudget.dispositions();r.branches=ctx.gateway.closedBudget.branches();
      if(ctx.gateway.stats.fatal&&r.phase==='COMPLETE')r.phase='DELIVERY';
    }
    if(proxy)r.http=proxy.stats();
    if(r.phase==='COMPLETE'&&r.cleanup!=='COMPLETE')r.phase='CLEANUP';
    r.passed=accepted(r);
  }
  return r;
}
