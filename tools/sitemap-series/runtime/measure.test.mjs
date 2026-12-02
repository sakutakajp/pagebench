import assert from 'node:assert/strict';
import test from 'node:test';
import {EventEmitter} from 'node:events';
import {Readable} from 'node:stream';
import {createHash} from 'node:crypto';
import {selectPage,documentFor,redirectInfo} from '../target.mjs';
import {verifyPair} from './operations.mjs';
import {readResponse} from './https.mjs';
import {Scheduler} from './scheduler.mjs';
import {joined} from './joined.mjs';
import {audit,profile,settingsDigest} from './audit.mjs';
import {verifyPresentation} from '../presentation.mjs';
const page=selectPage(1), url=page.url, root=selectPage(0),home=selectPage(3);
const heading='Spin Wheel - Random Picker Roulette',bytes=Buffer.from('<!doctype html><html lang="en"><head></head><body><h1>'+heading+'</h1></body></html>');
const owner={campaignPage:page,session:'session',loader:'load',frame:'frame',witness:'OTHER_FETCH'};
const delay=()=>new Promise(r=>setTimeout(r,5));
function pair(target=url,kind='Document',id='doc',doc=url,method='GET') {
 const request={url:target,method,headers:{}};
 const start={sessionId:owner.session,params:{requestId:id,frameId:owner.frame,loaderId:owner.loader,documentURL:doc,type:kind,request:structuredClone(request)}};
 const pause={sessionId:owner.session,params:{networkId:id,requestId:'h'+id,frameId:owner.frame,resourceType:kind,request:structuredClone(request)}};
 return [start,pause];
}
function response(status=200,location,body=bytes,mime='text/html') {
 return (o,cb)=>{
   assert.equal(o.hostname,'staging.hirameki.dev');assert.equal(o.method,'GET');
   const req=new EventEmitter();req.end=()=>{
     const res=Readable.from([body]);Object.assign(res,{statusCode:status,
       headersDistinct:{'content-type':[mime],...(location?{location:[location]}:{})},complete:true,trailers:{},rawHeaders:['content-type',mime]});
     cb(res);
   };req.destroy=()=>{};return req;
 };
}
const okOp=()=>verifyPair(...pair(),owner);
test('frozen article documents retain the existing content query and origin limits',()=>{
  for(const index of [166,170]){
    const page=selectPage(index), bound={...owner,campaignPage:page};
    assert.equal(verifyPair(...pair(page.url,'Document','doc',page.url),bound).kind,'MAIN_HTML');
    const path=new URL(page.url).pathname.replace(/\/$/,'');
    function query(params){
      const url=new URL('/api/_content/query/fixture.json',page.url);
      url.searchParams.set('_params',JSON.stringify(params));
      const [start,pause]=pair(url.href,'Fetch','q',page.url);
      pause.params.resourceType='XHR';
      return verifyPair(start,pause,bound);
    }
    assert.equal(query({first:true,where:[{_path:path}],sort:[{_stem:1,$numeric:true}]}).kind,'PUBLIC_ROUTE_METADATA');
    assert.throws(()=>query({where:[{category:'article',_partial:false}],sort:[{updated:-1}]}));
    assert.throws(()=>verifyPair(...pair('https://asset.hirameki.dev/badge.png','Image','i',page.url),bound));
    assert.throws(()=>verifyPair(...pair(home.url,'Document','d',page.url),bound));
  }
});
test('fixed document binding on both halves and independent pre-read',async()=>{
 for(const i of [3,1,51,42,205,0]) {
   const p=selectPage(i);const input=pair(p.url,'Document','id',p.url);assert.equal(verifyPair(...input,{...owner,campaignPage:p}).kind,'MAIN_HTML');
 }
 assert.throws(()=>documentFor({...page}),/CAMPAIGN_BINDING/);
 for(const change of [
  p=>p[0].params.documentURL=home.url,p=>p[0].params.request.url=home.url,
  p=>p[1].params.frameId='child',p=>p[1].sessionId='other',p=>p[1].params.networkId='foreign',
  p=>p[0].params.loaderId='other',p=>{for(const x of p)x.params.request.url=home.url},
  p=>{for(const x of p)x.params.request.url=url+'?x=1'},p=>{for(const x of p)x.params.request.method='POST'},
  p=>{for(const x of p)x.params.request.url=url.replace('staging.','')},
  p=>{for(const x of p)x.params.request.headers={Cookie:'inert'}},
  p=>{for(const x of p)x.params.request.url=url.replace('.dev/','.dev:443/')},
 ]){
   let reads=0;const q=new Scheduler(owner,()=>{reads++},()=>{},()=>{},profile.ua);
   const p=pair();change(p);assert.throws(()=>q.add(...p));assert.equal(reads,0);q.stop();
 }
 let sends=0,result;
 const q=new Scheduler(owner,(op,s,charge)=>{sends++;return readResponse(op,s,charge,{ua:profile.ua,page,request:response()})},
  r=>{result=r},()=>assert.fail('unexpected refusal'),profile.ua);
 q.add(...pair());await Promise.all([...q.tasks]);assert.equal(result.responseCode,200);q.release('hdoc','doc');
 assert.equal(sends,1);assert.equal(q.receipt().ops,1);q.stop();
});
test('root redirects never follow, keep relation and destination only',async()=>{
 for(const [loc,index,relation] of [['/ja/',3,'SAME_ORIGIN_MEMBER'],[root.url,0,'SELF'],
  ['https://hirameki.dev/ja/',null,'OFF_ORIGIN'],['/ja/?x=private',null,'OUTSIDE_EXACT_PLAN'],['//elsewhere.invalid',null,'UNPROVEN']]){
  let sends=0;const op=verifyPair(...pair(root.url,'Document','doc',root.url),{...owner,campaignPage:root});
  await assert.rejects(readResponse(op,new AbortController().signal,()=>{}, {ua:profile.ua,page:root,request:(...args)=>{sends++;return response(302,loc)(...args)}}),
   e=>e.message==='REDIRECT'&&e.redirect.destination===index&&e.redirect.relation===relation&&e.redirect.measured===false);
  assert.equal(sends,1);
 }
 await assert.rejects(readResponse(okOp(),new AbortController().signal,()=>{},{ua:profile.ua,page,request:response(500)}),/HTTP_STATUS/);
});
function sample(){
 const op=okOp();
 const seen={context:'context',page:'page',session:owner.session,loader:owner.loader,frame:owner.frame};
 return {frame:owner.frame,loader:owner.loader,selectedSession:owner.session,campaignOwner:seen,rumWire:null,
  log:[{method:'Network.requestWillBeSent',params:pair()[0].params},
       {method:'Network.responseReceived',params:{frameId:owner.frame,loaderId:owner.loader,requestId:'doc',type:'Document',response:{url,status:200,mimeType:'text/html'}}},
       {method:'Network.loadingFinished',params:{requestId:'doc',encodedDataLength:bytes.length}}],
  witness:'OTHER_FETCH',pairedPrefetchViews:0,stylePauses:[],styleDocument:null,contentPauses:[],localEvidence:[],documentForLocal:null,
  brokerDeliveries:[{id:'doc',handle:'hdoc',reply:true,ack:true,response:true,terminal:true,disposed:true,documentBodyDigest:createHash('sha256').update(bytes).digest('hex')}],
  operations:[{...op,pauseType:'Document',pauseMarked:false,mime:'text/html',bytes:bytes.length}],originalHTML:bytes.toString('base64'),
  existingDocument:{state:'READ',fontsSettled:true,text:heading,lang:'en',documentURL:url},headingGlyphs:[{glyphCount:32,isCustomFont:false,postScriptName:'Fixture'}]};
}
test('independent original log, SSR, locale and visible heading; no synthetic score',async()=>{
 const p=sample();const marks=joined(p,page);assert.equal(marks.rum_refused,0);assert.equal(marks.observed_starts,1);assert.equal(verifyPresentation(p,page).locale,'en');
 for(const change of [p=>p.existingDocument.lang='ja',p=>p.existingDocument.fontsSettled=false,p=>p.existingDocument.text='error',p=>p.existingDocument.documentURL=home.url,
    p=>p.brokerDeliveries[0].ack=false,p=>p.headingGlyphs=[],p=>p.originalHTML=Buffer.from('wrong').toString('base64')]){
   const q=sample();change(q);assert.throws(()=>verifyPresentation(q,page));
 }
 for(const change of [p=>p.log.pop(),p=>p.log[0].params.documentURL=home.url,p=>p.log[1].params.response.status=500,
   p=>p.log[0].params.request.method='POST',p=>p.rumWire={events:[]},p=>p.log.push({method:'Network.loadingFailed',params:{requestId:'unknown'}})]){
  const q=sample();change(q);assert.throws(()=>joined(q,page));
 }
 await assert.rejects(audit({...p,browserProof:{profile:'STAGING_BROKERED_MOBILE_SITEMAP_STABLE_107_V2',binary:'bc039eee5ef2b9e0314c9c3b04732d3aa8aef033869601542dceb96af71c87f5',product:'Chrome/158.0.8127.107'},hostUA:'Chrome/158.0',hostDPR:1,fetchTime:'2026-12-01T00:00:00Z',trace:{traceEvents:[]}},page),/TRACE_BIND/);
 assert.equal(settingsDigest,'e4a216ffab10c3f9bbb8202197b5586edf92523c7ab7ef27d7b92cf7be7d8d84');
});
test('selected non-Japanese page retains natural JS prefetch and refuses unlisted subresource before transport',async()=>{
 let sends=0;
 const q=new Scheduler(owner,async(op,s,charge)=>{
    sends++;const body=op.kind==='MAIN_HTML'?bytes:Buffer.from('void 0;');
    charge(body.length);return {mime:op.kind==='MAIN_HTML'?'text/html':'text/javascript',bytes:body.length,body:body.toString('base64'),responseCode:200,responseHeaders:[]};
 },()=>{},e=>assert.fail(e),profile.ua);
 q.add(...pair());await Promise.all([...q.tasks]);q.release('hdoc','doc');
 const [start,pause]=pair('https://staging.hirameki.dev/_nuxt/test.js','Other','pf');
 pause.params.resourceType='Fetch';pause.params.request.headers={'sec-purpose':'prefetch'};
 q.add(start,pause);await Promise.all([...q.tasks]);q.release('hpf','pf');
 assert.equal(q.receipt().ops,2);assert.equal(sends,2);
 for(const target of ['https://hirameki.dev/_nuxt/test.js','https://unknown.invalid/static.js','https://staging.hirameki.dev/api/admin']){
   assert.throws(()=>q.add(...pair(target,'Script','blocked')));assert.equal(sends,2);
 }
 q.stop();
});

