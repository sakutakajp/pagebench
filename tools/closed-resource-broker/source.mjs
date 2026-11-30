// The closed origin has only a private Unix socket. No TCP listener, HTTPS
// client, resolver, browser-facing endpoint, redirect follow or live switch.
import http from 'node:http';
import {mkdtemp,rm,chmod} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {gzipSync,gunzipSync} from 'node:zlib';
import {performance} from 'node:perf_hooks';
import {assets,representations,csp} from './resources.mjs';

const MAX=512*1024;
export function decodeResponse(key,status,headers,wire){
  if(!Object.hasOwn(assets,key)||status!==200||wire.length>MAX)throw Error('RESPONSE');
  const h={};
  const permitted=['content-type','content-length','content-encoding','content-security-policy','cache-control','connection','date'];
  for(const [name,values] of Object.entries(headers)){
    if(!permitted.includes(name)||values.length!==1)throw Error('HEADERS');
    h[name]=values[0];
  }
  if(h['content-type']!==assets[key][2]||String(wire.length)!==h['content-length']||
    h['cache-control']!==(key==='PREFETCH'?'private, max-age=60':'no-store')||
    (key==='DOCUMENT'?h['content-security-policy']!==csp:h['content-security-policy']!==undefined))throw Error('SEMANTICS');
  const encoding=h['content-encoding'];
  if(encoding!==undefined&&encoding!=='gzip')throw Error('ENCODING');
  const bytes=encoding?gunzipSync(wire,{maxOutputLength:MAX}):wire;
  if(!bytes.length||bytes.length>MAX)throw Error('SIZE');
  const responseHeaders=[{name:'Content-Type',value:h['content-type']},{name:'Content-Length',value:String(bytes.length)},
    {name:'Cache-Control',value:h['cache-control']}];
  if(key==='DOCUMENT')responseHeaders.push({name:'Content-Security-Policy',value:csp});
  return {body:bytes.toString('base64'),responseHeaders,wireBytes:wire.length,decodedBytes:bytes.length};
}

export async function privateOrigin(){
  const bytes=await representations(),root=await mkdtemp(join(tmpdir(),'pb-broker-')),socketPath=join(root,'http.sock');
  const counts={received:0,finished:0,peak:0,marked:0,byKind:{},wireBytes:0,decodedBytes:0,readMs:0,headersToEndUs:0};
  let active=0;
  const server=http.createServer({maxHeaderSize:4096},(q,r)=>{
    const key=Object.keys(assets).find(k=>assets[k][0]===q.url);
    if(!key||q.method!=='GET'||q.headers.host!=='fixture.invalid'||q.headers.authorization||q.headers.cookie||
      (key==='PREFETCH')!==(q.headers['sec-purpose']==='prefetch')){r.writeHead(403);r.end();return;}
    counts.received++;counts.byKind[key]=(counts.byKind[key]??0)+1;if(key==='PREFETCH')counts.marked++;
    counts.peak=Math.max(counts.peak,++active);
    const compressed=key==='DOCUMENT'||key==='STYLE'||key==='SCRIPT';
    const body=compressed?gzipSync(bytes[key]):bytes[key];
    r.once('finish',()=>{counts.finished++;});r.once('close',()=>{active--;});
    r.writeHead(200,{'content-type':assets[key][2],'content-length':String(body.length),
      'cache-control':key==='PREFETCH'?'private, max-age=60':'no-store',
      ...(key==='DOCUMENT'?{'content-security-policy':csp}:{}),...(compressed?{'content-encoding':'gzip'}:{})});
    r.end(body);
  });
  try{
    await new Promise((ok,no)=>{server.once('error',no);server.listen(socketPath,ok);});
    await chmod(socketPath,0o600);
  }catch(e){server.close();await rm(root,{recursive:true,force:true});throw e;}
  return {counts,async read(key,signal){
    if(!Object.hasOwn(assets,key)||signal.aborted)throw Error('FIXED_SOURCE_ONLY');
    const start=performance.now();
    const result=await new Promise((resolve,reject)=>{
      const q=http.request({socketPath,path:assets[key][0],method:'GET',agent:false,signal,
        headers:{host:'fixture.invalid',...(key==='PREFETCH'?{'sec-purpose':'prefetch'}:{})}},r=>{
          const headersAt=performance.now(),parts=[];let size=0;
          r.on('error',reject);r.on('data',b=>{size+=b.length;if(size>MAX)q.destroy(Error('SIZE'));else parts.push(b);});
          r.on('end',()=>{try{if(!r.complete)throw Error('PARTIAL');counts.headersToEndUs+=Math.round((performance.now()-headersAt)*1000);resolve(decodeResponse(key,r.statusCode,r.headersDistinct,Buffer.concat(parts)));}catch(e){reject(e);}});
        });
      const timer=setTimeout(()=>q.destroy(Error('DEADLINE')),3000);q.on('error',reject);q.on('close',()=>clearTimeout(timer));q.end();
    });
    counts.wireBytes+=result.wireBytes;counts.decodedBytes+=result.decodedBytes;counts.readMs+=Math.round(performance.now()-start);
    return result;
  },async close(){
    const finish=new Promise((ok,no)=>server.close(e=>e?no(e):ok()));server.closeAllConnections();
    try{await finish;}finally{await rm(root,{recursive:true,force:true});}
  }};
}
