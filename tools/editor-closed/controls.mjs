import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {fixture,cases} from './fixture.mjs';
import {analyze,deps} from './paint.mjs';
import {selectPage} from '../sitemap-series/target.mjs';
const require=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const jpeg=require('jpeg-js');
await deps();
function frame(w,ink){
  const h=Math.round(w*823/412),data=Buffer.alloc(w*h*4,255);
  if(ink)for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const cx=x*412/w-44,cy=y*823/h-332;
    if(cx>=0&&cx<96&&cy>=0&&cy<72&&cx%24<12)data.fill(0,4*(w*y+x),4*(w*y+x)+3);
  }
  return jpeg.encode({width:w,height:h,data},85).data.toString('base64');
}
function input(w){
  const image=frame(w,true),owner={frame:'f',loader:'l'},s=selectPage(49);
  return {...owner,trace:{traceEvents:[
    {name:'navigationStart',ts:1,args:{frame:'f',data:{navigationId:'l',documentLoaderURL:s.url}}},
    {name:'firstContentfulPaint',ts:2,args:{frame:'f'}},
    {name:'largestContentfulPaint::Candidate',ts:3,args:{frame:'f',data:{navigationId:'l',size:100}}},
    ...[4,5].map(ts=>({name:'Screenshot',pid:1,tid:2,id:ts,cat:'disabled-by-default-devtools.screenshot',ts,args:{snapshot:image}}))]}};
}
for(const w of [160,206,320,412])test('final and predecessor '+w,()=>{
  const p=input(w);p.base=analyze(p,'reference');
  assert.equal(analyze(p,'paint').match,true);
  p.trace.traceEvents[4].args.snapshot=frame(w,false);
  assert.equal(analyze(p,'late').match,false);
  p.trace.traceEvents[3].args.snapshot=p.trace.traceEvents[4].args.snapshot;
  assert.throws(()=>analyze(p,'late'),/EARLY/);
});
test('bounded faults on actual analyzer subprocess',()=>{
  for(const [label,mutate] of [
    [41,e=>e.shift()],[42,e=>e[1].args.frame='bad'],[43,e=>e[2].args.data.size=0],
    [44,e=>e[4].tid=3],[45,e=>e.push({name:'Layout',ts:6,args:{frame:'f'}})],
    [46,e=>e[4].args.snapshot='?'],[47,e=>e[4].args.snapshot='eA==']]){
    const p=input(206);mutate(p.trace.traceEvents);
    const r=spawnSync(process.execPath,[fileURLToPath(new URL('./paint.mjs',import.meta.url)),'reference'],
      {cwd:'/',input:JSON.stringify(p),env:{PATH:'/usr/bin:/bin',LANG:'C'}});
    assert.equal(r.status,label);assert.equal(r.stdout.length+r.stderr.length,0);
  }
});
test('authored physical cases have a finite surface',()=>{
  for(const c of cases){const {html,script}=fixture(c);
    assert.doesNotThrow(()=>new Function(script));
    assert(!/fetch\(|XMLHttpRequest|\.click\(|localStorage|https?:/.test(html+script));
    assert.equal(html.match(/src="[^"]*"/g).join(''),'src="/_nuxt/fixture.js"');
  }
  assert.throws(()=>fixture('stage'));
});
