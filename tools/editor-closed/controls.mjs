import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {spawnSync} from 'node:child_process';
import {fileURLToPath,pathToFileURL} from 'node:url';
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
    {name:'navigationStart',ts:101,cat:'blink.user_timing',ph:'R',pid:1,tid:2,args:{frame:'f',data:{navigationId:'l',documentLoaderURL:s.url}}},
    {name:'firstContentfulPaint',ts:102,cat:'loading',ph:'R',pid:1,tid:2,args:{frame:'f'}},
    {name:'largestContentfulPaint::Candidate',ts:103,cat:'loading',ph:'R',pid:1,tid:2,args:{frame:'f',data:{navigationId:'l',size:100}}},
    ...[104,105].map(ts=>({name:'Screenshot',pid:1,tid:2,id:ts,cat:'disabled-by-default-devtools.screenshot',ts,args:{snapshot:image}})),
    {name:'thread_name',cat:'__metadata',ph:'M',ts:0,pid:1,tid:2,args:{name:'CrRendererMain'}},
    {name:'TracingStartedInBrowser',cat:'devtools.timeline',ph:'I',ts:1,pid:3,tid:4,
      args:{data:{frames:[{frame:'f',url:'about:blank',processId:1}]}}}]}};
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
    [54,e=>e.shift()],[55,e=>e.push(e[0])],[56,e=>e[0].args.frame='bad'],
    [57,e=>e[0].args.data.navigationId='bad'],[58,e=>e.push({...e[0],ts:106,args:{frame:'f'}})],[42,e=>e[1].args.frame='bad'],[43,e=>e[2].args.data.size=0],
    [44,e=>e[4].tid=3],[45,e=>e.push({name:'Layout',cat:'devtools.timeline',ts:106,args:{frame:'f'}})],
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

test('document count precedes both identity checks; no plausible duplicate may win',()=>{
  for(const [label,change] of [
    ['NAV_MISSING',e=>{e[0].args.data.documentLoaderURL+='?other';}],
    ['NAV_FRAME',e=>{e[0].args.frame='other';}],
    ['NAV_LOADER',e=>{e[0].args.data.navigationId='stale';}],
    ['NAV_DUPLICATE',e=>e.push(structuredClone(e[0]))],
    ['NAV_DUPLICATE',e=>e.push({...e[0],args:{...e[0].args,frame:'other'}})],
    ['TRACE_FCP',e=>{e[1].args.data={navigationId:'stale'};}],
    ['TRACE_LCP',e=>{e[2].args.data.navigationId='stale';}],
    ['TRACE_LCP',e=>e.push({...e[2],ts:104,name:'largestContentfulPaint::Invalidate'})],
    ['LH_PROCESS',e=>{e.pop();}],
    ['LH_FCP',e=>e.push({...e[1],ts:101.5,args:{data:{frame:'f'}}})],
  ]){
    const p=input(206);change(p.trace.traceEvents);
    assert.throws(()=>analyze(p,'reference'),{message:label});
  }
});

test('sealed filmstrip with two same-frame documents has only one eligible final stream',async()=>{
  const p=input(206),e=p.trace.traceEvents;
  const [nav,fcp,lcp,shot,last]=e;
  const prior={...nav,ts:10,args:{frame:'f',data:{documentLoaderURL:'about:blank',navigationId:'old'}}};
  // The current Chrome screenshot format uses source_id. The legacy id format is covered above.
  for(const e of [shot,last]){
    delete e.id;
    e.args.source_id=7;
  }
  const oldShot={...shot,ts:40,tid:9,args:{...shot.args,source_id:8}};
  // Deliberately append the earlier records out of timestamp order.
  e.push(prior,{...fcp,ts:20},{...lcp,ts:30,args:{frame:'f',data:{navigationId:'old',size:999}}},oldShot);
  const pinned=name=>import(pathToFileURL(require.resolve('lighthouse/core/computed/'+name+'.js')));
  const {ProcessedTrace}=await pinned('processed-trace');
  const {ProcessedNavigation}=await pinned('processed-navigation');
  const {Screenshots}=await pinned('screenshots');
  const context={computedCache:new Map()};
  const trace=await ProcessedTrace.request(p.trace,context);
  const metrics=await ProcessedNavigation.request(trace,context);
  assert.equal(trace.timeOriginEvt,nav);
  assert.equal(metrics.firstContentfulPaintEvt,fcp);
  assert.equal(metrics.largestContentfulPaintEvt,lcp);
  const movie=await Screenshots.request(p.trace,context);
  assert.deepEqual(movie.map(s=>s.timestamp).sort((a,b)=>a-b),[40,104,105]);
  p.base=analyze(p,'reference');
  assert.equal(analyze(p,'paint').match,true);
  for(const ts of [nav.ts,shot.ts+0.5,last.ts+1]){
    e.push({...prior,ts});
    assert.throws(()=>analyze(p,'paint'),{message:'NAV_BOUNDARY'});
    e.pop();
  }
  e.push({cat:'devtools.timeline',name:'FrameCommittedInBrowser',ts:last.ts,
    args:{data:{frame:'f',url:'about:blank'}}});
  assert.throws(()=>analyze(p,'paint'),{message:'NAV_BOUNDARY'});
  e.pop();
  shot.args={...shot.args,snapshot:frame(206,false)};
  last.args=shot.args;
  assert.equal(analyze(p,'paint').match,false);
  // A good previous document cannot supply the required earlier painted frame.
  assert.throws(()=>analyze(p,'late'),{message:'EARLY'});
  e.splice(3,2);
  assert.throws(()=>analyze(p,'paint'),{message:'FRAME_STREAM'});
});