test('the calculator report needs the mounted result for its own exact document',()=>{
  for (const [index,title,calculator,foreign] of [
    [166,'割引計算ツール','DISCOUNT_1000_AT_0','PERCENTAGE_1000_AT_0'],
    [170,'パーセント計算ツール','PERCENTAGE_1000_AT_0','DISCOUNT_1000_AT_0'],
  ]) {
    const page=selectPage(index), p=sample();
    const html=Buffer.from('<!doctype html><html lang="ja"><h1>'+title+'</h1>');
    Object.assign(p.operations[0],{url:page.url,bytes:html.length});
    p.log[0].params.request.url=page.url;
    p.originalHTML=html.toString('base64');
    p.brokerDeliveries[0].documentBodyDigest=createHash('sha256').update(html).digest('hex');
    Object.assign(p.existingDocument,{text:title,lang:'ja',documentURL:page.url,calculator});
    assert.equal(verifyPresentation(p,page).calculator,calculator);
    for(const invalid of [undefined,'',foreign]){
      p.existingDocument.calculator=invalid;
      assert.throws(()=>verifyPresentation(p,page),/RENDER_WITNESS/);
    }
  }
});

test('math leases stop unknown assets and queries before the reader, with independent document evidence',async()=>{
 for (const ix of [166,170]){
  const page=selectPage(ix), bound={...owner,campaignPage:page};
  const known='https://image.hirameki.dev/synthetic.webp', unknown=known.replace('synthetic','unlisted');
  const html=Buffer.from('<!doctype html><img src="'+known+'"><template><img src="'+unknown+'"></template>');
  let reads=0;
  const q=new Scheduler(bound,async(op,s,charge)=>{
    reads++;
    const doc=op.kind==='MAIN_HTML',body=doc?html:Buffer.from('offline');
    charge(body.length);return {mime:doc?'text/html':'image/webp',bytes:body.length,body:body.toString('base64'),responseCode:200,responseHeaders:[]};
  },()=>{},e=>assert.fail(e),profile.ua);
  const resource=(url,type='Image',id='r')=>pair(url,type,id,page.url);
  assert.throws(()=>q.add(...resource(known)),/SCOPE/);
  q.add(...resource(page.url,'Document','doc'));await Promise.all([...q.tasks]);q.release('hdoc','doc');
  for (const [path,type] of [['/uncatalogued/module.js','Script'],['/_nuxt/unknown.xyz','Script'],
    ['/_nuxt/file.js?unreviewed=1','Script'],[unknown,'Image'],[known,'Script'],
    ['/api/_content/query/fixture.json?_params=%7B%22category%22%3A%22math%22%7D','Fetch']]) {
    assert.throws(()=>q.add(...resource(new URL(path,page.url).href,type)));
  }
  assert.equal(reads,1);
  q.add(...resource(known));await Promise.all([...q.tasks]);q.release('hr','r');
  assert.equal(reads,2);assert.equal(q.receipt().ops,2);
 }
});

