(() => {
 const q=s=>document.querySelector(s), a=q('textarea'), root=q('[aria-live]'), box=root?.firstElementChild, card=q('[data-card]')
 const rect=e=>{const b=e.getBoundingClientRect();return [b.left,b.top,b.width,b.height]}
 const solid=e=>{const r=e.getBoundingClientRect();return r.width>0 && r.height>0 && r.left>=0 && r.top>=0 && r.right<=innerWidth && r.bottom<=innerHeight && e.checkVisibility({opacityProperty:true,visibilityProperty:true}) && [.1,.5,.9].every(x=>[.1,.5,.9].every(y=>e.contains(document.elementFromPoint(r.left+r.width*x,r.top+r.height*y))))}
 const counts=[...document.querySelectorAll('output>span')]
 const fields=!!(a&&!a.disabled&&!a.readOnly&&a.rows===12&&a.value===''&&a.placeholder==='入力してください。'&&counts.length===2&&counts[0].textContent==='0文字'&&counts[1].textContent==='0単語')
 const css=e=>{if(!e)return null;const s=getComputedStyle(e);return {display:s.display,pointerEvents:s.pointerEvents,background:s.backgroundColor,backgroundImage:s.backgroundImage,opacity:s.opacity,box:rect(e)}}
 return {viewport:[innerWidth,innerHeight,devicePixelRatio],fields,hits:fields&&[q('h1'),a,...counts].every(solid),
          shell:css(root),inner:css(box),card:css(card),generated:box&&getComputedStyle(box,'::after').content!=='none'}
})()
