// Parse only the bounded document returned by the broker; only an exact raw absolute or root-relative spelling may grant.
import parse5 from '../../quoted-source/vendor/parse5/lib/index.js';
const origin='https://staging.hirameki.dev';
const flat=/^\/_nuxt\/[A-Za-z0-9_-][A-Za-z0-9._-]{0,159}\.css$(?![\s\S])/;
export function styleURL(url){
  return typeof url==='string' && url.startsWith(origin+'/') && flat.test(url.slice(origin.length));
}
function requireHint(ok){if(!ok)throw Error('STYLE_HINT');}
export function styleHints(bytes,document=origin+'/ja/'){
  requireHint(Buffer.isBuffer(bytes) && bytes.length>0 && bytes.length<=262144);
  let html;
  try{html=new TextDecoder('utf-8',{fatal:true}).decode(bytes);}catch{throw Error('STYLE_HINT');}
  const tree=parse5.parse(html,{scriptingEnabled:true,onParseError:e=>requireHint(e.code==='missing-doctype')});
  const root=tree.childNodes.find(n=>n.tagName==='html');
  const head=root?.childNodes.find(n=>n.tagName==='head');
  requireHint(head && !head.attrs?.some(a=>a.name==='inert') && !root.attrs?.some(a=>a.name==='inert'));
  const htmlNamespace='http://www.w3.org/1999/xhtml';
  const templates=[];
  const stack=[tree];let nodes=0;
  while(stack.length){
    const n=stack.pop();
    requireHint(++nodes<=32768 && !(n.tagName==='base' && n.attrs?.some(a=>a.name==='href')));
    if(n.tagName==='template' && n.namespaceURI===htmlNamespace){
      if(n.parentNode===head)templates.push(n);
      if(n.content)stack.push(n.content);
    }
    for(const child of n.childNodes??[])stack.push(child);
  }
  const accepted=new Set(),seen=new Set();
  // These are declarations in the delivered bytes. Only a genuine independently
  // paired browser pause can submit a read; an inert declaration does no I/O.
  const candidates=[...head.childNodes];
  if(templates.length===1){
    const t=templates[0], children=t.content?.childNodes;
    const marked=t.attrs.length===1 && t.attrs[0].name.startsWith('data-');
    const linkOnly=children?.every(c=>(c.nodeName==='#text' && /^[\t\n\f\r ]*$/.test(c.value)) ||
      (c.tagName==='link' && c.namespaceURI===htmlNamespace));
    if(marked && linkOnly)for(const child of children)candidates.push(child);
  }
  for(const n of candidates){
    if(n.tagName!=='link'||n.namespaceURI!=='http://www.w3.org/1999/xhtml')continue;
    const a=Object.fromEntries(n.attrs.map(x=>[x.name,x.value]));
    if(!a.href||!a.rel?.toLowerCase().split(/[\t\n\f\r ]+/).includes('prefetch'))continue;
    // URL resolution is used only to identify conflicting aliases, never for an admission.
    let url;try{url=new URL(a.href,document).href}catch{continue}
    if(!styleURL(url))continue;
    if(seen.has(url)){accepted.delete(url);continue;}
    seen.add(url);
    if(a.rel==='prefetch' && (a.href===url||origin+a.href===url) && a.as==='style' && (a.type===undefined||a.type==='text/css') &&
       (a.crossorigin===undefined||a.crossorigin===''||a.crossorigin==='anonymous') &&
       Object.keys(a).every(k=>['href','rel','as','type','crossorigin'].includes(k)))accepted.add(url);
  }
  return accepted;
}
