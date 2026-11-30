// Same Slot46 accepted routes, status, headers, bytes and fixed close handling.
import http from 'node:http';
import {asset,html,classify} from '../font-ab-closed/fixture.mjs';
import {recordSocketDenial,journalReady} from './private-denials.mjs';
function bucketForUpgrade(q){
  const {route}=classify(q);
  return route==='DOCUMENT'?'FIXED_DOCUMENT':route==='FONT'?'FIXED_FONT':q.url?'OTHER_REDACTED':'MISSING';
}
export async function fixture(mode){if(!journalReady())throw Error('PRIVATE_EVIDENCE_REQUIRED');const font=await asset(),body=Buffer.from(html(mode)),sockets=new Set();let enabled=true,closed=false,closing;
 const s={receipts:0,documents:0,font_get:0,font_response_finished:0,document_response_finished:0,denied_font:0,denied_other:0,connect_denied:0,upgrade_denied:0,socket_errors:0,client_errors:0,overflow:false};
 const phase=()=>s.documents===0?'BEFORE_DOCUMENT':s.document_response_finished===0?'DOCUMENT_OPEN':'AFTER_DOCUMENT';
 const bump=k=>{if(s[k]>=64){s.overflow=true;return;}s[k]++;};
 const server=http.createServer((q,r)=>{bump('receipts');const c=classify(q,enabled&&journalReady(),s.overflow);q.resume();if(c.reason!=='ALLOW'){bump(c.route==='FONT'?'denied_font':'denied_other');
     const reason=c.reason==='METHOD'||c.reason==='HOST'||c.reason==='CREDENTIAL'||c.reason==='ROUTE'||c.reason==='OVERFLOW'||c.reason==='DISABLED'?c.reason:'UNKNOWN';
     const bucket=c.route==='DOCUMENT'?'FIXED_DOCUMENT':c.route==='FONT'?'FIXED_FONT':typeof q.url==='string'&&q.url?'OTHER_REDACTED':'MISSING';
     if(!recordSocketDenial('HTTP',reason,bucket,q,phase()))enabled=false;r.writeHead(403,{'Content-Length':0,'Connection':'close'});r.end();return;}
 const f=c.route==='FONT';bump(f?'font_get':'documents');const bytes=f?font:body;r.once('finish',()=>bump(f?'font_response_finished':'document_response_finished'));
 r.writeHead(200,{'Content-Type':f?'font/woff2':'text/html','Content-Length':bytes.length,'Cache-Control':'no-store','Connection':'close','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; font-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"});r.end(bytes);});
 server.maxHeadersCount=0; // Do not silently ignore credential headers after header 32.
 server.headersTimeout=2000;server.requestTimeout=3000;server.timeout=3000;
 server.on('connection',skt=>{sockets.add(skt);skt.on('error',()=>bump('socket_errors'));skt.on('close',()=>sockets.delete(skt));});server.on('clientError',(_e,skt)=>{bump('client_errors');skt.destroy();});
 for(const event of ['connect','upgrade'])server.on(event,(_q,skt)=>{bump(event+'_denied');
    if(!recordSocketDenial(event==='connect'?'CONNECT':'UPGRADE',event==='connect'?'TUNNEL_DENIED':'UPGRADE_DENIED',
        event==='connect'?'MISSING':bucketForUpgrade(_q),_q,phase()))enabled=false;
    skt.end('HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n');skt.destroySoon();});
 await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});server.on('error',()=>{enabled=false;});
 return {url:'http://127.0.0.1:'+server.address().port,snapshot:()=>({...s,closed,open_sockets:sockets.size,upstream_connections:0,forwarding:'ABSENT'}),disable(){enabled=false;for(const skt of sockets)skt.destroy();},close(){return closing??=(async()=>{enabled=false;await new Promise(resolve=>{server.close(resolve);server.closeAllConnections();for(const skt of sockets)skt.destroy();});closed=true;if(s.socket_errors||s.client_errors||sockets.size)throw Error('PROXY_CLEANUP');})();}};
}
