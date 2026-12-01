import test from 'node:test';
import assert from 'node:assert/strict';
import {EventEmitter} from 'node:events';
import {Readable} from 'node:stream';
import {readFileSync} from 'node:fs';
import {selectPage} from '../target.mjs';
import {logoURL,logoDeclared,fontURLs,policyTag,maxSheet,maxFont,DeliveredLogo,siteOrigin} from './logo-css.mjs';
import {Scheduler} from './scheduler.mjs';
import {verifyPair} from './operations.mjs';
import {verifyLogo} from './logo-audit.mjs';
import {readResponse} from './https.mjs';
import {PinnedAgent,firstPublic,peerOK} from './pinned-agent.mjs';
const page=selectPage(1),owner={campaignPage:page,session:'session',frame:'frame',loader:'loader'};
const font='https://fonts.gstatic.com/s/montserrat/v1/Synthetic.woff2';
const sheet=Buffer.from("/* latin */ @font-face {font-family:'Montserrat';font-style:normal;font-weight:800;font-display:swap;src:url("+font+") format('woff2');unicode-range:U+0000-00FF;}");
// A checked-in real WOFF2 exercises the byte envelope without contacting a font service.
// Its glyph family is unrelated to the separate simulated DOM record used by the audit test.
const bytes=readFileSync(new URL('../../font-ab-closed/assets/font.woff2',import.meta.url));
const link='<link rel="stylesheet" href="'+logoURL.replace('&','&amp;')+'">';
const html=Buffer.from('<!doctype html><html><head>'+link+'</head><body></body></html>');
function pair(url,type,id,scope=page){
  const request={url,method:'GET',headers:{Referer:page.url}};
  return [{sessionId:owner.session,params:{frameId:owner.frame,loaderId:owner.loader,documentURL:scope.url,
    type,requestId:id,request:structuredClone(request)}},{sessionId:owner.session,startSessionId:owner.session,
    params:{frameId:owner.frame,networkId:id,requestId:'h'+id,resourceType:type,request:structuredClone(request)}}];
}
function transport(body,type,status,opened,cors){
  return (options,cb)=>{
    opened.push(options);const req=new EventEmitter();req.destroy=()=>{};
    req.end=()=>{const res=Readable.from([body]);Object.assign(res,{complete:true,statusCode:status,trailers:{},
      headersDistinct:{'content-type':[type],...(cors?{'access-control-allow-origin':cors}:{})},rawHeaders:['Content-Type',type,...(cors?['Access-Control-Allow-Origin',cors[0]]:[])]});cb(res)};
    return req;
  };
}
test('exact delivered head declaration; no inert, ambiguous or aliased source',()=>{
  logoDeclared(html);
  for(const f of [link+link,link.replace('stylesheet','preload'),'<template>'+link+'</template>',
     '<base href="/">'+link,link.replace('Montserrat','Other'),link.replace('<link','<link disabled'),link.replace('https://','//'),link+link.replace('https://','//')]){
    assert.throws(()=>logoDeclared(Buffer.from('<head>'+f+'</head>')),/STYLE_DOCUMENT/);
  }
  assert.throws(()=>logoDeclared(Buffer.from('<body>'+link+'</body>')),/STYLE_DOCUMENT/);
});
test('replay actual broker FIFO path with injected HTTP only; only the exact font is read after CSS delivery and release',async()=>{
  const reads=[],replies=[],fail=[];
  const q=new Scheduler(owner,(op,signal,charge,parent,ticket)=>readResponse(op,signal,charge,{page,ticket,ua:'fixed',request:op.kind==='LOGO_FONT'?transport(bytes,'font/woff2',200,reads,['*']):op.kind==='MAIN_HTML'?
    transport(html,'text/html',200,reads):transport(sheet,'text/css',200,reads)}),r=>replies.push(r),e=>fail.push(e),'fixed');
  const doc=pair(page.url,'Document','doc'),css=pair(logoURL,'Stylesheet','css'),woff=pair(font,'Font','font');
  assert.throws(()=>q.add(...css),/STYLE_DOCUMENT/);
  q.add(...doc);await Promise.all([...q.tasks]);q.release('hdoc','doc');
  q.add(...css);await Promise.all([...q.tasks]);
  assert.deepEqual(fail,[]);assert.equal(reads.length,2);
  assert.equal(reads[1].hostname,'fonts.googleapis.com');assert.equal(reads[1].path,new URL(logoURL).pathname+new URL(logoURL).search);
  assert.deepEqual(reads[1].headers,{'user-agent':'fixed',accept:'text/css,*/*;q=0.1','accept-encoding':'identity'});
  assert.deepEqual(q.refusedFont(...woff),{match:'DECLARED_WOFF2',released:false});
  assert.throws(()=>q.add(...woff),/SCOPE/);assert.equal(reads.length,2);
  q.release('hcss','css');assert.deepEqual(q.refusedFont(...woff),{match:'DECLARED_WOFF2',released:true});
  assert.throws(()=>q.add(...pair(font.replace('Synthetic','Missing'),'Font','missing')),/SCOPE/);
  q.add(...woff);await Promise.all([...q.tasks]);assert.deepEqual(fail,[]);q.release('hfont','font');
  assert.equal(replies.at(-1).body,bytes.toString('base64'));assert.equal(reads.length,3);
  assert.deepEqual(reads[2].headers,{'user-agent':'fixed',accept:'*/*','accept-encoding':'identity'});
  assert.throws(()=>q.add(...pair(font,'Font','duplicate')),/REPLAY/);
  assert.equal(q.refusedFont(...pair(font.replace('Synthetic','Other'),'Font','next')).match,'NOT_DECLARED');
  woff[1].sessionId='foreign';assert.equal(q.refusedFont(...woff),undefined);
  assert.throws(()=>q.add(...pair(logoURL,'Stylesheet','twice')),/REPLAY/);
  assert.equal(q.receipt().ops,3);q.stop();
});
test('reject changed scope, identity, canonical spelling, marker, body and credentials before read',()=>{
  for(const change of [
    p=>p[0].sessionId='unknown',p=>p[1].params.frameId='child',p=>p[1].params.networkId='other',
    p=>p[0].params.loaderId='other',p=>p[0].params.documentURL=selectPage(3).url,p=>p[1].params.resourceType='Fetch',
    p=>p[1].params.redirectedRequestId='prev',p=>p[1].params.request.hasPostData=true,
    ...['POST','HEAD'].map(m=>p=>p.forEach(e=>e.params.request.method=m)),
    ...['Cookie','Authorization','Proxy-Authorization','Cookie2','sec-purpose'].map(h=>p=>p[1].params.request.headers[h]='test'),
    ...[':443/css2','/css2/','/other'].map(x=>p=>p.forEach(e=>e.params.request.url=logoURL.replace('/css2',x))),
    ...['#x','&extra=1','&display=swap'].map(x=>p=>p.forEach(e=>e.params.request.url+=x)),
    p=>p.forEach(e=>e.params.request.url=logoURL.replace('800','700')),p=>p.forEach(e=>e.params.request.url=logoURL.replace('Montserrat','%4Dontserrat'))
  ]){
    const p=pair(logoURL,'Stylesheet','1');change(p);
    assert.throws(()=>verifyPair(...p,owner));
  }
  const other=selectPage(3);
  assert.throws(()=>verifyPair(...pair(logoURL,'Stylesheet','1',other),{...owner,campaignPage:other}),/ORIGIN/);
});
test('on the exact operation refuse redirects, wrong MIME, over-budget and forged transport',async()=>{
  const op=verifyPair(...pair(logoURL,'Stylesheet','1'),owner);
  for(const [body,mime,status,label] of [[sheet,'text/css',302,/REDIRECT/],[sheet,'text/html',200,/MIME/],[Buffer.alloc(maxSheet+1),'text/css',200,/BYTES/]]){
    const reads=[];await assert.rejects(readResponse(op,new AbortController().signal,()=>{},{ua:'fixed',page,request:transport(body,mime,status,reads)}),label);
    assert.equal(reads.length,1);
  }
  for(const forged of [{...op,url:logoURL+'&x=1'},{...op,kind:'STATIC'},{...op,url:font}]){
    await assert.rejects(readResponse(forged,new AbortController().signal,()=>{},{ua:'fixed',page,request:()=>assert.fail()}),/SCOPE/);
  }
});
test('socket preflight forbids other page and font host, and refuses mixed DNS, invalid peer',async()=>{
  let dns=0,tls=0;
  for(const [p,host,why] of [[selectPage(3),'fonts.googleapis.com','CONNECT'],[page,'fonts.gstatic.com','CONNECT'],[page,'fonts.googleapis.com','DNS']]){
    const a=new PinnedAgent({page:p,resolveName:async()=>{dns++;return [{family:4,address:'127.0.0.1'}]},openTLS:()=>{tls++;throw Error()}});
    await new Promise(ok=>a.createConnection({host,port:443},err=>{assert.equal(err.message,why);ok()}));await a.close();
  }
  assert.equal(dns,1);assert.equal(tls,0);
  assert.throws(()=>firstPublic([{family:4,address:'1.1.1.1'},{family:4,address:'127.0.0.1'}]),/DNS/);
  assert.equal(peerOK({authorized:false},'fonts.googleapis.com','1.1.1.1',page),false);
});
test('private face diagnostics do not accept unrelated text, incomplete parse, or arbitrary CSS URLs',()=>{
  assert.deepEqual([...fontURLs(sheet)],[font]);
  for(const s of ['/* '+font+' */',sheet.toString().replace('800','700'),sheet.toString()+'a{}',
    sheet.toString().replace('/montserrat/','/other/'),sheet.toString().replace('Synthetic.woff2','Synthetic.woff2?x')]){
    assert.equal(fontURLs(Buffer.from(s)),null);
  }
});
test('independent audit requires original correlated pause, full disposition and real custom logo glyphs',()=>{
  const [start,pause]=pair(logoURL,'Stylesheet','css');
  const p={campaignOwner:owner,selectedSession:owner.session,frame:owner.frame,loader:owner.loader,originalHTML:html.toString('base64'),logoPause:pause,
    logoGlyphs:[{isCustomFont:true,glyphCount:12,familyName:'Montserrat'}],
    operations:[{network:'css',url:logoURL,type:'Stylesheet',pauseType:'Stylesheet',mime:'text/css',bytes:sheet.length,method:'GET'}],
    brokerDeliveries:[{id:'css',handle:'hcss',ack:true,terminal:true,response:true,reply:true,disposed:true}],
    log:[{method:'Network.requestWillBeSent',params:start.params},{method:'Network.responseReceived',params:{requestId:'css',frameId:owner.frame,loaderId:owner.loader,
      type:'Stylesheet',response:{url:logoURL,status:200,mimeType:'text/css'}}},{method:'Network.loadingFinished',params:{requestId:'css',encodedDataLength:sheet.length}}]};
  const [fs,fp]=pair(font,'Font','font');
  Object.assign(p,{sheetBody:sheet.toString('base64'),fontBody:bytes.toString('base64'),fontPause:fp});
  p.operations.push({network:'font',url:font,type:'Font',pauseType:'Font',mime:'font/woff2',bytes:bytes.length,method:'GET'});
  p.brokerDeliveries.push({...p.brokerDeliveries[0],id:'font',handle:'hfont'});
  p.log.push({method:'Network.requestWillBeSent',params:fs.params},{method:'Network.responseReceived',params:{requestId:'font',
    frameId:owner.frame,loaderId:owner.loader,type:'Font',response:{url:font,status:200,mimeType:'font/woff2',headers:{'Access-Control-Allow-Origin':'*'}}}},
    {method:'Network.loadingFinished',params:{requestId:'font',encodedDataLength:bytes.length}});
  assert.equal(verifyLogo(p,page),policyTag);
  for(const alter of [v=>v.fontPause.sessionId='other',v=>v.log[4].params.response.headers={},
      v=>v.sheetBody=Buffer.from('other').toString('base64'),v=>v.fontBody=Buffer.alloc(bytes.length).toString('base64'),
      v=>v.brokerDeliveries[1].ack=false,v=>v.brokerDeliveries[1].terminal=false]){
    const copy=structuredClone(p);alter(copy);assert.throws(()=>verifyLogo(copy,page));
  }
  for(const mutate of [v=>v.logoPause.sessionId='foreign',v=>v.log.pop(),v=>v.brokerDeliveries[0].ack=false,
    v=>v.log[1].params.response.fromDiskCache=true,v=>v.log[2].params.encodedDataLength=0,v=>v.logoGlyphs[0].isCustomFont=false,v=>v.logoGlyphs[0].familyName='Fallback',v=>v.originalHTML='']){
    const broken=structuredClone(p);mutate(broken);assert.throws(()=>verifyLogo(broken,page));
  }
});
test('frozen component Git blob contains the one exact stylesheet declaration',async()=>{
  const {readFileSync}=await import('node:fs'),{createHash}=await import('node:crypto');
  const raw=readFileSync(new URL('../evidence/I18nLogoText.vue',import.meta.url));
  const oid=createHash('sha1').update('blob '+raw.length+'\0').update(raw).digest('hex');
  assert.equal(oid,'9d68fe99cdca00762e5e927ffb4902f04a5d408b');
  assert.deepEqual([...raw.toString('utf8').matchAll(/\{ rel: 'stylesheet', href: '([^']+)' \}/g)].map(m=>m[1]),[logoURL]);
});
test('Node HTTPS normal entry reaches the exact new host guard with injected DNS only',async()=>{
  let resolutions=0,opens=0;
  const agent=new PinnedAgent({page,resolveName:async h=>{assert.equal(h,'fonts.googleapis.com');resolutions++;return [{family:4,address:'127.0.0.1'}]},
    openTLS:()=>{opens++;throw Error('unexpected TLS')}});
  try{
    const op=verifyPair(...pair(logoURL,'Stylesheet','css'),owner);
    await assert.rejects(readResponse(op,new AbortController().signal,()=>{},{agent,page,ua:'fixed'}),/DNS/);
    assert.equal(resolutions,1);assert.equal(opens,0);
  }finally{await agent.close()}
});
test('controlled TLS socket facts require the expected IP, port and certificate for the CSS host',()=>{
  const host='fonts.googleapis.com',addr='1.1.1.1',socket={authorized:true,remoteFamily:'IPv4',remotePort:443,
    remoteAddress:addr,alpnProtocol:'http/1.1',getPeerCertificate:()=>({subjectaltname:'DNS:'+host})};
  assert.equal(peerOK(socket,host,addr,page),true);
  for(const changes of [{remoteAddress:'8.8.8.8'},{remotePort:444},{authorized:false},
    {getPeerCertificate:()=>({subjectaltname:'DNS:example.invalid'})}]){
    assert.equal(peerOK({...socket,...changes},host,addr,page),false);
  }
  assert.equal(peerOK(socket,host,addr,selectPage(3)),false);
});
test('broker channel returns bounded font evidence on the original refusal; only two source operations',async()=>{
  const {serve}=await import('./channel.mjs');
  const replies=[],reads=[];let closed=false;
  const doc=pair(page.url,'Document','doc'),css=pair(logoURL,'Stylesheet','css'),woff=pair(font.replace('montserrat','unapproved'),'Font','font');
  const packet=([start,pause])=>JSON.stringify({op:'pair',start,pause});
  async function* transcript(){
    yield JSON.stringify({op:'bind',frame:'frame',loader:'loader',session:'session',witness:'OTHER_FETCH'});
    for(const [input,id] of [[doc,'doc'],[css,'css']]){
      yield packet(input);
      await new Promise(done=>setImmediate(done));
      assert.equal(replies.at(-1)?.responseCode,200);
      yield JSON.stringify({op:'release',handle:'h'+id,network:id});
    }
    yield packet(woff);
  }
  const original=process.exitCode;
  try{
    await serve(transcript(),v=>replies.push(v),{close:async()=>{closed=true}},async(op,sig,charge)=>{
      reads.push(op.kind);const bytes=op.kind==='MAIN_HTML'?html:sheet;charge(bytes.length);
      return {responseCode:200,responseHeaders:[],mime:op.kind==='MAIN_HTML'?'text/html':'text/css',
        bytes:bytes.length,body:bytes.toString('base64')};
    },'OTHER_FETCH',page);
    const fault=replies.at(-1);
    assert.equal(fault.error,'ORIGIN');assert.equal(fault.handle,'hfont');
    assert.deepEqual(fault.refusedFont,{match:'NOT_DECLARED',released:true});
    assert.ok(!JSON.stringify(fault).includes(font));assert.deepEqual(reads,['MAIN_HTML','LOGO_CSS']);
    assert.ok(closed);assert.equal(process.exitCode,1);
  }finally{process.exitCode=original}
});

function delivered(release=true,extra={}){
  const state=new DeliveredLogo(page);
  const op=verifyPair(...pair(logoURL,'Stylesheet','css'),owner);
  state.received(op,{mime:'text/css',responseCode:200,bytes:sheet.length,body:sheet.toString('base64'),...extra});
  if(release)state.release(op.handle,op.network);
  return state;
}
test('one font capability: CORS, HTTPS and pass-through headers, limits and WOFF2 bytes',async()=>{
  const f=pair(font,'Font','file');
  for(const part of f){part.params.request.headers={Origin:siteOrigin,Referer:logoURL};}
  const op=verifyPair(...f,owner);
  const token=()=>delivered().ticket(op);
  async function get(body=bytes,mime='font/woff2',status=200,cors=['*'],ticket=token(),opened=[]){
    return readResponse(op,new AbortController().signal,()=>{},{page,ticket,ua:'fixed',request:transport(body,mime,status,opened,cors)});
  }
  const used=token(),sent=[];
  await get(bytes,'font/woff2',200,[siteOrigin],used,sent);
  assert.deepEqual(sent[0].headers,{'user-agent':'fixed',accept:'*/*','accept-encoding':'identity',origin:siteOrigin});
  await assert.rejects(get(bytes,'font/woff2',200,['*'],used),/SCOPE/);
  for(const [body,mime,status,cors,why] of [
    [bytes,'font/woff2',301,['*'],/REDIRECT/],[bytes,'text/css',200,['*'],/MIME/],
    [Buffer.alloc(bytes.length),'font/woff2',200,['*'],/MIME/],[Buffer.alloc(maxFont+1),'font/woff2',200,['*'],/BYTES/],
    [bytes,'font/woff2',200,null,/RESPONSE_HEADERS/],[bytes,'font/woff2',200,['*','*'],/RESPONSE_HEADERS/],
    [bytes,'font/woff2',200,['https://other.invalid'],/RESPONSE_HEADERS/]]){
    await assert.rejects(get(body,mime,status,cors),why);
  }
  for(const mutate of [v=>v[1].params.networkId='other',v=>v[0].params.loaderId='other',v=>v[1].sessionId='other',
    v=>v[1].params.frameId='other',v=>v[0].params.request.url+='?x',v=>v[0].params.request.method='POST',
    v=>v[1].params.request.headers.cookie='x',v=>v[0].params.request.headers.authorization='x']){
    const altered=structuredClone(f);mutate(altered);assert.throws(()=>verifyPair(...altered,owner));
  }
  for(const x of [font.replace('montserrat','other'),font.replace('.com/','.com:443/'),font+'?x',font+'#x',
       font.replace('https:','http:'),font.replace('.com/','.com./')]){
    assert.throws(()=>verifyPair(...pair(x,'Font','file'),owner));
  }
  assert.throws(()=>new DeliveredLogo(page).ticket(op),/SCOPE/);
  assert.throws(()=>delivered().ticket({...op,url:font.replace('Synthetic','Other')}),/SCOPE/);
  assert.throws(()=>delivered(false).ticket(op),/SCOPE/);
  assert.throws(()=>delivered(false).release('wrong','css'),/PERMIT_STATE/);
  for(const bad of [{mime:'text/plain'},{body:Buffer.from('x').toString('base64'),bytes:1},{responseCode:302}]){
    assert.throws(()=>delivered(false,bad),/STYLE_DOCUMENT/);
  }
});
test('real HTTPS client entry for the font stops at rejected DNS; closure and peer checks',async()=>{
  const op=verifyPair(...pair(font,'Font','file'),owner), host='fonts.gstatic.com', ip='1.1.1.1';
  let n=0,t=0;
  const agent=new PinnedAgent({page,resolveName:async h=>{n++;assert.equal(h,host);return [{family:4,address:'127.0.0.1'}]},
    openTLS:()=>{t++;throw Error('unexpected connection')}});
  try {
    await assert.rejects(readResponse(op,new AbortController().signal,()=>{},{page,agent,ua:'fixed',
      ticket:delivered().ticket(op)}),/DNS/);
    assert.equal(n,1);assert.equal(t,0);
    const s={authorized:true,remoteFamily:'IPv4',remotePort:443,remoteAddress:ip,getPeerCertificate:()=>({subjectaltname:'DNS:'+host})};
    assert.equal(peerOK(s,host,ip,page),true);assert.equal(peerOK({...s,remoteAddress:'127.0.0.1'},host,ip,page),false);
    assert.equal(peerOK({...s,authorized:false},host,ip,page),false);
  }finally{await agent.close()}
  assert.equal(agent.closed,true);assert.equal(agent.peers.size,0);
});

test('a failed agent shutdown cannot emit a clean broker receipt',async()=>{
  const {serve}=await import('./channel.mjs');
  const output=[],old=process.exitCode;
  async function* messages(){
    yield JSON.stringify({op:'bind',session:'s',frame:'f',loader:'l',witness:'OTHER_FETCH'});
    yield JSON.stringify({op:'close'});
  }
  try{
    await serve(messages(),r=>output.push(r),{close:async()=>{throw Error('CLEANUP')}},()=>assert.fail(),'OTHER_FETCH',page);
    assert.equal(process.exitCode,1);assert.equal(output.length,1);assert.equal(output[0].error,'CLEANUP');
    assert.equal(output.some(r=>r.closed),false);
  }finally{process.exitCode=old}
});
