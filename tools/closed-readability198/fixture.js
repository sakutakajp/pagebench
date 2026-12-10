(mode,mutate) => {
 const p=document.querySelector('p'), spans=[...p.children], number=spans[1];
 function ranges(){
   return spans.flatMap(s=>s.firstChild?[...s.firstChild.data].map((_,i)=>{
     const r=document.createRange();r.setStart(s.firstChild,i);r.setEnd(s.firstChild,i+1);
     const b=r.getBoundingClientRect(); return {box:[b.left,b.top,b.right,b.bottom],contacts:[]};
   }):[]);
 }
 if(mutate){
   const row=ranges();
   if(mode==='MARGIN'){
     const right=number.getBoundingClientRect().right,left=row[2].box[2]-4;
     number.style.left=(left-p.getBoundingClientRect().left)+'px'; number.style.width=(right-left)+'px';
   }
   if(mode==='COVER'||mode==='POINTER_NONE'){
     const [l,t,r,b]=row[3].box, e=document.createElement('i');
     e.style.cssText='position:fixed;z-index:2;background:white';
     Object.assign(e.style,{left:l+'px',top:t+'px',width:(r-l)+'px',height:(b-t)+'px',
                            pointerEvents:mode==='POINTER_NONE'?'none':'auto'});
     document.body.append(e);
   }
   if(mode==='MISSING')number.replaceChildren();
   if(mode==='NUXT')p.setAttribute('data-nuxt-error','');
 }
 const row=ranges();
 if(mode==='MARGIN'){
   const [l,t,r,b]=row[2].box,z=number.getBoundingClientRect();
   if(document.elementFromPoint(r-2,(t+b)/2)!==number)throw Error('MARGIN');
   row[2].contacts=[[Math.max(l,z.left),Math.max(t,z.top),Math.min(r,z.right),Math.min(b,z.bottom)]];
 }
 if(mode==='COVER'||mode==='POINTER_NONE'){
   const [l,t,r,b]=row[3].box;
   if((document.elementFromPoint((l+r)/2,(t+b)/2).localName==='i')!==(mode==='COVER'))throw Error('HIT');
 }
 return row;
}
