(name => {
  if(name==='baseline')return;
  if(name==='closed'){
    const shell=document.createElement('aside');
    shell.setAttribute('aria-live','assertive');
    shell.append(document.createElement('div'));
    shell.firstChild.hidden=true;
    document.body.append(shell);
    return;
  }
  const offset={margin:0,edge:1,center:2,no_pointer:1}[name];
  if(offset===undefined)throw Error('CASE');
  const node=document.querySelector('#row').firstChild, range=document.createRange();
  range.setStart(node,offset);
  range.setEnd(node,offset+1);
  const b=range.getBoundingClientRect();
  const leaf=document.createElement('i');
  leaf.style.cssText='position:fixed;background:white;border:0;z-index:5';
  for(const key of ['left','top','width','height'])leaf.style[key]=b[key]+'px';
  if(name==='no_pointer')leaf.style.pointerEvents='none';
  document.body.append(leaf);
})
