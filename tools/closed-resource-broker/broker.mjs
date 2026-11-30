import {assets,doc,route} from './resources.mjs';
const id=s=>typeof s==='string'&&s.length>0&&s.length<=256;
const has=(o,k)=>Object.hasOwn(o,k);
function safe(r){
  return r?.method==='GET'&&r.headers&&typeof r.headers==='object'&&!Array.isArray(r.headers)&&
    !['postData','postDataEntries'].some(k=>has(r,k))&&!r.hasPostData&&
    !Object.keys(r.headers).some(k=>/^(cookie2?|authorization|proxy-authorization|content-length|transfer-encoding|x-api-key|x-goog-api-key)$/i.test(k));
}
function marked(r){const p=Object.entries(r.headers).filter(([k])=>['purpose','sec-purpose'].includes(k.toLowerCase()));
  return p.length>0&&p.every(([,v])=>typeof v==='string'&&v.toLowerCase()==='prefetch');}

// Sole caller of the private upstream adapter. Only trusted gateway events enter.
// A permit stays occupied through source completion, fulfill ACK and matching
// Chrome response+terminal, even when their callbacks arrive out of order.
export class Broker {
  #source;#starts=new Map();#rows=new Map();#handles=new Set();#queue=[];#doc=null;#active=0;
  #stopped=false;#journal;#refused=0;#kinds=new Set();
  counts={pauses:0,started:0,peak:0,finished:0,ack:0,bufferMs:0,wireBytes:0,decodedBytes:0,encodedBytes:0,fulfillAckUs:0};
  get stopped(){return this.#stopped;}
  get refusals(){return this.#refused;}
  constructor(source,journal){this.#source=source;this.#journal=journal;}
  stop(cancel=false){this.#stopped=true;if(cancel)this.#source.cancel?.();for(const q of this.#queue.splice(0))q.no(Error('STOPPED'));}
  #deny(reason,key){
    this.#refused++;this.stop(true);
    this.#journal(reason,key??'REDACTED');throw Error(reason);
  }
  start(p,session,primary,frame){
    const key=route(p.request?.url);
    if(this.#stopped||!primary||session!==primary)return;
    if(!id(p.requestId)||this.#starts.has(p.requestId)||this.#starts.size>=400||has(p,'redirectResponse')||p.redirectHasExtraInfo===true)
      this.#deny('BINDING',key);
    this.#starts.set(p.requestId,{key,frame:p.frameId,loader:p.loaderId,
      valid:id(p.frameId)&&p.frameId===frame&&id(p.loaderId)&&safe(p.request)&&(key==='DOCUMENT'||p.documentURL===doc)});
  }
  async pause(e,session,primary,frame,fulfill){
    const key=route(e.request?.url);this.counts.pauses++;
    if(this.#stopped||this.counts.pauses>400)this.#deny('LIMIT',key);
    const start=this.#starts.get(e.networkId);
    if(!id(primary)||session!==primary||!id(frame)||e.frameId!==frame||!start?.valid||
      start.key!==key||start.frame!==frame||!id(e.requestId)||!id(e.networkId)||
      this.#handles.has(e.requestId)||this.#rows.has(e.networkId))this.#deny('BINDING',key);
    if(!key||!safe(e.request)||has(e,'redirectedRequestId')||has(e,'responseStatusCode')||has(e,'responseErrorReason'))this.#deny('POLICY',key);
    if(key==='PREFETCH'?(!['Fetch','Other','Prefetch'].includes(e.resourceType)||!marked(e.request)):assets[key][1]!==e.resourceType)this.#deny('POLICY',key);
    if(key==='DOCUMENT'?this.#doc!==null:start.loader!==this.#doc)this.#deny('BINDING',key);
    if(key==='DOCUMENT')this.#doc=start.loader;
    this.#handles.add(e.requestId);
    const row={key,frame,loader:start.loader,issued:false,responded:false,ended:false,ack:false,released:false};
    this.#rows.set(e.networkId,row);
    if(this.#active===6)await new Promise((ok,no)=>this.#queue.push({ok,no}));else this.#reserve();
    if(this.#stopped)throw Error('STOPPED');
    row.issued=true;this.counts.started++;
    try{
      const clock=performance.now();const r=await this.#source.read(key);
      this.counts.bufferMs+=Math.round(performance.now()-clock);
      if(this.#stopped)throw Error('STOPPED');
      this.counts.encodedBytes+=r.body.length;this.counts.wireBytes+=r.wireBytes;this.counts.decodedBytes+=r.decodedBytes;
      const sent=performance.now();
      await fulfill({requestId:e.requestId,responseCode:200,responseHeaders:r.responseHeaders,body:r.body});
      if(this.#stopped)throw Error('STOPPED');
      this.counts.fulfillAckUs+=Math.round((performance.now()-sent)*1000);
      row.ack=true;this.counts.ack++;this.#release(row);
    }catch{this.#deny('RESPONSE',key);}
  }
  #reserve(){this.#active++;this.counts.peak=Math.max(this.counts.peak,this.#active);}
  #release(row){
    if(row.released||!row.ended||!row.ack)return;
    row.released=true;this.#active--;this.counts.finished++;this.#kinds.add(row.key);
    const next=this.#queue.shift();if(next&&!this.#stopped){this.#reserve();next.ok();}
  }
  event(method,p,session,primary){
    if(this.#stopped||session!==primary||!primary)return;
    const r=this.#rows.get(p.requestId);
    if(!r?.issued)this.#deny('BINDING',this.#starts.get(p.requestId)?.key);
    if(method==='Network.responseReceived'){
      if(r.responded||r.ended||p.frameId!==r.frame||p.loaderId!==r.loader||
        route(p.response?.url)!==r.key||p.response.status!==200||p.response.mimeType!==assets[r.key][2]||
        p.response.fromDiskCache||p.response.fromPrefetchCache||p.response.fromServiceWorker)this.#deny('RESPONSE',r.key);
      r.responded=true;
    }else{
      if(method!=='Network.loadingFinished'||!r.responded||r.ended)this.#deny('RESPONSE',r.key);
      r.ended=true;this.#release(r);
    }
  }
  complete(){
    const c=this.counts;
    return !this.#stopped&&!this.#active&&!this.#queue.length&&this.#starts.size===this.#rows.size&&
      c.pauses===c.started&&c.started===c.finished&&c.finished===c.ack&&
      Object.keys(assets).every(key=>this.#kinds.has(key));
  }
}