test('owned image refusals expose only fixed gate and source classes before transport',async()=>{
  const {serve}=await import('./channel.mjs');
  const origin=new URL(home.url).origin;
  const logo=new URL('/ひらめき開発.webp',origin).pathname;
  const cases=[
    [170,logo,'NAVIGATION'],
    [166,logo,'NAVIGATION'],
    [170,logo,'SCOPE','BASE_SHEET','HEADER_LOGO',events=>{
      for(const event of events)event.params.request.headers.referer=origin+'/auth/demo.css';
    }],
    [170,'/unknown.webp','SCOPE','MATH_STATIC_PATH','UNLISTED'],
    [170,logo+'?v=1','SCOPE','MATH_STATIC_PATH','UNLISTED'],
    [170,'/profile.webp?private=value','SCOPE','BASE_IMAGE','UNLISTED'],
    [170,'/auth/private.png','SCOPE','BASE_IMAGE','UNLISTED'],
    [170,'/profile.webp','SCOPE','BASE_SHEET','PROFILE',events=>{
      for(const event of events)event.params.request.headers.referer=origin+'/auth/demo.css';
    }],
    [170,logo,'JS_LOADER',null,null,events=>{events[0].params.loaderId='foreign'}],
    [170,logo,'JS_URL',null,null,events=>{events[1].params.request.url=origin+'/other.webp'}],
    [170,logo,'CREDENTIAL',null,null,events=>{events[0].params.request.headers.cookie='fixture'}],
    [170,'https://example.invalid/private.png','ORIGIN'],
    [170,logo,'BODY',null,null,events=>{events[0].params.request.hasPostData=true}],
  ];
  for(const [index,path,reason,gate,source,mutate] of cases){
    const selected=selectPage(index);
    const events=pair(new URL(path,origin).href,'Image','r',selected.url);
    mutate?.(events);
    const bind={op:'bind',session:owner.session,frame:owner.frame,loader:owner.loader,witness:owner.witness};
    const input=[bind,{op:'pair',start:events[0],pause:events[1]}].map(v=>JSON.stringify(v));
    let reads=0,closed=0;
    const records=[], prior=process.exitCode;
    try{
      await serve(input,v=>records.push(v),{close(){closed++}},()=>{reads++},owner.witness,selected);
      assert.equal(process.exitCode,1);
    }finally{process.exitCode=prior}
    assert.equal(reads,0); assert.equal(closed,1); assert.equal(records.length,1);
    assert.equal(records[0].error,reason);
    assert.deepEqual(records[0].imageScope,gate?{gate,source}:undefined);
  }
});

