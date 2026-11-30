// Separate native positive. Both HTTP payloads are local constants. No resolver,
// upstream socket, client-selected route or JavaScript-initiated fetch exists.
import http from 'node:http';
import {setTimeout as delay} from 'node:timers/promises';
import {openGuarded} from '../cdp-startup-diagnostic/fixture-runner.mjs';
import {FixtureGateway,FIXTURE_URL as DOCUMENT} from '../cdp-startup-diagnostic/fixture-gateway.mjs';
import {fullBinaryHash} from '../font-ab-closed/native.mjs';
import {snapshot} from '../connect-postflush-closed/net-guard.mjs';
import {withClosedBudget, validBudget} from './budget.mjs';
import {recordDenial,journalReady} from './private-denials.mjs';

const HOST = new URL(DOCUMENT).host;
const ITEM = new URL('/closed-prefetch.txt', DOCUMENT).href;
const HTML = '<!doctype html><html><head><link rel="icon" href="data:,"><link rel="prefetch" href="/closed-prefetch.txt"></head><body><h1>Closed prefetch control</h1></body></html>';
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

export async function openPrefetchReceiver() {
  if(!journalReady())throw Error('PRIVATE_EVIDENCE_REQUIRED');
  const counters=init(HTTP_KEYS), sockets=new Set(), done=new Set();
  let closed=false,enabled=true,overflow=false,closing;
  const bump=k=>{if(counters[k]>=400)overflow=true;counters[k]=Math.min(401,counters[k]+1);};
  const server=http.createServer({maxHeaderSize:16384},(q,r)=>{
    const url=q.url?.startsWith('/')?'http://'+HOST+q.url:q.url;
    const kind=route(url);
    const allow=enabled&&journalReady()&&!overflow&&q.headers.host===HOST&&q.method==='GET'&&!unsafe(q.headers)&&
      (kind==='DOC'||kind==='ITEM'&&marker(q.headers)&&done.has('DOC'))&&!done.has(kind);
    q.resume();
    if(!allow){bump('denied_http');
      const reason=!enabled||!journalReady()?'DISABLED':overflow?'OVERFLOW':q.headers.host!==HOST?'HOST':
        q.method!=='GET'?'METHOD':unsafe(q.headers)?'CREDENTIAL':kind==='UNKNOWN'?'ROUTE':
        done.has(kind)?'DUPLICATE':kind==='ITEM'&&!marker(q.headers)?'MARKER':'ORDER';
      const bucket=kind==='DOC'?'FIXED_DOCUMENT':kind==='ITEM'?'FIXED_PREFETCH':q.url?'OTHER_REDACTED':'MISSING';
      if(!recordDenial('HTTP',reason,bucket))enabled=false;
      r.writeHead(403,{'Content-Length':0,'Connection':'close'});r.end();return;}
    done.add(kind);
    const doc=kind==='DOC', body=doc?HTML:'fixed prefetch control';
    bump(doc?'documents':'marked_get');
    r.once('finish',()=>bump(doc?'document_finished':'prefetch_finished'));
    r.writeHead(200,{'Content-Length':Buffer.byteLength(body),'Content-Type':doc?'text/html':'text/plain',
      'Cache-Control':doc?'no-store':'private, max-age=60','Connection':'close',
      'Content-Security-Policy':"default-src 'self'; img-src data:; script-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"});
    r.end(body);
  });
  for(const [event,key] of [['connect','denied_connect'],['upgrade','denied_upgrade']]){
    server.on(event,(_q,s)=>{bump(key);
      const kind=event==='upgrade'?route(_q.url?.startsWith('/')?'http://'+HOST+_q.url:_q.url):'UNKNOWN';
      const bucket=event==='connect'?'MISSING':kind==='DOC'?'FIXED_DOCUMENT':kind==='ITEM'?'FIXED_PREFETCH':_q.url?'OTHER_REDACTED':'MISSING';
      if(!recordDenial(event==='connect'?'CONNECT':'UPGRADE',event==='connect'?'TUNNEL_DENIED':'UPGRADE_DENIED',bucket))enabled=false;
      s.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');s.destroySoon();});
  }
  server.on('connection',s=>{sockets.add(s);s.on('error',()=>bump('errors'));s.on('close',()=>sockets.delete(s));});
  server.on('clientError',(_e,s)=>{bump('errors');s.destroy();});
  server.maxHeadersCount=0; // maxHeaderSize below is enforced by Node's parser; never silently truncate keys.
  server.maxConnections=16; server.requestTimeout=3000;server.headersTimeout=3000;server.timeout=3000;
  server.on('drop',()=>bump('errors'));
  await new Promise((ok,bad)=>{server.once('error',bad);server.listen(0,'127.0.0.1',ok);});
  server.on('error',()=>{enabled=false;bump('errors');});
  return {url:'http://127.0.0.1:'+server.address().port,
    stats(){return {...counters,open:Math.min(401,sockets.size),closed,overflow};},
    disable(){enabled=false;for(const s of sockets)s.destroy();},
    close(){return closing??=(async()=>{enabled=false;const end=new Promise(ok=>server.close(ok));
      server.closeAllConnections();for(const s of sockets)s.destroy();await end;closed=true;
      if(counters.errors||sockets.size)throw Error('FIXTURE_CLEANUP');})();}
  };
}

// Retain only two distinct handles, two network IDs and two literal routes in RAM.
// Each pause passes its own exact scheme/port/path/type/method/frame checks.
export class PrefetchGateway extends FixtureGateway {
  abortAck=0;
  #rows=new Map();
  #handles=new Set();
  #counts=init(CDP_KEYS);
  #failed=false;
  #loader=null;
  #starts=new Map();
  get counts(){return {...this.#counts};}
  fetchPatterns(){return [{urlPattern:'*',requestStage:'Request'}];}
  fail(code){
    if(!this.stopping && !this.#failed){this.#counts.unknown_refusals++;this.#failed=true;}
    return super.fail(code);
  }
  async request(e,id){
    const kind=route(e.request?.url);
    const validId=v=>typeof v==='string'&&v.length>0&&v.length<=256;
    const frame=this.sessions.get(this.primary)?.frame;
    const permit=!this.stopping&&this.primary&&id===this.primary&&frame&&e.frameId===frame &&
      validId(e.networkId)&&validId(e.requestId)&&!this.#rows.has(e.networkId)&&!this.#handles.has(e.requestId)&&
      !e.redirectedRequestId&&!Object.hasOwn(e,'responseStatusCode')&&!Object.hasOwn(e,'responseErrorReason') &&
      e.request.method==='GET'&&!Object.hasOwn(e.request,'postData')&&!e.request.hasPostData&&!unsafe(e.request.headers)&&
      (kind==='DOC'&&e.resourceType==='Document'&&!this.#counts.doc||
       kind==='ITEM'&&['Other','Prefetch'].includes(e.resourceType)&&marker(e.request.headers)&&
        this.#counts.doc===1&&!this.#counts.prefetch);
    if(!permit){
      this.localReason=!frame||frame!==e.frameId||id!==this.primary?'SCOPE':
        e.redirectedRequestId||Object.hasOwn(e,'responseStatusCode')||Object.hasOwn(e,'responseErrorReason')?'STAGE_OR_REDIRECT':
        e.request?.method!=='GET'||unsafe(e.request?.headers)||e.request?.hasPostData||Object.hasOwn(e.request||{},'postData')?'METHOD_OR_CREDENTIAL':
        !validId(e.requestId)||!validId(e.networkId)||this.#rows.has(e.networkId)||this.#handles.has(e.requestId)?'IDENTITY':'FIXED_ROUTE';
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
          if(kind!=='UNKNOWN'){
            if(!frame||p.frameId!==frame||!p.loaderId||!p.requestId||p.redirectResponse||
                this.#starts.has(p.requestId)||this.#starts.size>=2){this.fail('FIXTURE_STOP');return;}
            if(kind==='DOC')this.#loader=p.loaderId;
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
  const h=r.http,c=r.pauses;
  return h?.documents===1&&h.document_finished===1&&h.marked_get===1&&h.prefetch_finished===1&&
    c?.doc===1&&c.prefetch===1&&c.responses===2&&c.finished===2;
}
function safeClosed(r){
  const b=r.budget, h=r.http, c=r.pauses;
  return Boolean(r.cleanup==='COMPLETE' && h?.closed&&!h.open&&!h.errors&&!h.overflow&&
    !h.denied_http&&!h.denied_connect&&!h.denied_upgrade&&c&&!c.aborted&&!c.unknown_refusals&&
    b&&b.healthy&&b.coverage==='COMPLETE'&&!b.denials&&!b.active&&!b.queued&&b.pauses===b.completed);
}
function accepted(r){
  const h=r.http,c=r.pauses;
  return Boolean(r.observed&&safeClosed(r)&&r.budget.pauses===2&&r.budget.issued===2&&r.budget.peak<=2&&r.chrome&&r.binary_sha256&&r.phase==='COMPLETE'&&r.cleanup==='COMPLETE'&&delivered(r)&&
    h.closed&&!h.open&&!h.errors&&!h.overflow&&!h.denied_http&&!h.denied_connect&&!h.denied_upgrade&&
    !c.aborted&&!c.unknown_refusals);
}
export function validPrefetch(r){
  return exact(r,['passed','phase','chrome','binary_sha256','observed','http','pauses','budget','cleanup'])&&
    typeof r.passed==='boolean'&&typeof r.observed==='boolean'&&phaseValues.includes(r.phase)&&
    ['NOT_STARTED','UNKNOWN','FAILED','COMPLETE'].includes(r.cleanup)&&
    (r.chrome===null||typeof r.chrome==='string'&&/^Chrome\/\d{1,6}\.\d{1,6}\.\d{1,6}\.\d{1,6}$/.test(r.chrome))&&
    (r.binary_sha256===null||typeof r.binary_sha256==='string'&&/^[a-f0-9]{64}$/.test(r.binary_sha256))&&
    (r.http===null||exact(r.http,[...HTTP_KEYS,'closed','overflow'])&&ints(r.http,HTTP_KEYS)&&
      typeof r.http.closed==='boolean'&&typeof r.http.overflow==='boolean')&&
    (r.budget===null||validBudget(r.budget))&&
    (r.pauses===null||exact(r.pauses,CDP_KEYS)&&ints(r.pauses,CDP_KEYS))&&
    (!r.observed||delivered(r))&&r.passed===accepted(r);
}
export function expectedPrefetchDenials(r){
  const h=r?.http,b=r?.budget;
  if(!h||!b||h.overflow||h.errors||b.coverage!=='COMPLETE'||
      ![h.denied_http,h.denied_connect,h.denied_upgrade,b.denials].every(Number.isInteger))return null;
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
  const r={passed:false,phase:'ENVIRONMENT',chrome:null,binary_sha256:null,observed:false,http:null,pauses:null,budget:null,cleanup:'NOT_STARTED'};
  let ctx,proxy,observedClose=false,wireClose;
  try{
    if(process.getuid()===0||process.env.CHROME_PATH!=='/opt/google/chrome/chrome'||
        Object.keys(process.env).some(k=>!['PATH','LANG','LC_ALL','CHROME_PATH','HOME','TMPDIR'].includes(k)))return r;
    if(!snapshot().installed || snapshot().blocked_connects || snapshot().dns_attempts)return r;
    r.phase='BINARY';r.binary_sha256=await fullBinaryHash();
    r.phase='OPEN';r.cleanup='UNKNOWN';ctx=await openGuarded(withClosedBudget(PrefetchGateway),async()=>proxy=await openPrefetchReceiver());
    r.chrome=ctx.chrome;wireClose=new Promise(resolve=>ctx.gateway.wire.addEventListener('close',()=>{observedClose=true;resolve();},{once:true}));
    r.phase='NAVIGATION';await ctx.page.goto(DOCUMENT,{waitUntil:'load',timeout:15000});
    r.phase='DELIVERY';const end=performance.now()+7000;
    while(!ctx.gateway.stopping&&ctx.gateway.counts.finished<2&&performance.now()<end)await delay(25);
    r.http=proxy.stats();r.pauses=ctx.gateway.counts;
    r.observed=Boolean(!ctx.gateway.stopping&&delivered(r));
    if(r.observed && !snapshot().blocked_connects&&!snapshot().dns_attempts&&r.binary_sha256===await fullBinaryHash())r.phase='COMPLETE';
  }catch(e){
    if(!ctx&&r.phase==='OPEN'&&e?.fixed?.cleanup==='complete')r.cleanup='COMPLETE';
  }finally{
    if(ctx){
      try{
        const cleanup=await ctx.cleanup();
        await Promise.race([wireClose,delay(500)]);
        const codes=new Set(cleanup.stages.map(s=>s.code));
        r.cleanup=cleanup.status==='complete'&&observedClose&&
          ['PROCESS_EXIT_CONFIRMED','PROFILE_DELETED','PROXY_CLOSED','WIRE_CLOSED'].every(c=>codes.has(c))?'COMPLETE':'FAILED';
      }catch{r.cleanup='FAILED';}
      r.pauses=ctx.gateway.counts;r.budget=ctx.gateway.closedBudget.snapshot();
      if(ctx.gateway.stats.fatal&&r.phase==='COMPLETE')r.phase='DELIVERY';
    }
    if(proxy)r.http=proxy.stats();
    if(r.phase==='COMPLETE'&&r.cleanup!=='COMPLETE')r.phase='CLEANUP';
    r.passed=accepted(r);
  }
  return r;
}
