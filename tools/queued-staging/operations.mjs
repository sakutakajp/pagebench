// Only verified pairs enter transport. Identifiers and URLs are private process memory.
import {classifyRequest,TARGET,responseMime} from '../staging-beacon-policy-v2/policy.mjs';
import {ORIGINS,POLICY_ID,selectPolicy} from '../staging-beacon-policy-v2/registry.mjs';
import {isBeaconURL,javascriptResponse} from '../staging-beacon-policy-v2/beacon-read.mjs';
const registration=selectPolicy(POLICY_ID);
export const limits=Object.freeze({count:registration.request_limit,active:registration.inflight_limit,
  response:8*1024*1024,total:32*1024*1024,header:32768,sockets:32});
export const check=(value,reason)=>{if(!value)throw Error(reason)};
const id=v=>typeof v==='string'&&v.length>0&&v.length<=256;
export function classify(e,kind){
  const r=e?.request;
  check(r&&typeof r.url==='string'&&r.url.length<=8192&&typeof r.headers==='object'&&r.headers!==null&&!Array.isArray(r.headers),'REQUEST');
  check(!['redirectResponse','redirectedRequestId','responseStatusCode','responseErrorReason','responseHeaders'].some(k=>Object.hasOwn(e,k))&&!e.redirectHasExtraInfo,'REDIRECT');
  check(!r.hasPostData&&!['postData','postDataEntries'].some(k=>Object.hasOwn(r,k)),'BODY');
  check(!r.urlFragment,'ORIGIN');
  const u=new URL(r.url);
  const raw=r.url.replace(/^https:\/\/([a-z.]+):443\//,'https://$1/');
  check(u.href===raw&&ORIGINS.includes(u.origin)&&!u.username&&!u.password&&!u.hash,'ORIGIN');
  const decision=classifyRequest({request:r,resourceType:kind});
  check(decision.code==='ALLOW',decision.code);
  if(u.href===TARGET)check(kind==='Document'&&r.method==='GET','NAVIGATION');
  if(u.origin===ORIGINS[2])check(kind==='Script'&&r.method==='GET'&&isBeaconURL(r.url),'BEACON');
  return decision.kind;
}
export function verifyPair(start,pause,owner){
  check(id(owner.session)&&id(owner.frame)&&id(owner.loader)&&start.sessionId===owner.session&&pause.sessionId===owner.session,'OWNER');
  const a=start.params,b=pause.params;
  check(a.frameId===owner.frame&&b.frameId===owner.frame&&a.loaderId===owner.loader,'FRAME');
  check(id(b.requestId)&&id(a.requestId)&&a.requestId===b.networkId,'PAIR');
  check(a.type===b.resourceType&&a.request?.url===b.request?.url&&a.request?.method===b.request?.method&&a.documentURL===TARGET,'PAIR');
  const kind=classify(a,a.type);check(classify(b,b.resourceType)===kind,'PAIR');
  return {kind,type:a.type,url:a.request.url,method:a.request.method,headers:b.request.headers,startHeaders:a.request.headers,
    network:a.requestId,handle:b.requestId};
}
export function verifyMime(op,mime){
  const ok=responseMime(op.kind,mime);
  check(ok&&(!isBeaconURL(op.url)||javascriptResponse({mimeType:mime,headers:{'content-type':mime}})),'MIME');
  if(op.type==='Script')check(/^(application|text)\/(java|ecma)script$/.test(mime),'MIME');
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
