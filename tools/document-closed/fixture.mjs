// Authored in-memory controls. Only public target labels and numbers cross the fixture boundary.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {selectPage} from '../sitemap-series/target.mjs';

export const order=Object.freeze([197,200,198,202,203]);
export const cases=Object.freeze(['flow','reference','pattern','blank','error','input','inert','wrong','lostInput','lostMethod']);
const specs=JSON.parse(readFileSync(new URL('./public.json',import.meta.url)));
export function route(index) {
  if(!order.includes(index))throw Error('INDEX');
  const spec=specs[index];
  if(spec.url!==selectPage(index).url || createHash('sha256').update(spec.heading).digest('hex')!==spec.headingSha)
    throw Error('SPEC');
  return spec;
}
function geometry(v) {
  if(!Array.isArray(v)||v.length<3||v.length>5)throw Error('REGISTER');
  for(const rect of v){
    if(!Array.isArray(rect)||rect.length!==4||!rect.every(Number.isFinite))throw Error('REGISTER');
    const [x,y,w,h]=rect;
    if(x<0||y<0||w<8||h<8||x+w>412||y+h>823)throw Error('REGISTER');
  }
  return v;
}
export function fixture(index,name,registration) {
  const s=route(index);
  if(!cases.includes(name))throw Error('CASE');
  const absolute=name==='reference';
  if(absolute){geometry(registration);if(registration.length!==2+s.initial.length+Number(Boolean(s.method)))throw Error('REGISTER');}
  else if(registration!==null)throw Error('REGISTER');
  const placed=i=>!absolute?'':` style="position:absolute;left:${registration[i][0]}px;top:${registration[i][1]}px;width:${registration[i][2]}px;height:${registration[i][3]}px;margin:0"`;
  // Compare public glyph runs only, never a reference page image. The carrier and reference
  // have different surrounding flow. No pixel from the target is used to choose a position.
  const content=i=>i===0?s.heading:s.initial[0];
  const label=(i,tag)=>`<${tag} data-line="${i}"${placed(i)}>${content(i)}</${tag}>`;
  const css='*{box-sizing:border-box}html,body{margin:0;background:white;color:#181818;font:16px/24px sans-serif}main{padding:24px 17px}h1,p{margin:0}[data-line]{display:block;width:max-content;white-space:nowrap}[data-line="0"]{font:600 23px/32px sans-serif}[data-line="1"]{font:400 20px/28px sans-serif}textarea{display:block;width:75%;height:66px;margin:12px 0}button,article span{display:block;width:max-content}';
  const field=`<textarea${placed(2)} rows="${s.rows}" placeholder="${s.placeholder}">${name==='input'?'fixture':''}</textarea>`;
  const method=s.method?`<button${placed(2+s.initial.length)} aria-haspopup="listbox" aria-expanded="false">${s.method}</button>`:'';
  const remaining=s.initial.slice(1).map((x,j)=>`<span${placed(3+j)}>${x}</span>`).join('');
  const error=name==='error'?'<section data-nuxt-error><a href="/">Back to home</a></section>':'';
  const covering=name==='pattern'?'repeating-linear-gradient(45deg,#fff 0 3px,#121212 3px 6px)':name==='blank'?'white':null;
  const overlay=covering?`<aside data-test-cover style="display:none;position:fixed;z-index:8;inset:0;pointer-events:none;background:${covering}"></aside>`:'';
  // Wrong visible word comes from generated paint, with identical underlying DOM and styling.
  function transpose(text) {
    const letters=[...text];
    const a=letters.findIndex(c=>/\p{Letter}/u.test(c));
    const b=letters.findIndex((c,i)=>i>a&&/\p{Letter}/u.test(c)&&c!==letters[a]);
    if(a<0||b<0)throw Error('CHALLENGE');
    [letters[a],letters[b]]=[letters[b],letters[a]];
    return letters.join('');
  }
  const wrong=name==='wrong'?[0,1].map(i=>`[data-line="${i}"]{position:relative}html[data-covered] [data-line="${i}"]::after{content:"${transpose(content(i))}";position:absolute;inset:0;background:white;color:#181818}`).join(''):'';

  const idle=absolute?'':'<aside aria-live="polite" style="position:fixed;inset:0;pointer-events:none"><div hidden></div></aside>';
  const html='<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="data:,"><style>'+css+wrong+(name==='lostInput'?'html[data-covered] textarea::placeholder{color:transparent}':name==='lostMethod'?'html[data-covered] button{color:transparent}':'')+(absolute?'article{padding-top:480px}':'')+'</style><script type="module" src="/_nuxt/fixture.js"></script></head><body><main id="main-content">'+label(0,'h1')+'<article>'+method+field+label(1,'p')+remaining+'</article>'+error+'</main>'+idle+overlay+'</body></html>';
  const delay=['pattern','blank','wrong','lostInput','lostMethod'].includes(name)?
    "await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(done,450))));document.documentElement.dataset.covered='yes';const cover=document.querySelector('[data-test-cover]');if(cover)cover.style.display='block';":"";
  const setup="const el=document.querySelector('textarea');el.addEventListener('input',()=>{document.documentElement.dataset.fixtureInput='seen';});";
  const inert=name==='inert'?"el.replaceWith(el.cloneNode(true));if(el.isConnected||el===document.querySelector('textarea'))throw Error();":"";
  const script=setup+delay+inert+"document.documentElement.dataset.pbClosed='ready';";
  return {html,script};
}
export function readView(s) {
  const d=document, deny=()=>({state:'REJECT'});
  if(d.URL!==s.url||d.documentElement.lang!=='ja'||d.querySelectorAll('main').length!==1||
    d.querySelectorAll('h1').length!==1||d.querySelector('main')?.id!=='main-content'||
    d.querySelector('[data-nuxt-error],#__nuxt_error,nuxt-error-boundary,img[src="/error.webp"]')||
    !d.fonts||d.fonts.status!=='loaded'||Array.from(d.fonts).some(f=>f.status==='error')||
    innerWidth!==412||innerHeight!==823||devicePixelRatio!==1.75||scrollX||scrollY||
    !visualViewport||visualViewport.scale!==1||visualViewport.width!==412||visualViewport.height!==823||
    visualViewport.offsetLeft||visualViewport.offsetTop||d.visibilityState!=='visible')return deny();
  const lines=[...d.querySelectorAll('main [data-line]')], area=d.querySelector('article textarea');
  if(lines.length!==2||lines[0]!==d.querySelector('h1')||!d.querySelector('article')?.contains(lines[1])||
    lines[0].textContent!==s.heading||lines[1].textContent!==s.initial[0]||
    !area||area.rows!==s.rows||area.placeholder!==s.placeholder||area.value.length||area.defaultValue.length||
    d.querySelectorAll('input,textarea,[contenteditable]').length!==1)return deny();
  const others=[...d.querySelectorAll('article span')].map(x=>x.textContent);
  if(others.length!==s.initial.length-1||others.some((x,i)=>x!==s.initial[i+1]))return deny();
  const methods=[...d.querySelectorAll('button')];
  if(methods.length!==(s.method?1:0)||methods.some(b=>b.textContent!==s.method||b.getAttribute('aria-expanded')!=='false'))return deny();
  const boxes=[];
  for(const el of [...lines,area,...d.querySelectorAll('article span'),...methods]){
    if(!el.checkVisibility({opacityProperty:true,visibilityProperty:true})||el.closest('[hidden],[aria-hidden=true]'))return deny();
    const r=el.getBoundingClientRect();
    if(r.left<0||r.top<0||r.right>412||r.bottom>823||r.width<8||r.height<8)return deny();
    const hit=d.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
    if(!hit||!el.contains(hit))return deny();
    boxes.push([r.left,r.top,r.width,r.height]);
  }
  return {state:'READ',boxes};
}
