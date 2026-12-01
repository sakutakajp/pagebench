// Agent, DNS, peer pinning and TLS are the exact Slot 93 implementation.
import https from 'node:https';
import {ORIGINS} from '../staging-beacon-policy-v2/registry.mjs';
import {check,classify,limits,verifyMime} from '../quoted-source/operations.mjs';
export {PinnedAgent} from '../quoted-source/https.mjs';
import {projectHeaders} from './headers.mjs';
export function outgoing(op, ua, parent) {
  return projectHeaders(op, ua, ORIGINS[0]+'/ja/', ref => {
    classify({request:{url:ref,method:'GET',headers:{}}},'Stylesheet');
  },parent);
}
const hop=new Set(['connection','keep-alive','transfer-encoding','trailer','proxy-connection']);
export async function readResponse(op,signal,charge,{agent,ua,request=https.request,parent}){
  const u=new URL(op.url),headers=outgoing(op,ua,parent);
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
    req.once('error',e=>reject(Error(signal.aborted?'CANCELLED':['DNS','TLS','CONNECT_TIMEOUT','CONNECT','CONNECTION_LIMIT'].includes(e.message)?e.message:'TRANSPORT')));
    req.end();
  });
}
