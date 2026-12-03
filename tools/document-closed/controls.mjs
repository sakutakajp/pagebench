import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {order,cases,fixture,route,readView} from './fixture.mjs';
import {proveFinal,corroborates,mutateLast} from './paint.mjs';
const req=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const jpeg=req('jpeg-js');
const parse=req('../quoted-source/vendor/parse5/lib/index.js').parse;
const boxes=[[17,24,126,32],[17,166,86,28],[17,79,180,66],[18,223,140,25]];
function art(width){
  const height=Math.round(width*823/412), data=Buffer.alloc(width*height*4,255);
  for(const [left,top,w,h] of boxes){
    for(let y=Math.ceil((top+4)*height/823);y<(top+h-4)*height/823;y++){
      for(let x=Math.ceil((left+3)*width/412);x<(left+w-3)*width/412;x++){
        if((x+3*y)%11<4)data.fill(32,(width*y+x)*4,(width*y+x)*4+3);
      }
    }
  }
  return jpeg.encode({width,height,data},85).data;
}
const owner={frame:'f',loader:'l',url:route(197).url};
const jpegEvent=(ts,b)=>({name:'Screenshot',pid:1,tid:1,id:ts,cat:'disabled-by-default-devtools.screenshot',ts,args:{snapshot:b.toString('base64')}});
function trace(b){return {traceEvents:[
  {name:'navigationStart',ts:1,args:{frame:'f',data:{navigationId:'l',documentLoaderURL:owner.url}}},
  {name:'firstContentfulPaint',ts:2,args:{frame:'f'}},
  {name:'largestContentfulPaint::Candidate',ts:3,args:{frame:'f',data:{navigationId:'l',size:484}}},
  jpegEvent(4,b),jpegEvent(5,b)]};}

for(const i of order)test('closed route '+i,()=>{
  for(const name of cases){
    const {html,script}=fixture(i,name,name==='reference'?boxes:null);
    const walk=n=>[n,...(n.childNodes||[]).flatMap(walk)];
    const nodes=walk(parse(html));
    assert.equal(nodes.filter(n=>n.tagName==='textarea').length,1);
    assert.equal(nodes.filter(n=>n.tagName==='h1').length,1);
    const urls=nodes.flatMap(n=>(n.attrs||[]).filter(a=>['href','src','srcset'].includes(a.name)).map(a=>a.value));
    assert.deepEqual(urls,name==='error'?['data:,','/_nuxt/fixture.js','/']:['data:,','/_nuxt/fixture.js']);
    assert.doesNotMatch(script,/fetch\(|XMLHttpRequest|\.click\(|\.focus\(|localStorage|location\s*=/);
    if(name==='pattern'||name==='blank'){
      assert.equal(nodes.filter(n=>n.attrs?.some(a=>a.name==='data-test-cover')).length,1);
      assert.ok(script.includes("querySelector('[data-test-cover]')"));
    }
    assert.ok(html.includes(route(i).heading));
  }
  assert.throws(()=>fixture(i,'reference',[[0,0,99999,10],boxes[1]]));
  assert.throws(()=>fixture(i,'flow',boxes));
  assert.throws(()=>fixture(i,'stage',null));
});
test('registered filmstrip sampling and late whole-frame refusals at four actual encoded sizes',()=>{
  for(const width of [160,206,320,412]){
    const b=art(width),t=trace(b),reference=proveFinal(t,owner,boxes);
    assert(corroborates(reference,proveFinal(trace(art(width)),owner,boxes)));
    for(const kind of ['blank','pattern']){
      const late=jpegEvent(6,Buffer.from(mutateLast(b,kind),'base64'));
      const altered=proveFinal({traceEvents:[...t.traceEvents,late]},owner,boxes);
      assert(!corroborates(reference,altered));
    }
  }
});
test('no earlier screenshot fallback, foreign owner or missing paint timing',()=>{
  for(const mutate of [
    t=>t.shift(),t=>t.push(t[0]),t=>{t[0].args.data.documentLoaderURL+='?';},t=>{t[1].args.frame='alien';},
    t=>{t[1].args.data={navigationId:''};},t=>{t[2].args.data.navigationId='alien';},t=>{t[2].args.data.size=0;},t=>{t[2].ts=8;},
    t=>t.push({name:'largestContentfulPaint::Invalidate',ts:4,args:{frame:'f',data:{navigationId:'l'}}}),
    t=>{t[4].args.snapshot='bad=';},t=>{t[4].pid=99;},t=>{t[4].ts=4;},
    t=>t.push({name:'Paint',ts:6,args:{frame:'f'}})]){
    const t=trace(art(206)); mutate(t.traceEvents);assert.throws(()=>proveFinal(t,owner,boxes));
  }
});
test('exact CLI uses dimensions in the supplied final JPEG and refuses a missing good predecessor',()=>{
  const b=art(206),t=trace(b);
  const cli=(name,baseline,source=t)=>spawnSync(process.execPath,[fileURLToPath(new URL('./analyze.mjs',import.meta.url)),'197',name],
    {input:JSON.stringify({...owner,boxes,trace:source,baseline}),encoding:'utf8'});
  const r=cli('flow');assert.equal(r.status,0);
  const base=JSON.parse(r.stdout);assert.equal(base.width,206);assert.equal(base.height,412);
  const altered=structuredClone(t);altered.traceEvents[4].args.snapshot=mutateLast(b,'pattern');
  assert.equal(cli('pattern',base,altered).status,0);
  altered.traceEvents[3].args.snapshot=altered.traceEvents[4].args.snapshot;
  assert.notEqual(cli('pattern',base,altered).status,0);
  altered.traceEvents.unshift(jpegEvent(0,b));
  assert.notEqual(cli('pattern',base,altered).status,0);
  assert.throws(()=>route(196));assert.doesNotMatch(readView.toString(),/\.value\s*=|fetch\(|\.click\(|\.fillText\(/);
});
