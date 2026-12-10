(name => {
  const row=document.querySelector('#row'), node=row.firstChild;
  const offset=({edge:1,center:2,no_pointer:1})[name]??0;
  const range=document.createRange();
  range.setStart(node,offset);
  range.setEnd(node,offset+1);
  const b=range.getBoundingClientRect();
  const hit=document.elementFromPoint(b.left+b.width/2,b.top+b.height/2);
  const shell=document.querySelector('aside');
  const closed=!!shell && shell.getAttribute('aria-live')==='assertive' &&
    shell.firstChild.hidden && getComputedStyle(shell).pointerEvents==='none' &&
    getComputedStyle(shell).backgroundColor==='rgba(0, 0, 0, 0)' &&
    shell.offsetWidth===412 && shell.offsetHeight===823;
  return {viewport:[innerWidth,innerHeight,devicePixelRatio],fields:node.data==='　天地人空',
    hits:hit===row,leaf:!!hit && hit===document.querySelector('i'),closed};
})
