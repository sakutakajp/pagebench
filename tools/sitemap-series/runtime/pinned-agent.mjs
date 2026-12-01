// Strict TLS is complete and the peer address is inspected before the HTTPS agent
// receives a socket. No proxy, redirects, cookies, retries or ambient CA overrides.
import https from 'node:https';
import tls from 'node:tls';
import {lookup} from 'node:dns/promises';
import {publicIPv4} from '../../cdp-startup-diagnostic/staging-egress.mjs';
import {ORIGINS} from '../../staging-beacon-policy-v2/registry.mjs';
import {check,limits} from './operations.mjs';
import {logoPage,logoURL,fontHost,fontTicket,socketFont,siteOrigin} from './logo-css.mjs';
const allowedHosts=ORIGINS.map(s=>new URL(s).hostname);
function hostAllowed(host,page){
  return allowedHosts.includes(host)||((host==='fonts.googleapis.com'||host===fontHost)&&logoPage(page));
}
export function firstPublic(records){
  check(Array.isArray(records)&&records.length>0&&records.length<=16&&records.every(r=>r.family===4&&publicIPv4(r.address)),'DNS');
  return records[0].address;
}
export function peerOK(socket,host,ip,page){
  return hostAllowed(host,page)&&publicIPv4(ip)&&socket.authorized===true&&socket.remoteFamily==='IPv4'&&
    (!socket.alpnProtocol||socket.alpnProtocol==='http/1.1')&&socket.remotePort===443&&socket.remoteAddress===ip&&!tls.checkServerIdentity(host,socket.getPeerCertificate());
}
export class PinnedAgent extends https.Agent {
  constructor({resolveName=lookup,openTLS=tls.connect,page}={}){super({keepAlive:true,maxSockets:6,maxTotalSockets:6,maxFreeSockets:3,maxCachedSessions:0});
    this.page=page;this.resolveName=resolveName;this.openTLS=openTLS;this.opened=0;this.closed=false;this.pins=new Map();this.peers=new Set();}
  addRequest(req,options){
    if(options.host===fontHost){
      check(socketFont(options[fontTicket],this.page,'https://'+fontHost+req.path,true)&&req.method==='GET'&&
        Number(options.port)===443&&req.getHeader('host')===fontHost&&
        req.getHeaderNames().every(k=>['host','user-agent','accept','accept-encoding','origin'].includes(k))&&
        [undefined,siteOrigin].includes(req.getHeader('origin')),'SCOPE');
      options={...options,__pagebenchFontURL:'https://'+fontHost+req.path};
    }
    if(options.host==='fonts.googleapis.com'){
      const u=new URL(logoURL);
      check(logoPage(this.page)&&req.method==='GET'&&Number(options.port)===443&&req.path===u.pathname+u.search&&
        req.getHeader('host')===u.hostname&&['authorization','proxy-authorization','cookie','cookie2','referer','origin']
          .every(k=>req.getHeader(k)===undefined),'SCOPE');
    }
    return super.addRequest(req,options);
  }
  createConnection(options,callback){
    const host=options.host;
    if(host===fontHost&&!socketFont(options[fontTicket],this.page,options.__pagebenchFontURL)){
      queueMicrotask(()=>callback(Error('CONNECT'),null));return;
    }
    if(this.closed||!hostAllowed(host,this.page)||Number(options.port)!==443){
      queueMicrotask(()=>callback(Error('CONNECT'),null));return;
    }
    if(++this.opened>limits.sockets){queueMicrotask(()=>callback(Error('CONNECTION_LIMIT'),null));return;}
    if(!this.pins.has(host))this.pins.set(host,this.resolveName(host,{all:true,family:4,verbatim:true}).then(firstPublic));
    let socket,done=false;
    const finish=(err)=>{if(done)return;done=true;clearTimeout(timer);if(err)socket?.destroy();callback(err,err?null:socket);};
    const timer=setTimeout(()=>finish(Error('CONNECT_TIMEOUT')),5000);
    this.pins.get(host).then(ip=>{
      if(done||this.closed)return finish(Error('STOPPED'));
      socket=this.openTLS({host:ip,port:443,family:4,servername:host,rejectUnauthorized:true,
        ALPNProtocols:['http/1.1'],minVersion:'TLSv1.2'},()=>{
        if(this.closed||!peerOK(socket,host,ip,this.page))return finish(Error('TLS'));finish(null);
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
