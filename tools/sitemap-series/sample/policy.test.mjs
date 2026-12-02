import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {EventEmitter} from 'node:events';
import {Readable} from 'node:stream';
import {closedFixturePage,samplePin,verifyBytes,documentURL,fontURL,length,digest} from './policy.mjs';
import {selectPage} from '../target.mjs';
import {Operations} from '../runtime/operations.mjs';
import {readResponse} from '../runtime/https.mjs';
import {checkContentPairs} from '../runtime/content-audit.mjs';
const owner={session:'s',frame:'f',loader:'l',witness:'OTHER_FETCH',campaignPage:selectPage(205)};
const bytes=readFileSync(new URL('../../font-ab-closed/assets/font.woff2',import.meta.url));
function pair(url,font=true){
  const id=font?'n':'d', req={method:'GET',url,headers:{}};
  return [{sessionId:'s',params:{frameId:'f',loaderId:'l',documentURL,type:font?'Fetch':'Document',
    requestId:id,request:structuredClone(req)}},{sessionId:'s',params:{frameId:'f',networkId:id,
    requestId:id+'h',resourceType:font?'XHR':'Document',request:structuredClone(req)}}];
}
function transport(headers,body=bytes,status=200){
  return (options,callback)=>{
    assert.equal(options.hostname,'staging.hirameki.dev');assert.equal(options.port,443);
    assert.equal(options.path,'/tools/fonts/HiramekiMinchoJP.sample.woff2');assert.equal(options.method,'GET');
    const req=new EventEmitter(); req.destroy=()=>{};
    req.end=()=>{const res=Readable.from([body]);
      Object.assign(res,{statusCode:status,headersDistinct:headers,rawHeaders:Object.entries(headers).flat(2),
        complete:true,trailers:{}});callback(res)};
    return req;
  };
}
const changes={
  method:(a,b)=>{a.request.method=b.request.method='POST'},body:(a,b)=>{b.request.postData=''},
  pauseMarker:(a,b)=>{b.request.headers.Purpose='prefetch'},startMarker:a=>{a.request.headers['sec-purpose']=''},
  reverse:(a,b)=>{a.type='XHR';b.resourceType='Fetch'},equal:(a,b)=>{b.resourceType=a.type},
  token:(a,b)=>{a.request.headers.Authorization='model'},cookie:(a,b)=>{b.request.headers.Cookie='model'},
  full:(a,b)=>{a.request.url=b.request.url=fontURL.replace('.sample','')},
  otherFont:(a,b)=>{a.request.url=b.request.url=fontURL.replace('Mincho','Gothic')},
  query:(a,b)=>{a.request.url=b.request.url=fontURL+'?'},fragment:(a,b)=>{a.request.url=b.request.url=fontURL+'#'},
  port:(a,b)=>{a.request.url=b.request.url=fontURL.replace('.dev/','.dev:443/')},
  userinfo:(a,b)=>{a.request.url=b.request.url=fontURL.replace('https://','https://model@')},
  foreign:(a,b)=>{a.request.url=b.request.url=fontURL.replace('staging.','')},
  newHandle:(a,b)=>{b.networkId='other'},wrongURL:a=>{a.request.url+='?'},frame:a=>{a.frameId='other'},
  loader:a=>{a.loaderId='other'},document:a=>{a.documentURL+='?'},redirect:a=>{a.redirectResponse={}},
  sender:(a,b,start,pause)=>{pause.sessionId='other'}
};
for(const [name,change] of Object.entries(changes))test('no read: '+name,async()=>{
  let reads=0;const ops=new Operations(owner,()=>{reads++;throw Error('read')});
  ops.documentOK=true;
  const [start,pause]=pair(fontURL);change(start.params,pause.params,start,pause);
  await assert.rejects(ops.run(start,pause));assert.equal(reads,0);
});
test('wrong campaign and undelivered document have zero reads',async()=>{
  for(const selected of [selectPage(195),owner.campaignPage]){
    let reads=0;const ops=new Operations({...owner,campaignPage:selected},()=>{reads++});
    const [a,b]=pair(fontURL);a.params.documentURL=selected.url;
    ops.documentOK=selected.index===195;await assert.rejects(ops.run(a,b));assert.equal(reads,0);
  }
});
for(const variant of ['stage-size-wrong-digest','mime','status','redirect','credential-response','length','truncated','over','magic','digest'])
test('bounded transport and delivery: '+variant,async()=>{
  let n=0;const body=Buffer.from(bytes.subarray(0,length));let value=body, code=200;
  const h={'content-type':['font/woff2'],'content-length':[String(length)]};
  if(variant==='mime')h['content-type']=['application/octet-stream'];
  if(variant==='status')code=500;
  if(variant==='redirect'){code=302;h.location=['/'];}
  if(variant==='credential-response')h['set-cookie']=['model'];
  if(variant==='length')h['content-length']=[String(length+1)];
  if(variant==='truncated'){delete h['content-length'];value=body.subarray(0,-1);}
  if(variant==='over'){delete h['content-length'];value=Buffer.concat([body,Buffer.alloc(1)]);}
  if(variant==='magic')body[0]^=1;
  if(variant==='digest')body[31]^=1;
  const ops=new Operations(owner,(op,signal,charge)=>{
    if(op.type==='Document')return {mime:'text/html'};
    n++;return readResponse(op,signal,charge,{page:owner.campaignPage,ua:'fixture',request:transport(h,value,code)});
  });
  await ops.run(...pair(documentURL,false));
  await assert.rejects(ops.run(...pair(fontURL)));
  assert.equal(n,1);
});
function audit(){
  const [a,b]=pair(fontURL);b.startSessionId='s';
  return {frame:'f',loader:'l',selectedSession:'s',campaignOwner:owner,witness:'OTHER_FETCH',pairedPrefetchViews:0,
    contentPauses:[],stylePauses:[],styleDocument:null,samplePauses:[{digest,pause:b}],
    operations:[{network:'n',url:fontURL,type:'Fetch',pauseType:'XHR',pauseMarked:false,method:'GET',mime:'font/woff2',bytes:length}],
    brokerDeliveries:[{id:'n',handle:'nh',ack:true,reply:true,disposed:true,terminal:true,response:true}],
    log:[{method:'Network.requestWillBeSent',params:a.params},
      {method:'Network.responseReceived',params:{requestId:'n',frameId:'f',loaderId:'l',type:'Fetch',
        response:{url:fontURL,status:200,mimeType:'font/woff2'}}},
      {method:'Network.loadingFinished',params:{requestId:'n',encodedDataLength:length}}]};
}
test('independent original start, response, ACK and terminal evidence',()=>{
  assert.equal(checkContentPairs(audit(),owner.campaignPage),1);
  for(const change of [p=>p.log.pop(),p=>p.log.reverse(),p=>p.log[1].params.type='XHR',
    p=>p.samplePauses[0].digest='different',p=>p.brokerDeliveries[0].ack=false,
    p=>p.log[1].params.response.fromDiskCache=true,p=>p.samplePauses.push(p.samplePauses[0]),
    p=>p.log[2].params.encodedDataLength=1,p=>p.log[1].params.response.status=500]){
    const p=audit();change(p);assert.throws(()=>checkContentPairs(p,owner.campaignPage));
  }
});

