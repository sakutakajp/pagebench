// Review-only adapter. No transport, storage, browser commands or grants.
// supply matchDocument and checkPaint from the pinned navigation-performance modules.
export const order = Object.freeze([197,200,198,202,203]);
const definitions = [
  [197,'text-length/genkou-youshi','原稿用紙文字数カウント',12,'入力してください。','span.text-xl',['0文字','1枚']],
  [200,'text-length/word-counter','単語数カウント',12,'入力してください。','span.text-xl',['0文字','0単語']],
  [198,'text-length/remaining-characters','残り文字数カウント',12,'入力してください。','p.text-xl',['現在：0文字','残り：100文字']],
  [202,'text/hiragana-katakana','ひらがな・カタカナ変換ツール',8,'こんにちは','span[style*="white-space"]',['コンニチハ'],'ひらがな → カタカナ'],
  [203,'text/latin-alphabet','ローマ字変換ツール',8,'あいうえお','span[style*="white-space"]',['aiueo'],'ひらがな → ローマ字(ヘボン式)']
];
export function specFor(page, documentFor) {
  const row=definitions.find(r=>r[0]===page.index);
  if(!row)throw Error('ROUTE');
  const [index,path,heading,rows,placeholder,resultSelector,initial,method]=row;
  const url='https://staging.hirameki.dev/ja/'+path+'/';
  if(documentFor(page)!==url)throw Error('ROUTE');
  return {index,url,heading,rows,placeholder,resultSelector,initial:[...initial],method,
    marker:'ORDINARY_INITIAL_'+index};
}

// After the inherited bound document/heading, default values and empty-area checks.
// No value or DOM text leaves this function. Include extra controls in the visible targets.
export function controlsFor(nodes,spec) {
  const panel=nodes.area.closest('div.bg-surfaceContainer.border.rounded-xl');
  const results=[...nodes.results];
  if(!panel)throw Error('PANEL');
  if(spec.method){
    const buttons=panel.querySelectorAll('button[aria-haspopup="listbox"]');
    if(buttons.length!==1 || buttons[0].disabled || buttons[0].getAttribute('aria-expanded')!=='false' ||
       panel.querySelector('[role="listbox"]'))throw Error('METHOD');
    const labels=buttons[0].querySelectorAll('span.truncate');
    if(labels.length!==1 || labels[0].textContent.trim()!==spec.method ||
       labels[0].scrollWidth>labels[0].clientWidth+1)throw Error('METHOD');
    results.push(labels[0]);
  }
  if(spec.index===198){
    const limits=panel.querySelectorAll('input[type=number]');
    if(limits.length!==1 || limits[0].disabled || limits[0].value!=='100')throw Error('LIMIT');
    // An input value has no text-node range. Return its box as a separate control.
    return {nodes:{...nodes,results},limit:limits[0]};
  }
  return {nodes:{...nodes,results},limit:null};
}

// Sample strictly inside the empty input, away from its placeholder, borders and resize grip.
// Call only for an entirely visible control, after the text/visibility checks.
export function fieldPatch(area,win) {
  const r=area.getBoundingClientRect(),s=win.getComputedStyle(area);
  const lh=parseFloat(s.lineHeight), pad=parseFloat(s.paddingTop);
  if(![r.left,r.top,r.right,r.bottom,lh,pad].every(Number.isFinite) ||
     r.left<0||r.top<0||r.right>412||r.bottom>823||lh<=0||pad<0)throw Error('FIELD_BOUNDS');
  const x=r.left+area.clientLeft,y=r.top+area.clientTop;
  const w=area.clientWidth,h=area.clientHeight;
  const top=Math.max(y+h*.58,y+pad+2*lh+2);
  const box=[x+w*.18,top,x+w*.78,y+h-5];
  if(box[2]-box[0]<24 || box[3]-box[1]<5 || box[3]>r.bottom)throw Error('FIELD_BOUNDS');
  return box;
}

// Input is exclusively the last image already selected and decoded by checkPaint.
// No screen alignment, reference glyph rendering or raw-pixel output.
export function verifyInterior(image,box) {
  const {width,height,data}=image;
  if(!Number.isSafeInteger(width)||width<160||width>1024||!Number.isSafeInteger(height)||
     height<300||height>2048||Math.abs(height-width*823/412)>2||data.length!==4*width*height||
     !Array.isArray(box)||box.length!==4||!box.every(Number.isFinite)||
     box[0]<0||box[1]<0||box[2]>412||box[3]>823)throw Error('FIELD_GEOMETRY');
  const l=Math.ceil(box[0]*width/412),r=Math.floor(box[2]*width/412);
  const t=Math.ceil(box[1]*height/823),b=Math.floor(box[3]*height/823);
  if(r-l<8||b-t<2)throw Error('FIELD_GEOMETRY');
  // Check per-channel variation so an isoluminant cover cannot pass a luma-only test.
  for(let channel=0;channel<3;channel++){
    const histogram=new Uint32Array(256);
    for(let y=t;y<b;y++)for(let x=l;x<r;x++)histogram[data[(y*width+x)*4+channel]]++;
    const trim=Math.max(1,Math.ceil(.05*(r-l)*(b-t)));
    let lo=0,hi=255,a=0,z=0;
    while(lo<255&&(a+=histogram[lo])<trim)lo++;
    while(hi>0&&(z+=histogram[hi])<trim)hi--;
    if(hi-lo>16)throw Error('FIELD_COVER');
  }
}

