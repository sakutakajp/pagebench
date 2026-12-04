import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {selectPage} from '../../sitemap-series/target.mjs';
import {browser} from '../../signed-stable/profile.mjs';
import {fixture} from '../ordinary-document.mjs';
import {route} from '../ordinary-profile.mjs';
import {expression197,initial197,finalEvidence} from '../reading197.mjs';

const {JSDOM}=createRequire(process.env.PB_LOCAL_DOM_PACKAGE)('jsdom');
const page=selectPage(197),spec=route(page);
function read(mode,alter){
  const {html}=fixture(spec,mode);
  const dom=new JSDOM(html,{url:page.url});
  try{
    alter?.(dom.window.document);
    return initial197(dom.window,spec);
  }finally{dom.window.close();}
}
test('source-shaped initial state alone cannot certify a physical view',()=>{
  assert.deepEqual(read('visible'),{state:'REJECT'});
  assert.deepEqual(read('hidden'),{state:'REJECT'});
  assert.deepEqual(read('footer'),{state:'REJECT'});
  for(const mode of ['wrong','error','input'])assert.throws(()=>read(mode),/NAV_DOCUMENT/);
  assert.throws(()=>read('visible',d=>d.querySelector('main').remove()),/NAV_DOCUMENT/);
  assert.throws(()=>read('visible',d=>d.querySelector('main').classList.add('nuxt-error-page')),/NAV_DOCUMENT/);
  assert.throws(()=>expression197(selectPage(200)),/NAV_ROUTE/);
  const dom=new JSDOM(fixture(spec,'error').html,{url:spec.url,runScripts:'outside-only'});
  try {assert.equal(dom.window.eval(expression197(page)).state,'REJECT');} finally {dom.window.close();}
});
function execute(capture,index=197){
  const script=fileURLToPath(new URL('../audit_cli.mjs',import.meta.url));
  const child=spawnSync(process.execPath,[script,String(index)],{input:JSON.stringify(capture),cwd:'/',
    env:{PATH:'/usr/bin:/bin',LANG:'C'},encoding:'utf8',timeout:30000});
  assert.equal(child.status,1);
  const result=JSON.parse(child.stdout);
  assert.deepEqual(Object.keys(result),['fault']);
  return result.fault;
}
function capture(){
  const {html,script}=fixture(spec);const frame='f',loader='l',session='s';
  const operations=[],brokerDeliveries=[],log=[];
  const sha=b=>createHash('sha256').update(b).digest('hex');
  for(const [network,type,url,mime,text] of [
    ['doc','Document',spec.url,'text/html',html],
    ['module','Script',new URL('/_nuxt/fixture.js',spec.url).href,'text/javascript',script]
  ]){
    const bytes=Buffer.byteLength(text);
    operations.push({network,type,pauseType:type,pauseMarked:false,url,method:'GET',mime,bytes});
    brokerDeliveries.push({id:network,handle:'h'+network,reply:true,ack:true,terminal:true,response:true,disposed:true,
      ...(network==='doc'?{documentBodyDigest:sha(text)}:{})});
    const ids={frameId:frame,loaderId:loader,type,requestId:network};
    log.push({method:'Network.requestWillBeSent',params:{...ids,documentURL:spec.url,request:{url,method:'GET',headers:{}}}},
      {method:'Network.responseReceived',params:{...ids,response:{url,status:200,mimeType:mime}}},
      {method:'Network.loadingFinished',params:{requestId:network,encodedDataLength:bytes}});
  }
  return {operations,brokerDeliveries,log,frame,loader,selectedSession:session,campaignOwner:{frame,loader,session,page:'p',context:'c'},
    rumWire:null,localEvidence:[],documentForLocal:null,contentPauses:[],stylePauses:[],styleDocument:null,
    originalHTML:Buffer.from(html).toString('base64'),browserProof:{binary:browser.binary,profile:browser.series,product:browser.product},
    existingDocument:{documentURL:spec.url,lang:'ja',text:spec.heading,state:'READ',fontsSettled:true,pilot197:{state:'REJECT'}},
    headingGlyphs:[{glyphCount:8,isCustomFont:false,postScriptName:'Fixture'}],witness:'OTHER_FETCH',pairedPrefetchViews:0,
    trace:{traceEvents:[]},hostUA:browser.product,hostDPR:1.75,fetchTime:'2026-12-03T00:00:00Z'};
}
test('real private CLI reaches standard trace gate for normal unverified DOM; refuses incomplete evidence',()=>{
  assert.equal(execute(capture()),'TRACE_BIND');
  const badPage=capture();badPage.existingDocument.text='error';
  assert.equal(execute(badPage),'RENDER_WITNESS');
  const absent=capture();absent.operations.pop();assert.equal(execute(absent),'NAV_SOURCE');
  const ack=capture();ack.brokerDeliveries[0].ack=false;assert.equal(execute(ack),'TRACE_BIND');
  const status=capture();status.log[1].params.response.status=404;assert.equal(execute(status),'TRACE_BIND');
  assert.equal(execute(capture(),200),'NAV_ROUTE');
});

test('sealed final JPEG and owned DOM have independent, bounded verdicts',()=>{
  const jpeg=createRequire(new URL('../../lighthouse-once/package.json',import.meta.url))('jpeg-js');
  const width=206,height=412,rgba=Buffer.alloc(width*height*4,255);
  const encode=()=>jpeg.encode({width,height,data:rgba},85).data.toString('base64');
  const blank=encode();
  const crops=[[24,20,160,44],[32,68,120,88],[32,172,110,192],[32,208,120,228]];
  for(const [l,t,r,b] of crops){
    for(let y=t/2;y<b/2;y++)for(let x=l/2;x<r/2;x++){
      if((x+y)%8<4)rgba.fill(32,4*(y*width+x),4*(y*width+x)+3);
    }
  }
  const good=encode();
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    rgba.fill((x+y)%8<4?28:231,4*(y*width+x),4*(y*width+x)+3);
  }
  const pattern=encode();
  const owned={name:'navigationStart',ts:1,args:{frame:'f',data:{documentLoaderURL:spec.url,navigationId:'l'}}};
  const shot=(ts,snapshot)=>({name:'Screenshot',ts,pid:1,tid:2,
    cat:'disabled-by-default-devtools.screenshot',args:{source_id:1,snapshot}});
  const fcp={name:'firstContentfulPaint',ts:2,args:{frame:'f'}};
  const pilot197={state:'READ',field:[48,116,164,144],view:{state:'READ',marker:spec.marker,
    crops,functional:'NOT_VERIFIED_LIVE'}};
  const evaluate=(events,reading=pilot197)=>finalEvidence({frame:'f',loader:'l',trace:{traceEvents:events},
    existingDocument:{pilot197:reading}},spec);
  const early=[owned,fcp,shot(3,good)];
  assert.equal(evaluate([...early,shot(4,good)]),'DOM_AND_LAST_FRAME_CHECKS_PASSED');
  for(const image of [blank,pattern])assert.equal(evaluate([...early,shot(4,image)]),'LAST_FRAME_REJECTED');
  for(const events of [[owned,fcp], [...early,shot(4,'')], [...early,{name:'Paint',ts:5,args:{frame:'f'}}],
     [...early,{...owned,ts:4,args:{frame:'f',data:{navigationId:'other'}}},shot(5,good)]]) {
    assert.equal(evaluate(events),'FRAME_UNCONFIRMED');
  }
  assert.equal(evaluate(early,null),'DOM_UNCONFIRMED');
  assert.equal(evaluate(early,{state:'REJECT'}),'DOM_UNCONFIRMED');
});
