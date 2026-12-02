import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {content,cases} from './fixture.mjs';
import {selectPage} from '../sitemap-series/target.mjs';
import {verifySource} from './source.mjs';
import {route,checkPaint,expression} from './profile.mjs';
const spec=route(selectPage(196));
test('single permitted source, real cases and required script delivery',()=>{
  const ops=[{url:new URL('/_nuxt/fixture.js',spec.url).href,type:'Script',method:'GET',bytes:20,mime:'text/javascript'}];
  assert.equal(cases.length,7);
  for(const name of ['visible','inertCopy','obscured','unpainted']){
    verifySource(Buffer.from(content(name).html),spec,ops);
  }
  for(const name of ['nonempty','blank','error'])assert.throws(()=>verifySource(Buffer.from(content(name).html),spec,ops));
  assert.equal(content('visible').html,content('inertCopy').html);
  assert.match(content('inertCopy').script,/replaceWith\(t.cloneNode\(true\)\)/);
  assert.throws(()=>verifySource(Buffer.from(content('visible').html),spec,[]));
  assert.throws(()=>route(selectPage(197)));
  assert.doesNotMatch(expression(selectPage(196)),/\.dispatchEvent\(|\.click\(|\.focus\(|\.scrollTo\(|\.fillText\(|\.drawImage\(|\.value\s*=[^=]/);
});
test('only the original final owned compositor image can corroborate a crop',()=>{
  const jpeg=createRequire(new URL('../lighthouse-once/package.json',import.meta.url))('jpeg-js');
  const width=206,height=412,pixels=Buffer.alloc(4*width*height,255);
  const encode=()=>jpeg.encode({width,height,data:pixels},90).data.toString('base64');
  const blank=encode();
  for(let i=0;i<pixels.length;i+=8)pixels.fill(10,i,i+3);
  const shot=(ts,snapshot)=>({name:'Screenshot',ts,cat:'disabled-by-default-devtools.screenshot',pid:2,tid:3,args:{snapshot,source_id:15}});
  const events=[{name:'navigationStart',ts:1,args:{frame:'f',data:{navigationId:'l',documentLoaderURL:spec.url}}},
    {name:'firstContentfulPaint',ts:2,args:{frame:'f'}},shot(3,encode())];
  const view={state:'READ',functional:'NOT_VERIFIED_LIVE',marker:spec.marker,crops:Array.from({length:3},()=>[10,10,60,60])};
  const run=(ev=events,frame='f')=>checkPaint({traceEvents:ev},frame,'l',spec,view);
  const original=JSON.stringify(events);run();assert.equal(JSON.stringify(events),original);
  for(const extra of [shot(4,blank),{...shot(4,encode()),pid:44},{ts:4,name:'Paint',args:{frame:'f'}}]){
    assert.throws(()=>run([...events,extra]),/NAV_PAINT|NAV_CONTRAST/);
  }
  assert.throws(()=>run(events,'other'),/NAV_PAINT/);
});

test('all seven closed documents use the three source result-layout declarations',()=>{
  const rules='.flex{display:flex}.justify-end{justify-content:flex-end}.mt-4{margin-top:1rem}';
  for(const name of cases){
    const {html}=content(name);
    assert.equal(html.split(rules).length,2);
    if(name!=='blank')assert.match(html,/<div class="flex justify-end"><span class="mt-4 text-xl">/);
  }
});
