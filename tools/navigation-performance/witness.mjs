// Serialized into the existing owned, isolated-world read; the three functions have no imports.
export function matchDocument(doc, spec, note) {
  const fail = reason => { if (note) note(reason); throw Error('NAV_DOCUMENT'); };
  const one = (root, selector) => {
    const nodes = root.querySelectorAll(selector);
    if (nodes.length !== 1) fail('DOCUMENT_UNIQUE');
    return nodes[0];
  };
  if (doc.URL !== spec.url || doc.documentElement.lang !== 'ja') fail('DOCUMENT_IDENTITY');
  const main = one(doc, 'main');
  const heading = one(doc, 'h1');
  if (main.id !== 'main-content' || !main.contains(heading) || heading.textContent.trim() !== spec.heading) fail('DOCUMENT_HEADING');
  if (doc.querySelector('img[src="/error.webp"],nuxt-error-boundary,[data-nuxt-error],#__nuxt_error')) fail('DOCUMENT_ERROR_SHELL');
  const area = one(main, 'textarea');
  const panel = area.closest('div.bg-surfaceContainer.border.rounded-xl');
  if (!panel || !panel.closest('.prose') || !main.contains(panel) || area.disabled || area.readOnly ||
      area.rows !== spec.rows || area.placeholder !== spec.placeholder) fail('DOCUMENT_CONTROL');
  if (area.value.length || area.defaultValue.length || area.textContent.length) fail('DOCUMENT_INPUT_PRESENT');
  // Never serialize form values, labels read from the page, pasted content or derived hashes.
  for (const el of doc.querySelectorAll('input,textarea,[contenteditable]')) {
    if (el === area) continue;
    if (el.isContentEditable || (el.hasAttribute('contenteditable') && el.getAttribute('contenteditable') !== 'false')) fail('DOCUMENT_EDITABLE');
    if (el.localName === 'textarea' && (el.value.length || el.defaultValue.length)) fail('DOCUMENT_OTHER_TEXT');
    if (el.localName !== 'input') continue;
    if (el.type === 'file' && el.files?.length) fail('DOCUMENT_FILE');
    if (el.type === 'number' && panel.contains(el) && [198,199].includes(spec.index)) {
      if (el.value !== (spec.index === 198 ? '100' : '350')) fail('DOCUMENT_NUMBER');
    } else if (!['button','submit','reset','checkbox','radio'].includes(el.type) &&
        (el.value.length || el.defaultValue.length)) fail('DOCUMENT_OTHER_INPUT');
  }
  const results = [...panel.querySelectorAll(spec.resultSelector)];
  if (results.length !== spec.initial.length || results.some((r,i) => r.textContent.trim() !== spec.initial[i])) fail('DOCUMENT_INITIAL');
  if (spec.index >= 202) {
    const grid = one(panel,'div.grid.grid-cols-1');
    if (!grid.contains(area) || !grid.contains(results[0]) || area.parentElement === results[0].parentElement) fail('DOCUMENT_GRID');
  }
  if ([198,199].includes(spec.index)) one(panel,'input[type=number]');
  if (spec.index === 199) one(panel,'select');
  return {heading, area, results};
}

