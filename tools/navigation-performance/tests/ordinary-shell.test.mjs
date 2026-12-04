// Local-only DOM control. Resolve an already installed jsdom; never install or load a page.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import test from 'node:test';
import {addShell,shellCases} from '../ordinary-shell.mjs';
import {fixture,specFor,readOrdinary,verifyOrdinary} from '../ordinary-document.mjs';
import {checkPaint} from '../profile.mjs';
import {matchDocument} from '../witness.mjs';
import {verifySource} from '../source.mjs';
import {documentFor,selectPage} from '../../sitemap-series/target.mjs';

const {JSDOM}=createRequire(process.env.PB_LOCAL_DOM_PACKAGE)('jsdom');
const jpeg=createRequire(new URL('../../lighthouse-once/package.json',import.meta.url))('jpeg-js');
const spec=specFor(selectPage(197),documentFor);
function build(mode){
  const content=addShell(fixture(spec),mode);
  const dom=new JSDOM(content.html,{url:spec.url,runScripts:'outside-only'});
  dom.window.eval(content.script);
  return dom;
}
test('actual parsed source and DOM for the five exact routes and requested errors',()=>{
  for(const i of [197,200,198,202,203]){
    const route=specFor(selectPage(i),documentFor);
    const module={url:new URL('/_nuxt/fixture.js',route.url).href,type:'Script',method:'GET',mime:'text/javascript',bytes:32};
    for(const mode of ['visible','footer','error','input','wrong']){
      const {html}=fixture(route,mode);
      const dom=new JSDOM(html,{url:route.url});try{
        const domRead=()=>matchDocument(dom.window.document,route);
        const sourceRead=()=>verifySource(Buffer.from(html),route,[module]);
        if(['visible','footer'].includes(mode)){
          assert.equal(domRead().results.length,route.initial.length);sourceRead();
          assert.throws(()=>verifySource(Buffer.from(html),route,[]),/NAV_SOURCE/);
        }else{
          if(mode==='error'){
            let reached=false;
            const r=readOrdinary(dom.window,route,()=>{reached=true;},()=>{});
            assert.deepEqual(r,{state:'REJECT'});assert.equal(reached,false);
          }else assert.throws(domRead,/NAV_DOCUMENT/);
          assert.throws(sourceRead,/NAV_SOURCE/);
        }
      }finally{dom.window.close();}
    }
  }
});
test('seven authored shell modules execute; closed root preserves observable light tree',()=>{
  const project=dom=>{
    const d=dom.window.document, shell=d.querySelector('[aria-live]'),wrapper=shell.firstElementChild;
    return [d.documentElement.dataset.pbClosed,shell.outerHTML,wrapper.shadowRoot,
      [...d.querySelectorAll('*')].map(e=>e.localName),matchDocument(d,spec).results.length];
  };
  const base=build('shellIdle');
  try{
    for(const name of shellCases){
      const dom=build(name);try{
        const facts=project(dom);
        assert.equal(facts[0],'ready');
        if(name==='shellClosedShadow')assert.deepEqual(facts,project(base));
      }finally{dom.window.close();}
    }
  }finally{base.window.close();}
});
test('sealed JPEG evidence alone accepts both a sound control and a partially covered control',()=>{
  const boxes=[[10,10,150,38],[32,70,150,94],[30,170,100,190],[30,200,120,218]];
  const reading={state:'READ',view:{state:'READ',marker:spec.marker,functional:'NOT_VERIFIED_LIVE',crops:boxes},field:[45,112,175,145]};
  const w=206,h=412,p=Buffer.alloc(w*h*4,255);
  for(const [l,t,r,b] of boxes)for(let y=t/2;y<b/2;y++)for(let x=l/2;x<r/2;x++)
    if((x%6)<3)p.fill(24,4*(y*w+x),4*(y*w+x)+3);
  function audit(){
    const snapshot=jpeg.encode({width:w,height:h,data:p},85).data.toString('base64');
    verifyOrdinary({traceEvents:[
      {name:'navigationStart',ts:1,args:{frame:'f',data:{documentLoaderURL:spec.url,navigationId:'l'}}},
      {name:'firstContentfulPaint',ts:2,args:{frame:'f'}},
      {name:'Screenshot',ts:3,pid:1,tid:2,cat:'disabled-by-default-devtools.screenshot',args:{source_id:1,snapshot}}
    ]},'f','l',spec,reading,checkPaint);
    return snapshot;
  }
  const before=audit(),k=4*(10*w+10);
  assert.equal(p[k],255);p.fill(0,k,k+3);assert.notEqual(audit(),before);
  p.fill(255);assert.throws(audit,/NAV_CONTRAST/);
});