export function verifyLimit(win,limit) {
  if(!limit)return;
  const r=limit.getBoundingClientRect();
  if(!limit.checkVisibility({checkOpacity:true,checkVisibilityCSS:true,contentVisibilityAuto:true})||
     limit.closest('[hidden],[inert],[aria-hidden=true]')||r.width<20||r.height<12||
     r.left<0||r.top<0||r.right>412||r.bottom>823)throw Error('LIMIT');
  for(const f of [.1,.5,.9])if(win.document.elementFromPoint(r.left+f*r.width,r.top+r.height/2)!==limit)throw Error('LIMIT');
}

// Adapter for the existing isolated-world read and its existing final-frame audit.
// The caller supplies only the pinned functions. Never serialize the DOM nodes.
export function readOrdinary(win,spec,matchDocument,physicalViewport) {
  try {
    if(win.location.href!==spec.url||win.document.querySelector('[data-nuxt-error],#__nuxt_error,.nuxt-error-page'))throw Error('DOCUMENT');
    const original=matchDocument(win.document,spec);
    if(original.area.value!==''||original.area.defaultValue!==''||original.area.disabled||original.area.readOnly||
       original.results.length!==spec.initial.length||
       [...original.results].some((el,i)=>el.textContent.trim()!==spec.initial[i]||!el.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})))throw Error('DOCUMENT');
    const {nodes,limit}=controlsFor(original,spec);
    verifyLimit(win,limit);
    const crops=physicalViewport(win,nodes);
    const field=fieldPatch(original.area,win);
    return {state:'READ',field,view:{state:'READ',marker:spec.marker,crops,functional:'NOT_VERIFIED_LIVE'}};
  } catch {return {state:'REJECT'};}
}
export function verifyOrdinary(trace,frame,loader,spec,reading,checkPaint) {
  if(reading?.state!=='READ')throw Error('DOCUMENT');
  let checked=0;
  checkPaint(trace,frame,loader,spec,reading.view,image=>{
    verifyInterior(image,reading.field);
    checked++;
  });
  if(checked!==1)throw Error('FINAL_FRAME');
}

export function fixture(spec,mode='visible'){
  const modes=['visible','footer','error','wrong','hidden','input','lateBlank','latePattern'];
  if(!modes.includes(mode)||!order.includes(spec.index))throw Error('FIXTURE');
  const field='<textarea rows="'+spec.rows+'" placeholder="'+spec.placeholder+'">'+(mode==='input'?'fixture':'')+'</textarea>';
  const output=spec.initial.map((value,i)=>{
    const tag=spec.index===198?'p':'span';
    const attr=spec.method?'style="white-space:pre-line"':'class="text-xl"';
    return '<'+tag+' '+attr+(mode==='hidden'&&i===0?' hidden':'')+'>'+(mode==='wrong'&&i===0?'fixture':value)+'</'+tag+'>';
  }).join('');
  const method=spec.method?'<button aria-haspopup="listbox" aria-expanded="false"><span class="truncate">'+spec.method+'</span></button>':'';
  const limit=spec.index===198?'<input type="number" value="100">':'';
  const controls=method+limit+'<div class="grid grid-cols-1"><div>'+field+'</div><div>'+output+'</div></div>';
  const extra=mode==='error'?'<section data-nuxt-error>500</section>':mode==='footer'?'<footer style="margin-top:900px">footer</footer>':'';
  const css='*{box-sizing:border-box}html,body{margin:0;background:white;color:#191919;font:16px/24px sans-serif}main{padding:16px}h1{margin:0 0 12px;font:600 22px/32px sans-serif}textarea{display:block;width:90%;height:90px;padding:4px;font:16px/20px sans-serif}textarea::placeholder{color:#333;opacity:1}.text-xl,.truncate,span[style]{display:block;width:max-content}.grid>div+div{margin-top:16px}p{margin:0}[hidden]{display:none!important}';
  const cover=mode==='lateBlank'||mode==='latePattern';
  const background=mode==='lateBlank'?'white':'repeating-linear-gradient(45deg,#151515 0 4px,#eee 4px 8px)';
  const html='<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" href="data:,"><style>'+css+'</style><script type="module" src="/_nuxt/fixture.js"></script></head><body><main id="main-content"><h1>'+spec.heading+'</h1><article class="prose"><div class="bg-surfaceContainer border rounded-xl">'+controls+'</div></article>'+extra+'</main>'+(cover?'<aside id="cover" hidden style="position:fixed;inset:0;pointer-events:none;z-index:999;background:'+background+'"></aside>':'')+'</body></html>';
  const script=(cover?'await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(r,450))));document.getElementById("cover").hidden=false;':'')+'document.documentElement.dataset.pbClosed="ready";';
  return {html,script};
}