export function physicalViewport(win, nodes, note) {
  const doc = win.document;
  let subject='';
  const fail = reason => { if (note) note(reason==='VIEWPORT_BOUNDS' ? reason+subject : reason); throw Error('NAV_VIEWPORT'); };
  const viewport = win.visualViewport;
  if (win.top !== win || win.scrollX !== 0 || win.scrollY !== 0 || doc.visibilityState !== 'visible' ||
      win.innerWidth !== 412 || win.innerHeight !== 823 || win.devicePixelRatio !== 1.75 ||
      !viewport || viewport.scale !== 1 || viewport.offsetTop !== 0 || viewport.offsetLeft !== 0 ||
      viewport.width !== 412 || viewport.height !== 823) fail('VIEWPORT_MOBILE');
  if (doc.fonts?.status !== 'loaded') fail('VIEWPORT_FONTS');
  const all = [...doc.querySelectorAll('*')];
  if (all.length > 8192) fail('VIEWPORT_INVENTORY');
  if (doc.querySelector('dialog[open],:popover-open,iframe,object,embed')) fail('VIEWPORT_EMBED_OR_DIALOG');
  if (Array.from(doc.fonts).some(f => f.status === 'error')) fail('VIEWPORT_FONTS');
  function opaqueText(style) {
    // Chromium can serialize an opaque computed Tailwind color as rgb, oklch, or color().
    // Pixel contrast is checked against the sealed screenshot by the private auditor.
    const solid = value => typeof value === 'string' && !value.includes('/') &&
      /^(rgb|hsl|lab|lch|oklab|oklch|color)\([^()]+\)$/.test(value);
    return solid(style.webkitTextFillColor) && solid(style.color);
  }
  function visible(e) {
    if (!e.isConnected || e.closest('[hidden],[inert],[aria-hidden=true]') ||
        !e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true,contentVisibilityAuto:true})) fail('VIEWPORT_VISIBLE');
    for (let p=e;p;p=p.parentElement) {
      const s=win.getComputedStyle(p);
      if (s.opacity !== '1' || s.filter !== 'none' || s.clipPath !== 'none' ||
          s.maskImage !== 'none' || s.mixBlendMode !== 'normal' || s.transform !== 'none') fail('VIEWPORT_STYLE');
    }
  }
  const boxes=[];
  const crops = [];
  function add(el,rect) {
    if (rect.width < 1 || rect.height < 1 || rect.left < 0 || rect.top < 0 ||
        rect.right > 412 || rect.bottom > 823) fail('VIEWPORT_BOUNDS');
    for(let parent=el.parentElement;parent;parent=parent.parentElement){
      const style=win.getComputedStyle(parent), box=parent.getBoundingClientRect();
      const clips=v=>['hidden','clip','auto','scroll'].includes(v);
      if(clips(style.overflowX) && (rect.left<box.left+parent.clientLeft || rect.right>box.left+parent.clientLeft+parent.clientWidth)) fail('VIEWPORT_CLIP_X');
      if(clips(style.overflowY) && (rect.top<box.top+parent.clientTop || rect.bottom>box.top+parent.clientTop+parent.clientHeight)) fail('VIEWPORT_CLIP_Y');
    }
    for (const fx of [.05,.5,.95]) for (const fy of [.12,.5,.88]) {
      const hit=doc.elementFromPoint(rect.left+rect.width*fx,rect.top+rect.height*fy);
      if (hit !== el) fail('VIEWPORT_HIT');
    }
    boxes.push({el,rect});
  }
  for (const el of [nodes.heading,...nodes.results]) {
    subject=el===nodes.heading ? '_HEADING' : '_RESULT';
    visible(el);
    const walker=doc.createTreeWalker(el,win.NodeFilter.SHOW_TEXT);
    let n, count=0;
    while ((n=walker.nextNode())) {
      if (!n.textContent.trim()) continue;
      const host=n.parentElement;
      visible(host);
      if (!opaqueText(win.getComputedStyle(host))) fail('VIEWPORT_INK');
      const range=doc.createRange();
      range.selectNodeContents(n);
      const rects=[...range.getClientRects()];
      if (!rects.length || rects.length>32) fail('VIEWPORT_RANGES');
      for(const rect of rects) {
        add(host,rect);
        crops.push([rect.left,rect.top,rect.right,rect.bottom]);
      }
      count++;
    }
    if (!count) fail('VIEWPORT_EMPTY_TEXT');
  }
  subject='_INPUT';
  visible(nodes.area);
  const placeholder=win.getComputedStyle(nodes.area,'::placeholder');
  if (!opaqueText(placeholder) || placeholder.opacity !== '1' ||
      nodes.area.scrollTop || nodes.area.scrollLeft) fail('VIEWPORT_PLACEHOLDER');
  const area=nodes.area.getBoundingClientRect();
  if (area.width<40 || area.height<20) fail('VIEWPORT_AREA');
  add(nodes.area, area);
  const style=win.getComputedStyle(nodes.area);
  const left=area.left+nodes.area.clientLeft+parseFloat(style.paddingLeft);
  const top=area.top+nodes.area.clientTop+parseFloat(style.paddingTop);
  const right=Math.min(area.right-2,left+80);
  const bottom=Math.min(area.bottom-2,top+parseFloat(style.lineHeight));
  if (![left,top,right,bottom].every(Number.isFinite) || right-left<12 || bottom-top<7) fail('VIEWPORT_CROP');
  crops.push([left,top,right,bottom]);

  // Hit-testing alone misses overlays with pointer-events:none. Conservatively reject any
  // overlapping unrelated visible box, even if stacking might have left the target unobscured.
  // Reject positioned generated paint, which can extend outside its owner's border box.
  function describePair(element, box, rect, nodes) {
    const result=nodes.results[0], target=box.el, targetRect=box.rect;
    const noticeRole=el=>{
      const wrap=el.firstElementChild, card=wrap?.firstElementChild;
      // v-show sets the card's inline display. This identifies only that source shape, not painted pixels.
      return el.childElementCount===1 && wrap.childElementCount===1 &&
        card?.tagName==='DIV' && card.classList.contains('pointer-events-auto') &&
        card.style.display==='none' ? 'NOTICE_SHELL_CARD_INLINE_NONE' : 'NOTICE_SHELL_MATCH';
    };
    const role=el=>el===nodes.heading?'HEADING':el===nodes.area?'INPUT':el===result?'RESULT':
      el===nodes.area.parentElement?'INPUT_WRAP':el===result.parentElement?'RESULT_WRAP':
      el.tagName==='DIV' && el.getAttribute('aria-live')==='assertive' &&
      el.getAttribute('class')==='pointer-events-none fixed inset-0 flex items-end px-4 py-6 sm:items-start sm:p-6'
        ?noticeRole(el):'OTHER';
    const tag=el=>['H1','TEXTAREA','SPAN','DIV','ARTICLE','MAIN','ASIDE','LABEL'].includes(el.tagName)?el.tagName:'OTHER';
    const relation=target.contains(element)?'DESC':target.parentElement===element.parentElement?'SIB':'BRANCH';
    const edge=(lo,hi,tlo,thi)=>lo<=tlo?(hi>=thi?'FULL':'START'):(hi>=thi?'END':'INNER');
    const extent=(lo,hi,tlo,thi,cap)=>{
      const n=Math.ceil(4*(Math.min(hi,thi)-Math.max(lo,tlo)));
      if(!Number.isSafeInteger(n)||n<1||n>cap)throw Error('GEOMETRY');
      return n;
    };
    return [role(target),tag(target),role(element),tag(element),relation,
      edge(rect.left,rect.right,targetRect.left,targetRect.right),
      edge(rect.top,rect.bottom,targetRect.top,targetRect.bottom),
      extent(rect.left,rect.right,targetRect.left,targetRect.right,1648),
      extent(rect.top,rect.bottom,targetRect.top,targetRect.bottom,3292)];
  }
  const overlaps=(a,b)=>a.width>0 && a.height>0 && a.left<b.right && b.left<a.right && a.top<b.bottom && b.top<a.bottom;
  for (const e of all) {
    if (!e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true,contentVisibilityAuto:true})) continue;
    for (const kind of ['::before','::after']) {
      const s=win.getComputedStyle(e,kind);
      if (!['none','normal'].includes(s.content) && s.display!=='none' &&
          (s.position!=='static' || s.transform!=='none')) fail('VIEWPORT_GENERATED');
    }
    const rect=e.getBoundingClientRect();
    if(e.localName==='img' && rect.right>0 && rect.bottom>0 && rect.left<412 && rect.top<823 &&
       rect.width>0 && rect.height>0 && (!e.complete || e.naturalWidth<1 || e.naturalHeight<1)) fail('VIEWPORT_IMAGE');
    for(const b of boxes) {
      if (e !== b.el && !e.contains(b.el) && overlaps(rect,b.rect)) {
        if (note) {
          let pair;
          try { pair=describePair(e,b,rect,nodes); } catch { /* Keep the original refusal. */ }
          note('VIEWPORT_OVERLAP',pair);
        }
        throw Error('NAV_VIEWPORT');
      }
    }
  }
  if (crops.length<3 || crops.length>96) fail('VIEWPORT_CROP_COUNT');
  return crops;
}

export function inspect(win,spec,explain=false) {
  let reason='DOCUMENT_EXCEPTION';
  let pair;
  const note=explain ? (value,detail)=>{reason=value;pair=spec.index===196 ? detail : undefined;} : undefined;
  try {
    const nodes=matchDocument(win.document,spec,note);
    reason='VIEWPORT_EXCEPTION';
    const crops=physicalViewport(win,nodes,note);
    return {state:'READ',marker:spec.marker,functional:'NOT_VERIFIED_LIVE',crops};
  } catch {
    return explain ? {state:'REJECT',reason,...(reason==='VIEWPORT_OVERLAP' && pair ? {pair} : {})} : {state:'REJECT'};
  }
}
