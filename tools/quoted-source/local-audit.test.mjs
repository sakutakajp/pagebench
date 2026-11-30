import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import test from 'node:test';
import {joined} from './local-audit.mjs';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
const req=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const {NetworkRecorder}=await import(pathToFileURL(req.resolve('lighthouse/core/lib/network-recorder.js')));
const prefix='data:image/svg+xml,',svg='<svg xmlns="http://www.w3.org/2000/svg" width="2" height="2"><g><rect width="2" height="2"/></g></svg>';
const url=prefix+encodeURIComponent(svg),html='<img src="'+url+'">',doc='https://staging.hirameki.dev/ja/';
const events=(id,url,type,mime,size,local=false)=>{
 const common={requestId:id,type,frameId:'frame',loaderId:'loader'};
 return [
  ['requestWillBeSent',{...common,documentURL:doc,timestamp:1,initiator:{type:'parser'},request:{method:'GET',url,headers:{}}}],
  ...(local?[['requestServedFromCache',{requestId:id}]]:[]),
  ['responseReceived',{...common,timestamp:2,response:{status:200,url,mimeType:mime,headers:{},encodedDataLength:0}}],
  ['loadingFinished',{requestId:id,timestamp:3,encodedDataLength:size}]
 ].map(([m,params])=>({method:'Network.'+m,params}));
};
function payload(){
 const ops=[{network:'d',url:doc,type:'Document',method:'GET',bytes:html.length,mime:'text/html'},
   {network:'f',url:doc+'font.woff2',type:'Font',method:'GET',bytes:18,mime:'font/woff2'}];
 return {frame:'frame',loader:'loader',operations:ops,documentForLocal:Buffer.from(html).toString('base64'),
  brokerDeliveries:ops.map(o=>({id:o.network,handle:'h'+o.network,documentBodyDigest:o.network==='d'?createHash('sha256').update(html).digest('hex'):null,ack:true,response:true,terminal:true,disposed:true,reply:true})),
  localEvidence:[{id:'img',url,length:svg.length,rendered:true}],
  log:[...ops.flatMap(o=>events(o.network,o.url,o.type,o.mime,o.bytes)),...events('img',url,'Image','image/svg+xml',0,true)]};
}
test('exact source reparse and separate terminal/delivery counts preserve the original log for actual Lighthouse',()=>{
 const p=payload(),raw=JSON.stringify(p.log);const o=joined(p);
 assert.deepEqual([o.local_images,o.local_rendered,o.broker_acks,o.broker_terminals,o.observed_starts],[1,1,2,2,3]);
 const r=new NetworkRecorder();for(const e of p.log)r.dispatch({...e,targetType:'page',sessionId:'page'});
 const local=r.getRawRecords().find(o=>o.requestId==='img');assert(local.finished&&local.fromMemoryCache&&local.transferSize===0);
 assert.equal(JSON.stringify(p.log),raw);
});
test('no local evidence substitutes for a network read, marker, render or terminal',()=>{
 for(const mutate of [p=>p.log.pop(),p=>p.log.splice(-3,1),p=>p.log.push(p.log.at(-1)),
  p=>p.localEvidence[0].id='d',p=>p.localEvidence[0].rendered=false,p=>p.brokerDeliveries[0].ack=false,
  p=>p.brokerDeliveries[1].handle=p.brokerDeliveries[0].handle,p=>p.localEvidence[0].length++,
  p=>p.documentForLocal=Buffer.from('x'.repeat(html.length)).toString('base64'),
  p=>p.log.at(-2).params.response.fromDiskCache=true,p=>p.log.at(-2).params.loaderId='wrong',
  p=>p.log.at(-4).params.request.headers.Cookie='inert',
  p=>p.log.push({method:'Network.dataReceived',params:{requestId:'unbound',dataLength:1}})]){
   const p=payload();mutate(p);assert.throws(()=>joined(p),/TRACE_BIND/);
 }
});

test('both projections must accept exactly the same closed header cases on untouched log rows',()=>{
 const cases=JSON.parse(readFileSync(new URL('./local-header-cases.json',import.meta.url)));
 for(const {request,reason} of cases){
   const p=payload(),r=p.log.at(-4).params.request;delete r.headers;Object.assign(r,request);
   if(reason===null) assert.equal(joined(p).local_terminals,1);else assert.throws(()=>joined(p),/TRACE_BIND/);
 }
});
test('local observations have no Fetch or broker delivery and every delivery terminates exactly once',()=>{
 for(const edit of [
  p=>p.log.push({method:'Fetch.requestPaused',params:{requestId:'h-local',networkId:'img'}}),
  p=>p.operations.push(p.operations[0]),p=>p.log.push(p.log[2]),p=>p.log.splice(1,0,p.log[1]),
  p=>p.log.at(-2).params.response.headers=[],p=>p.log.at(-1).params.encodedDataLength=0.5
 ]){
   const p=payload();edit(p);assert.throws(()=>joined(p),/TRACE_BIND/);
 }
});

test('auditor re-extracts a unique SSR-encoded src from the independently committed delivered document',()=>{
  const run=markup=>{
    const p=payload(),b=Buffer.from(markup);
    p.documentForLocal=b.toString('base64');p.operations[0].bytes=b.length;
    p.brokerDeliveries[0].documentBodyDigest=createHash('sha256').update(b).digest('hex');
    p.log.find(e=>e.method==='Network.loadingFinished'&&e.params.requestId==='d').params.encodedDataLength=b.length;
    return joined(p);
  };
  const escaped=html.replace('data:', 'data&#58;');
  assert.equal(run(escaped).local_rendered,1);
  for(const invalid of [escaped+html,'<template>'+escaped+'</template>',escaped.replace('&#58;', '&amp;#58;')])
    assert.throws(()=>run(invalid),/TRACE_BIND/);
});
