// Strict TLS is complete and the peer address is inspected before the HTTPS agent
// receives a socket. No proxy, redirects, cookies, retries or ambient CA overrides.
import https from 'node:https';
import tls from 'node:tls';
import {lookup} from 'node:dns/promises';
import {publicIPv4} from '../cdp-startup-diagnostic/staging-egress.mjs';
import {ORIGINS} from '../staging-beacon-policy-v2/registry.mjs';
import {check,classify,limits,verifyMime} from './operations.mjs';
const allowedHosts=ORIGINS.map(s=>new URL(s).hostname);
export function firstPublic(records){
  check(Array.isArray(records)&&records.length>0&&records.length<=16&&records.every(r=>r.family===4&&publicIPv4(r.address)),'DNS');
  return records[0].address;
}
export function peerOK(socket,host,ip){
  return allowedHosts.includes(host)&&publicIPv4(ip)&&socket.authorized===true&&socket.remoteFamily==='IPv4'&&
    (!socket.alpnProtocol||socket.alpnProtocol==='http/1.1')&&socket.remotePort===443&&socket.remoteAddress===ip&&!tls.checkServerIdentity(host,socket.getPeerCertificate());
}
export class PinnedAgent extends https.Agent {
  constructor({resolveName=lookup,openTLS=tls.connect}={}){super({keepAlive:true,maxSockets:6,maxTotalSockets:6,maxFreeSockets:3,maxCachedSessions:0});
    this.resolveName=resolveName;this.openTLS=openTLS;this.opened=0;this.closed=false;this.pins=new Map();this.peers=new Set();}
  createConnection(options,callback){
    const host=options.host;
    if(this.closed||!allowedHosts.includes(host)||Number(options.port)!==443||++this.opened>limits.sockets){
      queueMicrotask(()=>callback(Error('CONNECT'),null));return;
    }
    if(!this.pins.has(host))this.pins.set(host,this.resolveName(host,{all:true,family:4,verbatim:true}).then(firstPublic));
    let socket,done=false;
    const finish=(err)=>{if(done)return;done=true;clearTimeout(timer);if(err)socket?.destroy();callback(err,err?null:socket);};
    const timer=setTimeout(()=>finish(Error('CONNECT_TIMEOUT')),5000);
    this.pins.get(host).then(ip=>{
      if(done||this.closed)return finish(Error('STOPPED'));
      socket=this.openTLS({host:ip,port:443,family:4,servername:host,rejectUnauthorized:true,
        ALPNProtocols:['http/1.1'],minVersion:'TLSv1.2'},()=>{
        if(this.closed||!peerOK(socket,host,ip))return finish(Error('TLS'));finish(null);
      });
      this.peers.add(socket);socket.once('close',()=>this.peers.delete(socket));
      socket.on('error',()=>finish(Error('TLS')));
    }).catch(()=>finish(Error('DNS')));
  }
  async close(){
    this.closed=true;const sockets=[...this.peers];const closed=sockets.map(s=>new Promise(ok=>s.once('close',ok)));
    this.destroy();for(const s of sockets)s.destroy();
    let timer;try{await Promise.race([Promise.all(closed),new Promise((_,no)=>timer=setTimeout(()=>no(Error('CLEANUP')),1500))]);}
    finally{clearTimeout(timer)}check(this.peers.size===0,'CLEANUP');
  }
}
// Only a finite public request variant can cross the browser/controller boundary.
const values = {
  'accept-language':['en-US','en-US,en;q=0.9'],
  'sec-ch-ua':['"Chromium";v="158", "Google Chrome";v="158"'],
  'sec-ch-ua-platform':['"Android"'],'sec-ch-ua-mobile':['?1'],
  'sec-fetch-site':['none','same-origin','same-site','cross-site'],
  'sec-fetch-mode':['navigate','cors','no-cors','same-origin'],
  'sec-fetch-dest':['document','script','style','font','empty','image','audio','video','track','manifest'],
  'sec-fetch-user':['?1'],'upgrade-insecure-requests':['1'],
  'purpose':['prefetch'],'sec-purpose':['prefetch'],
  'accept':['*/*','text/css,*/*;q=0.1','application/json','application/json, text/plain, */*',
    'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8',
    'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
    'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7']
};
export function outgoing(op,ua){
  const h={'accept-encoding':'identity','user-agent':ua};
  const seen=new Set();
  for(const [key,v] of Object.entries(op.headers)){
    const k=key.toLowerCase();check(!seen.has(k),'HEADERS');seen.add(k);
    check(!['authorization','proxy-authorization','cookie','cookie2','x-api-key','x-goog-api-key'].includes(k),'CREDENTIAL');
    if(k==='user-agent'){check(v===ua,'UA');continue;}
    if(k==='origin'){check(v===ORIGINS[0],'ORIGIN');}
    else if(k==='referer'){
      if(![ORIGINS[0]+'/ja/',ORIGINS[0]+'/'].includes(v)){
        const ref=new URL(v);
        check(ref.origin===ORIGINS[0]&&!ref.search&&ref.pathname.endsWith('.css'),'REFERER');
        classify({request:{url:v,method:'GET',headers:{}}},'Stylesheet');
      }
    }else if(Object.hasOwn(values,k)){check(values[k].includes(v),'HEADERS');}
    else continue;
    h[k]=v;
  }
  return h;
}
const hop=new Set(['connection','keep-alive','transfer-encoding','trailer','proxy-connection']);
export async function readResponse(op,signal,charge,{agent,ua,request=https.request}){
  const u=new URL(op.url),headers=outgoing(op,ua);
  const timed=AbortSignal.any([signal,AbortSignal.timeout(8000)]);
  return new Promise((resolve,reject)=>{
    const req=request({protocol:'https:',hostname:u.hostname,port:443,path:u.pathname+u.search,method:op.method,
      agent,headers,signal:timed,maxHeaderSize:limits.header},async res=>{
      try{
        check(res.statusCode===200,res.statusCode>=300&&res.statusCode<400?'REDIRECT':'HTTP_STATUS');
        const h=res.headersDistinct;
        check(!h.location&&!h['set-cookie']&&!h['www-authenticate']&&!h['proxy-authenticate']&&!h.upgrade,'RESPONSE_HEADERS');
        check(!h['content-encoding']||h['content-encoding'].length===1&&h['content-encoding'][0].toLowerCase()==='identity','ENCODING');
        check(h['content-type']?.length===1,'MIME');
        const mime=h['content-type'][0].split(';')[0].trim().toLowerCase();verifyMime(op,mime);
        const contentLength=h['content-length'];if(contentLength)check(contentLength.length===1&&/^\d{1,10}$/.test(contentLength[0])&&+contentLength[0]<=limits.response,'BYTES');
        check(!h.connection||h.connection.length===1&&/^(close|keep-alive)$/i.test(h.connection[0]),'HOP_HEADERS');
        const chunks=[];let bytes=0;
        for await(const chunk of res){bytes+=chunk.length;charge(chunk.length);check(bytes<=limits.response,'BYTES');chunks.push(chunk)}
        check(res.complete&&!(Object.keys(res.trailers).length)&&
          (op.method==='HEAD'?bytes===0:bytes>0&&(!contentLength||+contentLength[0]===bytes)),'TRUNCATED');
        const responseHeaders=[];for(let i=0;i<res.rawHeaders.length;i+=2){
          const name=res.rawHeaders[i],value=res.rawHeaders[i+1];if(hop.has(name.toLowerCase()))continue;
          check(!/[^\x20-\x7e\t]/.test(value),'RESPONSE_HEADERS');responseHeaders.push({name,value});
        }
        resolve({body:Buffer.concat(chunks,bytes).toString('base64'),responseCode:200,responseHeaders,mime,bytes});
      }catch(e){res.destroy();req.destroy();reject(e)}
    });
    req.once('upgrade',(_,socket)=>{socket.destroy();reject(Error('UPGRADE'))});
    req.once('error',e=>reject(Error(signal.aborted?'CANCELLED':['DNS','TLS','CONNECT_TIMEOUT','CONNECT'].includes(e.message)?e.message:'TRANSPORT')));
    req.end();
  });
}
