// Only verified pairs enter transport. Identifiers and URLs are private process memory.
import {documentFor} from '../target.mjs';
import {styleURL} from './style-hints.mjs';
import {classifyRequest,TARGET,responseMime} from './staging-beacon-policy-v2.mjs';
import {ORIGINS,POLICY_ID,selectPolicy} from '../../staging-beacon-policy-v2/registry.mjs';
import {isBeaconURL,javascriptResponse} from '../../staging-beacon-policy-v2/beacon-read.mjs';
const registration=selectPolicy(POLICY_ID);
export const limits=Object.freeze({count:registration.request_limit,active:registration.inflight_limit,
  response:8*1024*1024,total:32*1024*1024,header:32768,sockets:32});
export const check=(value,reason)=>{if(!value)throw Error(reason)};
const id=v=>typeof v==='string'&&v.length>0&&v.length<=256;
import {logoPage,logoURL,fontURL} from './logo-css.mjs';
export function classify(e,kind,page){
  const r=e?.request;
  check(r&&typeof r.url==='string'&&r.url.length<=8192&&typeof r.headers==='object'&&r.headers!==null&&!Array.isArray(r.headers),'REQUEST');
  check(!['redirectResponse','redirectedRequestId','responseStatusCode','responseErrorReason','responseHeaders'].some(k=>Object.hasOwn(e,k))&&!e.redirectHasExtraInfo,'REDIRECT');
  check(!r.hasPostData&&!['postData','postDataEntries'].some(k=>Object.hasOwn(r,k)),'BODY');
  check(!r.urlFragment,'ORIGIN');
  const u=new URL(r.url);
  if((r.url===logoURL||fontURL(r.url)) && logoPage(page)){
    const font=fontURL(r.url);
    check(kind===(font?'Font':'Stylesheet') && r.method==='GET','SCOPE');
    check(!Object.keys(r.headers).some(k=>/^(authorization|proxy-authorization|cookie2?|x-api-key|x-goog-api-key|sec-purpose|purpose)$/i.test(k)),'CREDENTIAL');
    return font?'LOGO_FONT':'LOGO_CSS';
  }
  const raw=r.url.replace(/^https:\/\/([a-z.]+):443\//,'https://$1/');
  check(u.href===raw&&ORIGINS.includes(u.origin)&&!u.username&&!u.password&&!u.hash,'ORIGIN');
  if(page && kind==='Document')check(r.url===documentFor(page),'NAVIGATION');
  const decision=classifyRequest({request:r,resourceType:kind},page);
  check(decision.code==='ALLOW',decision.code);
  if(u.href===documentFor(page))check(kind==='Document'&&r.method==='GET','NAVIGATION');
  if(u.origin===ORIGINS[2])check(kind==='Script'&&r.method==='GET'&&isBeaconURL(r.url),'BEACON');
  return decision.kind;
}
export const pairFaults='JS_START_TYPE JS_PAUSE_TYPE JS_OWNER_SESSION JS_OWNER_FRAME JS_OWNER_LOADER JS_START_SESSION JS_PAUSE_SESSION JS_START_FRAME JS_PAUSE_FRAME JS_LOADER JS_HANDLE JS_NETWORK_ID JS_PAUSE_NETWORK_ID JS_NETWORK_EQUAL JS_URL JS_METHOD JS_DOCUMENT JS_TYPE JS_WITNESS JS_MARKER JS_PAIR_SCOPE JS_POLICY_KIND'.split(' ');
export function verifyPair(start,pause,owner){
  check(id(owner.session),'JS_OWNER_SESSION');check(id(owner.frame),'JS_OWNER_FRAME');check(id(owner.loader),'JS_OWNER_LOADER');
  check(start.sessionId===owner.session,'JS_START_SESSION');check(pause.sessionId===owner.session,'JS_PAUSE_SESSION');
  const a=start.params,b=pause.params;
  check(a.frameId===owner.frame,'JS_START_FRAME');check(b.frameId===owner.frame,'JS_PAUSE_FRAME');check(a.loaderId===owner.loader,'JS_LOADER');
  check(id(b.requestId),'JS_HANDLE');check(id(a.requestId),'JS_NETWORK_ID');check(id(b.networkId),'JS_PAUSE_NETWORK_ID');
  check(a.requestId===b.networkId,'JS_NETWORK_EQUAL');check(a.request?.url===b.request?.url,'JS_URL');
  check(a.request?.method===b.request?.method,'JS_METHOD');check(a.documentURL===documentFor(owner.campaignPage),'JS_DOCUMENT');
  const allowedTypes=['Document','Font','Script','Fetch','Other','Stylesheet','Image','XHR','Media','TextTrack','Prefetch'];
  check(allowedTypes.includes(a.type),'JS_START_TYPE');check(allowedTypes.includes(b.resourceType),'JS_PAUSE_TYPE');
  const kind=classify(a,a.type,owner.campaignPage);check(classify(b,b.resourceType,owner.campaignPage)===kind,'JS_POLICY_KIND');
  const contentPair=a.type==='Fetch'&&b.resourceType==='XHR';
  if(contentPair){
    check(['HOME_METADATA','PUBLIC_ROUTE_METADATA','HOME_DIRECTORY'].includes(kind) &&
      a.request.url.startsWith('https://staging.hirameki.dev/api/_content/query/') &&
      a.request.method==='GET','JS_PAIR_SCOPE');
    check([a,b].every(e=>Object.keys(e.request.headers).every(k=>!['purpose','sec-purpose'].includes(k.toLowerCase()))),'JS_MARKER');
  }else if(a.type!==b.resourceType){
    check(a.type==='Other'&&b.resourceType==='Fetch','JS_TYPE');
    check(owner.witness==='OTHER_FETCH','JS_WITNESS');
    const markers=Object.entries(b.request.headers).filter(([k])=>k.toLowerCase()==='sec-purpose');
    check(markers.length===1&&markers[0][1]==='prefetch','JS_MARKER');
    const u=new URL(a.request.url);
    check(kind==='NUXT_STATIC'&&a.request.method==='GET'&&u.origin===new URL(TARGET).origin&&
      u.pathname.startsWith('/_nuxt/')&&(u.pathname.endsWith('.js')||styleURL(a.request.url))&&!u.search&&!u.href.includes('?'),'JS_PAIR_SCOPE');
  }
  // Keep the Network event's actual type for audit and the outbound Accept mapping.
  return {kind,type:a.type,contentPair,stylePrefetch:a.type==='Other'&&b.resourceType==='Fetch'&&styleURL(a.request.url),pairedPrefetch:a.type!==b.resourceType&&!contentPair,url:a.request.url,method:a.request.method,headers:b.request.headers,startHeaders:a.request.headers,
    network:a.requestId,handle:b.requestId};
}
export function verifyMime(op,mime){
  if(op.kind==='LOGO_FONT'){
    check(fontURL(op.url)&&op.method==='GET'&&op.type==='Font'&&mime==='font/woff2','MIME');
    return;
  }
  if(op.kind==='LOGO_CSS'){
    check(op.url===logoURL && op.method==='GET' && op.type==='Stylesheet' && mime==='text/css','MIME');
    return;
  }
  if(op.stylePrefetch===true){
    check(op.kind==='NUXT_STATIC' && op.method==='GET' && op.type==='Other' && op.pairedPrefetch===true &&
      styleURL(op.url) && mime==='text/css' && responseMime(op.kind,mime),'STYLE_MIME');
    return;
  }
  const ok=responseMime(op.kind,mime);
  check(ok&&(!isBeaconURL(op.url)||javascriptResponse({mimeType:mime,headers:{'content-type':mime}})),'MIME');
  if(op.type==='Script'||op.pairedPrefetch===true)check(/^(application|text)\/(java|ecma)script$/.test(mime),'MIME');
  if(op.type==='Stylesheet')check(mime==='text/css','MIME');
  if(op.type==='Font')check(responseMime('FONT',mime),'MIME');
}
export class Operations {
  constructor(owner,read){this.owner=Object.freeze({...owner});this.read=read;this.abort=new AbortController();
    this.ids=new Set();this.handles=new Set();this.active=new Set();this.bytes=0;this.peak=0;this.documentOK=false;this.stopped=false;}
  stop(){this.stopped=true;this.abort.abort();}
  async run(start,pause){
    try{
      check(!this.stopped,'STOPPED');const op=verifyPair(start,pause,this.owner);
      check(!this.ids.has(op.network)&&!this.handles.has(op.handle),'REPLAY');
      check(this.ids.size<limits.count,'OP_TOTAL_LIMIT');check(this.active.size<limits.active,'OP_ACTIVE_LIMIT');
      check(op.kind==='MAIN_HTML'?this.ids.size===0:this.documentOK,'NAVIGATION');
      this.ids.add(op.network);this.handles.add(op.handle);this.active.add(op.network);
      this.peak=Math.max(this.peak,this.active.size);
      try{
        const result=await this.read(op,this.abort.signal,n=>{this.bytes+=n;check(this.bytes<=limits.total,'BYTES')});
        check(!this.stopped,'CANCELLED');if(op.kind==='MAIN_HTML')this.documentOK=true;
        return {...result,kind:op.kind};
      }finally{this.active.delete(op.network)}
    }catch(e){this.stop();throw e}
  }
}

export function nodePairFacts(a,b,owner){
  const classes=new Set('Document Stylesheet Image Media Font Script TextTrack XHR Fetch Prefetch EventSource WebSocket Manifest SignedExchange Ping CSPViolationReport Preflight FedCM Other'.split(' '));
  const kind=v=>v==null?'ABSENT':classes.has(v)?v:'OTHER_ENUM';
  const eq=(l,r)=>l==null||r==null?null:l===r;
  const x=a?.params,y=b?.params;
  return {networkType:kind(x?.type),fetchType:kind(y?.resourceType),startSession:eq(a?.sessionId,owner.session),
    pauseSession:eq(b?.sessionId,owner.session),startFrame:eq(x?.frameId,owner.frame),pauseFrame:eq(y?.frameId,owner.frame),
    loader:eq(x?.loaderId,owner.loader),network:eq(x?.requestId,y?.networkId),url:eq(x?.request?.url,y?.request?.url),
    method:eq(x?.request?.method,y?.request?.method),document:eq(x?.documentURL,documentFor(owner.campaignPage))};
}
