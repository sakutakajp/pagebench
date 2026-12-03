// Authored public control. Reference and observed geometry are fixed before either capture.
export const cases=['reference','paint','blank','wrong','missing','covered','pattern','hidden','duplicate','late'];
export function fixture(name){
  if(!cases.includes(name))throw Error('CASE');
  const html='<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="icon" href="data:,"><style>@font-face{font-family:PBControl;src:url(/font/NotoSansJP-Regular.otf) format("opentype")}body{background:white;margin:0}#panel{position:absolute;left:32px;top:320px;width:320px;height:320px;background:white}canvas{display:block;width:320px;height:320px}</style><main><h1>Canvas fixture</h1><div id="panel"><canvas width="320" height="320"></canvas></div></main><script type="module" src="/_nuxt/fixture.js"></script></html>';
  // This is test input, not site text. All three lines use full-width ideographs.
  const script='('+draw.toString()+')('+JSON.stringify(name)+');';
  return {html,script};
}
async function draw(mode){
  const faces=await document.fonts.load('24px PBControl','春夏秋冬');
  if(faces.length!==1||faces[0].status!=='loaded')return;
  const panel=document.querySelector('#panel'),canvas=panel.firstElementChild;
  const ctx=canvas.getContext('2d');
  ctx.font='24px PBControl';ctx.fontKerning='none';ctx.textBaseline='middle';
  ctx.fillStyle='white';ctx.fillRect(0,0,320,320);ctx.fillStyle='black';
  if(mode==='reference'){
    const grid=['春','夏','秋','冬','山','川','海','空','東','西','南','北'];
    for(let j=0;j<grid.length;j++)ctx.fillText(grid[j],12+24*(j%4),24+24*Math.floor(j/4));
  }else{
    const rows=['春夏秋冬','山川海空','東西南北'];
    if(mode==='wrong')rows[0]='夏春秋冬';
    if(mode==='missing')rows.pop();
    if(mode!=='blank')rows.forEach((s,i)=>ctx.fillText(s,12,24+i*24));
    if(mode==='hidden')canvas.style.visibility='hidden';
    if(mode==='duplicate')panel.append(canvas.cloneNode());
    if(mode==='late')await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(r,480))));
    if(['covered','pattern','late'].includes(mode)){
      const cover=document.createElement('div');
      cover.style.cssText='position:absolute;inset:0;pointer-events:none;background:'+
        (mode==='pattern'?'repeating-linear-gradient(90deg,#333 0 4px,white 4px 8px)':'white');
      panel.append(cover);
    }
  }
  document.documentElement.dataset.pbClosed='ready';
}
export function read(){
  if(document.URL!=='https://staging.hirameki.dev/ja/image-editor/text/'||document.visibilityState!=='visible'||
    innerWidth!==412||innerHeight!==823||devicePixelRatio!==1.75||scrollX||scrollY||
    !visualViewport||visualViewport.scale!==1||visualViewport.width!==412||visualViewport.height!==823)return 'VIEW';
  if(document.querySelectorAll('canvas').length!==1)return 'COUNT';
  const el=document.querySelector('#panel > canvas'),r=el?.getBoundingClientRect();
  if(!el?.checkVisibility({opacityProperty:true,visibilityProperty:true}))return 'HIDDEN';
  if(el.width!==320||el.height!==320||r.x!==32||r.y!==320||r.width!==320||r.height!==320)return 'GEOMETRY';
  const fs=Array.from(document.fonts);
  if(fs.length!==1||fs[0].family!=='PBControl'||fs[0].status!=='loaded'||document.fonts.status!=='loaded')return 'FONT';
  return 'BOUND';
}