import {Scheduler} from '../runtime/scheduler.mjs';
import {runInNewContext} from 'node:vm';
test('FIFO requires real main delivery and matching completed release before the sample',async()=>{
  let reads=0;const replies=[],errors=[];
  const fixtureOwner={...owner,campaignPage:closedFixturePage()};
  const scheduler=new Scheduler(fixtureOwner,async op=>{
    if(op.kind==='MAIN_HTML')return {responseCode:200,bytes:1,mime:'text/html',body:'YQ=='};
    reads++;return {responseCode:200,bytes:bytes.length,mime:'font/woff2',body:bytes.toString('base64')};
  },v=>replies.push(v),(...args)=>errors.push(args),'model');
  const sample=pair(fontURL);
  assert.throws(()=>scheduler.add(...sample),/NAVIGATION/);
  scheduler.add(...pair(documentURL,false));await Promise.all(scheduler.tasks);
  assert.equal(replies[0].handle,'dh');assert.throws(()=>scheduler.add(...sample),/NAVIGATION/);
  assert.throws(()=>scheduler.release('dh','wrong'),/PERMIT_STATE/);assert.equal(reads,0);
  scheduler.release('dh','d');scheduler.add(...sample);await Promise.all(scheduler.tasks);
  assert.equal(replies[1].bytes,bytes.length);scheduler.release('nh','n');
  assert.equal(scheduler.receipt().ops,2);assert.equal(reads,1);assert.deepEqual(errors,[]);scheduler.stop();
});
test('post-trace preview observer rejects missing, duplicate, busy, failed and unrendered images',()=>{
  const expression=readFileSync(new URL('preview.js',import.meta.url),'utf8');
  const uri='data:image/svg+xml;charset=utf-8,fixture';
  for(const v of ['present','busy','error','missing','duplicate','other','srcset','incomplete','zero','hidden','detached']){
    const image={isConnected:v!=='detached',complete:v!=='incomplete',naturalWidth:v==='zero'?0:12,naturalHeight:9,
      currentSrc:v==='other'?'data:,':uri,getAttribute:()=>v==='srcset'?'other':uri,
      checkVisibility:()=>v!=='hidden',getBoundingClientRect:()=>({width:12,height:9})};
    const view={getAttribute:()=>v==='busy'?'true':'false',querySelector:()=>v==='error'?{}:null,
      querySelectorAll:()=>v==='duplicate'?[image,image]:[image]};
    assert.equal(runInNewContext(expression,{document:{querySelectorAll:()=>v==='missing'?[]:[view]}}),v==='present');
  }
});

test('fixture bytes are confined to the private memory transport and its auditor',async()=>{
  const fixture=closedFixturePage(),stage=selectPage(205);
  assert.equal(fixture.url,stage.url);
  const r={responseCode:200,bytes:bytes.length,body:bytes.toString('base64'),mime:'font/woff2'};
  verifyBytes(r,fixture);
  for(const other of [stage,undefined,{...fixture,closed:true}])assert.throws(()=>verifyBytes(r,other),/BYTES/);
  const invalid=Buffer.from(bytes);invalid[45]^=1;
  assert.throws(()=>verifyBytes({...r,body:invalid.toString('base64')},fixture),/BYTES/);
  const ops=new Operations({...owner,campaignPage:fixture},async()=>r);
  ops.documentOK=true;await ops.run(...pair(fontURL));
  const [a,b]=pair(fontURL);a.params.requestId=b.params.networkId='second';b.params.requestId='h2';
  await assert.rejects(ops.run(a,b),/REPLAY/);
  let sends=0;
  await assert.rejects(readResponse({},new AbortController().signal,()=>{},
    {page:fixture,request:()=>{sends++}}),/SCOPE/);assert.equal(sends,0);
  const p=audit(),pin=samplePin(fixture);
  assert.throws(()=>checkContentPairs(p,fixture));
  p.operations[0].bytes=p.log[2].params.encodedDataLength=pin.length;
  p.samplePauses[0].digest=pin.digest;
  assert.equal(checkContentPairs(p,fixture),1);
  assert.throws(()=>checkContentPairs(p,stage));
});