const logoURL='https://staging.hirameki.dev/%E3%81%B2%E3%82%89%E3%82%81%E3%81%8D%E9%96%8B%E7%99%BA.webp';
// Generated 1x1 lossless WebP. No site bytes are needed for the offline reader.
const fixtureWebP=Buffer.from('UklGRhoAAABXRUJQVlA4TA4AAAAvAAAAAAcQEf0PRET/Aw==','base64');
const rejectedLogoCases=[
  [logoURL+'?v=1'],[logoURL+'?'],[logoURL+'#fragment'],
  [logoURL,'Image','HEAD'],[logoURL,'Image','POST'],[logoURL,'Stylesheet'],[logoURL,'Fetch'],
  [logoURL.replace('staging.','')],[logoURL.replace('https:','http:')],[logoURL.replace('.dev/','.dev:443/')],
  [logoURL.replace('%8D','%8d')],[logoURL.replace('.webp','%2Ewebp')],[logoURL.replace('%E3','%25E3')],
  [logoURL.replace('/%E3','/./%E3')],[decodeURI(logoURL)],
];

test('paired calculator logo uses one exact GET after document admission',async()=>{
  for(const index of [166,170]){
    const page=selectPage(index), bound={...owner,campaignPage:page}, reads=[];
    const queue=new Scheduler(bound,(op,signal,charge)=>{
      reads.push(op.url);
      const mime=op.type==='Document'?'text/html':'image/webp';
      return readResponse(op,signal,charge,{ua:profile.ua,page,request:response(200,undefined,op.type==='Document'?bytes:fixtureWebP,mime)});
    },()=>{},reason=>assert.fail(reason),profile.ua);
    queue.add(...pair(page.url,'Document','doc',page.url));
    await Promise.all([...queue.tasks]);queue.release('hdoc','doc');
    for(const [target,type='Image',method='GET'] of rejectedLogoCases){
      assert.throws(()=>queue.add(...pair(target,type,'img',page.url,method)));
    }
    for(const mutate of [
      ([s])=>s.params.loaderId='alien',([,p])=>p.sessionId='alien',([,p])=>p.params.frameId='alien',
      ([s])=>s.params.documentURL=home.url,([,p])=>p.params.resourceType='Fetch',
      ([s])=>s.params.request.hasPostData=true,([,p])=>p.params.request.headers.cookie='fixture',
    ]){
      const events=pair(logoURL,'Image','img',page.url);mutate(events);
      assert.throws(()=>queue.add(...events));
    }
    assert.deepEqual(reads,[page.url]);
    const events=pair(logoURL,'Image','img',page.url);
    assert.equal(verifyPair(...events,bound).kind,'STATIC');
    queue.add(...events);await Promise.all([...queue.tasks]);queue.release('himg','img');
    assert.deepEqual(reads,[page.url,logoURL]);assert.equal(queue.receipt().ops,2);
    queue.stop();
    const op=verifyPair(...events,bound);
    await assert.rejects(readResponse(op,new AbortController().signal,()=>assert.fail('unexpected body'),{
      ua:profile.ua,page,request:response(200,undefined,bytes,'text/html')
    }),/MIME/);
  }
});

