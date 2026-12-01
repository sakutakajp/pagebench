// Agent, DNS, peer pinning and TLS are the exact Slot 93 implementation.
import {documentFor,redirectInfo} from '../target.mjs';
import https from 'node:https';
import {ORIGINS} from '../../staging-beacon-policy-v2/registry.mjs';
import {check,classify,limits,verifyMime} from './operations.mjs';
export {PinnedAgent} from './pinned-agent.mjs';
import {logoPage,logoURL,maxSheet,fontURL,siteOrigin,maxFont,consumeFont,fontTicket,validFontBytes} from './logo-css.mjs';
import {projectHeaders} from '../../module-parent/headers.mjs';
export function outgoing(op, ua, parent, page) {
  if(!ORIGINS.includes(new URL(op.url).origin))
    check(logoPage(page)&&op.method==='GET'&&(
      (op.kind==='LOGO_CSS'&&op.type==='Stylesheet'&&op.url===logoURL)||
      (op.kind==='LOGO_FONT'&&op.type==='Font'&&fontURL(op.url))),'SCOPE');
  if(op.kind==='LOGO_FONT'){
    check(logoPage(page)&&op.method==='GET'&&op.type==='Font'&&fontURL(op.url),'SCOPE');
    // The initiating stylesheet can appear as the browser referrer. Validate both
    // views, then omit it unconditionally from the outbound request.
    const withoutRef=raw=>Object.fromEntries(Object.entries(raw).map(([k,v])=>{
      if(k.toLowerCase()!=='referer')return [k,v];
      check(['',documentFor(page),siteOrigin+'/',logoURL,'https://fonts.googleapis.com/'].includes(v),'REFERER');
      return [k,''];
    }));
    const refs=raw=>Object.entries(raw).filter(([k])=>k.toLowerCase()==='referer').map(([,v])=>v);
    const a=refs(op.startHeaders),b=refs(op.headers);
    check(a.length<=1&&b.length<=1&&(!a.length||!b.length||a[0]===b[0]),'REFERER');
    const h=projectHeaders({...op,startHeaders:withoutRef(op.startHeaders),headers:withoutRef(op.headers)},ua,documentFor(page),()=>{throw Error('REFERER')});
    check(!h.purpose&&!h['sec-purpose']&&(!Object.hasOwn(h,'origin')||h.origin===siteOrigin),'SCOPE');
    return {'user-agent':ua,accept:h.accept,'accept-encoding':'identity',...(h.origin?{origin:siteOrigin}:{})};
  }
  const h=projectHeaders(op, ua, documentFor(page), ref => {
    classify({request:{url:ref,method:'GET',headers:{}}},'Stylesheet',page);
  },parent);
  if(op.kind!=='LOGO_CSS')return h;
  check(logoPage(page)&&op.url===logoURL&&op.method==='GET'&&op.type==='Stylesheet','SCOPE');
  return {'user-agent':ua,accept:h.accept,'accept-encoding':'identity'};
}
const hop=new Set(['connection','keep-alive','transfer-encoding','trailer','proxy-connection']);
export async function readResponse(op,signal,charge,{agent,ua,request=https.request,parent,page,ticket}){
  const u=new URL(op.url),headers=outgoing(op,ua,parent,page);
  const font=op.kind==='LOGO_FONT';
  if(font)consumeFont(ticket,page,op);
  const byteLimit=font?maxFont:op.kind==='LOGO_CSS'?maxSheet:limits.response;
  const timed=AbortSignal.any([signal,AbortSignal.timeout(8000)]);
  return new Promise((resolve,reject)=>{
    const req=request({protocol:'https:',hostname:u.hostname,port:443,path:u.pathname+u.search,method:op.method,
      agent,headers,...(font?{[fontTicket]:ticket}:{}),signal:timed,maxHeaderSize:limits.header},async res=>{
      try{
        if(page && op.kind==='MAIN_HTML' && op.type==='Document' && op.url===documentFor(page) && [301,302,303,307,308].includes(res.statusCode)){
          const error=Error('REDIRECT');
          error.redirect=redirectInfo(page,res.statusCode,res.headersDistinct);
          throw error;
        }
        check(res.statusCode===200,res.statusCode>=300&&res.statusCode<400?'REDIRECT':'HTTP_STATUS');
        const h=res.headersDistinct;
        check(!h.location&&!h['set-cookie']&&!h['www-authenticate']&&!h['proxy-authenticate']&&!h.upgrade,'RESPONSE_HEADERS');
        check(!h['content-encoding']||h['content-encoding'].length===1&&h['content-encoding'][0].toLowerCase()==='identity','ENCODING');
        check(h['content-type']?.length===1,'MIME');
        const mime=h['content-type'][0].split(';')[0].trim().toLowerCase();verifyMime(op,mime);
        if(font){
          const cors=h['access-control-allow-origin'];
          check(cors?.length===1&&['*',siteOrigin].includes(cors[0])&&!h['access-control-allow-credentials'],'RESPONSE_HEADERS');
        }
        const contentLength=h['content-length'];if(contentLength)check(contentLength.length===1&&/^\d{1,10}$/.test(contentLength[0])&&+contentLength[0]<=byteLimit,'BYTES');
        check(!h.connection||h.connection.length===1&&/^(close|keep-alive)$/i.test(h.connection[0]),'HOP_HEADERS');
        const chunks=[];let bytes=0;
        for await(const chunk of res){bytes+=chunk.length;charge(chunk.length);check(bytes<=byteLimit,'BYTES');chunks.push(chunk)}
        check(res.complete&&!(Object.keys(res.trailers).length)&&
          (op.method==='HEAD'?bytes===0:bytes>0&&(!contentLength||+contentLength[0]===bytes)),'TRUNCATED');
        const responseHeaders=[];for(let i=0;i<res.rawHeaders.length;i+=2){
          const name=res.rawHeaders[i],value=res.rawHeaders[i+1];if(hop.has(name.toLowerCase()))continue;
          check(!/[^\x20-\x7e\t]/.test(value),'RESPONSE_HEADERS');responseHeaders.push({name,value});
        }
        const body=Buffer.concat(chunks,bytes);
        if(font)validFontBytes(body);
        resolve({body:body.toString('base64'),responseCode:200,responseHeaders,mime,bytes});
      }catch(e){reject(e);res.destroy();req.destroy()}
    });
    req.once('upgrade',(_,socket)=>{socket.destroy();reject(Error('UPGRADE'))});
    req.once('error',e=>reject(Error(signal.aborted?'CANCELLED':['DNS','TLS','CONNECT_TIMEOUT','CONNECT','CONNECTION_LIMIT'].includes(e.message)?e.message:'TRANSPORT')));
    req.end();
  });
}
