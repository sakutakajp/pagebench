import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import test from 'node:test';
import * as api from './ordinary-document.mjs';
import {pureTests} from './ordinary-pure-test.mjs';
import {checkPaint} from './profile.mjs';
import {selectPage,documentFor} from '../sitemap-series/target.mjs';
const req=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const jpeg=req('jpeg-js');
test('finite route, input and field controls',()=>assert.equal(pureTests(api),150));
test('inherited final JPEG gate rejects blank and patterned late frames for every route',()=>{
  for(const index of api.order){
    const spec=api.specFor(selectPage(index),documentFor);
    const crops=[[25,18,180,44],[30,62,100,82],[30,170,130,194]];
    if(spec.initial.length===2||spec.method)crops.push([30,206,140,226]);
    const reading={state:'READ',field:[46,115,166,145],
      view:{state:'READ',marker:spec.marker,functional:'NOT_VERIFIED_LIVE',crops}};
    const w=206,h=412,rgba=Buffer.alloc(w*h*4,255);
    const encode=()=>jpeg.encode({width:w,height:h,data:rgba},85).data.toString('base64');
    const blank=encode();
    for(const [l,t,r,b] of crops)for(let y=Math.ceil(t*h/823);y<Math.floor(b*h/823);y++){
      for(let x=Math.ceil(l*w/412);x<Math.floor(r*w/412);x++){
        if((x+2*y)%8<3)rgba.fill(32,4*(w*y+x),4*(w*y+x)+3);
      }
    }
    const good=encode();
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const k=4*(w*y+x);rgba.fill((x+y)%8<4?30:230,k,k+3);
    }
    const cover=encode();
    const shot=(ts,snapshot)=>({ts,pid:1,tid:2,name:'Screenshot',
      cat:'disabled-by-default-devtools.screenshot',args:{source_id:1,snapshot}});
    const run=(last,loader='l')=>api.verifyOrdinary({traceEvents:[
      {name:'navigationStart',ts:1,args:{frame:'f',data:{documentLoaderURL:spec.url,navigationId:'l'}}},
      {name:'firstContentfulPaint',ts:2,args:{frame:'f'}},shot(3,good),shot(4,last)
    ]},'f',loader,spec,reading,checkPaint);
    run(good);assert.throws(()=>run(blank),/NAV_CONTRAST/);
    assert.throws(()=>run(cover),/FIELD_COVER/);assert.throws(()=>run(good,'other'),/NAV_PAINT/);
  }
});