test('calculator audit rechecks the original start, response and terminal for the logo',()=>{
  for(const [index,title,calculator] of [
    [166,'割引計算ツール','DISCOUNT_1000_AT_0'],[170,'パーセント計算ツール','PERCENTAGE_1000_AT_0'],
  ]){
    const page=selectPage(index), p=sample(), html=Buffer.from('<html lang="ja"><h1>'+title+'</h1>');
    Object.assign(p.operations[0],{url:page.url,bytes:html.length});
    p.log[0].params.request.url=p.log[0].params.documentURL=p.log[1].params.response.url=page.url;
    p.log[2].params.encodedDataLength=html.length;
    p.originalHTML=html.toString('base64');
    p.brokerDeliveries[0].documentBodyDigest=createHash('sha256').update(html).digest('hex');
    Object.assign(p.existingDocument,{text:title,lang:'ja',documentURL:page.url,calculator});
    const events=pair(logoURL,'Image','img',page.url);
    p.operations.push({...verifyPair(...events,{...owner,campaignPage:page}),pauseType:'Image',pauseMarked:false,mime:'image/webp',bytes:fixtureWebP.length});
    p.brokerDeliveries.push({id:'img',handle:'himg',reply:true,ack:true,response:true,terminal:true,disposed:true});
    p.log.push({method:'Network.requestWillBeSent',params:events[0].params},
      {method:'Network.responseReceived',params:{frameId:owner.frame,loaderId:owner.loader,requestId:'img',type:'Image',
        response:{url:logoURL,status:200,mimeType:'image/webp'}}},
      {method:'Network.loadingFinished',params:{requestId:'img',encodedDataLength:fixtureWebP.length}});
    function replay(value){joined(value,page);return verifyPresentation(value,page)}
    assert.equal(replay(p).calculator,calculator);
    for(const [url,type='Image',method='GET'] of rejectedLogoCases){
      const input=structuredClone(p);
      Object.assign(input.operations[1],{url,type,pauseType:type,method});
      Object.assign(input.log[3].params.request,{url,method});
      input.log[3].params.type=input.log[4].params.type=type;
      input.log[4].params.response.url=url;
      assert.throws(()=>replay(input));
    }
    for(const change of [x=>x.log[3].params.loaderId='alien',x=>x.log[3].params.request.url+='?',
      x=>x.log[3].params.frameId='alien',
      x=>x.brokerDeliveries[1].ack=false,x=>x.log.pop(),
      x=>x.log[4].params.response.mimeType=x.operations[1].mime='text/html']){
      const input=structuredClone(p);change(input);assert.throws(()=>replay(input));
    }
  }
});
