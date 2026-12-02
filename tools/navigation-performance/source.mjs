import parse5 from '../quoted-source/vendor/parse5/lib/index.js';
const bad=()=>{throw Error('NAV_SOURCE');};
const attr=(n,k)=>n.attrs?.find(a=>a.name===k)?.value;
const classes=n=>(attr(n,'class')??'').split(/\s+/);
function walk(n,into) {
  if (['template','noscript'].includes(n.tagName)) return;
  into.push(n);
  for(const c of n.childNodes??[])walk(c,into);
}
function text(n){return n.nodeName==='#text'?n.value:(n.childNodes??[]).map(text).join('');}
function inside(n,ancestor){for(let p=n;p;p=p.parentNode)if(p===ancestor)return true;return false;}
// Call only after parent htmlProof and the independent document-delivery/owner audit passed.
export function verifySource(bytes,spec,ops) {
  if(!Buffer.isBuffer(bytes)||bytes.length>262144)bad();
  const nodes=[];walk(parse5.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes)),nodes);
  const mains=nodes.filter(n=>n.tagName==='main');
  if(mains.length!==1||attr(mains[0],'id')!=='main-content'||
     nodes.some(n=>attr(n,'src')==='/error.webp'||attr(n,'id')==='__nuxt_error'||attr(n,'data-nuxt-error')!==undefined))bad();
  const headings=nodes.filter(n=>n.tagName==='h1');
  if(headings.length!==1||!inside(headings[0],mains[0])||text(headings[0]).trim()!==spec.heading)bad();
  const areas=nodes.filter(n=>n.tagName==='textarea'&&inside(n,mains[0]));
  if(areas.length!==1)bad();
  const area=areas[0];
  if(attr(area,'rows')!==String(spec.rows)||attr(area,'placeholder')!==spec.placeholder ||
     text(area)!=='' || (attr(area,'value')??'')!=='' || attr(area,'disabled')!==undefined || attr(area,'readonly')!==undefined)bad();
  let panel=area.parentNode;
  while(panel && !(classes(panel).includes('bg-surfaceContainer')&&classes(panel).includes('rounded-xl')&&classes(panel).includes('border')))panel=panel.parentNode;
  if(!panel||!inside(panel,mains[0]))bad();
  const fields=nodes.filter(n=>inside(n,panel)&&(spec.index>=202?n.tagName==='span'&&(attr(n,'style')??'').includes('white-space'):
      n.tagName===(spec.index===198?'p':'span')&&classes(n).includes('text-xl'))).map(n=>text(n).trim());
  if(JSON.stringify(fields)!==JSON.stringify(spec.initial))bad();
  const required=[];
  for (const n of nodes) {
    let path,type;
    if(n.tagName==='script'&&attr(n,'src')&&['module','','text/javascript','application/javascript'].includes(attr(n,'type')??'')){
      path=attr(n,'src');type='Script';
    } else if(n.tagName==='link'&&(attr(n,'rel')??'').toLowerCase().split(/\s+/).includes('stylesheet')){
      path=attr(n,'href');type='Stylesheet';
    } else continue;
    if(!path)bad();
    let u;try{u=new URL(path,spec.url);}catch{bad();}
    if(u.origin!==new URL(spec.url).origin||u.username||u.password||u.hash)bad();
    required.push({url:u.href,type});
  }
  if(!required.some(r=>r.type==='Script')||required.length>400)bad();
  for(const r of required){
    const match=ops.filter(o=>o.url===r.url&&o.type===r.type&&o.method==='GET'&&o.bytes>0&&
      (o.type==='Script'?['text/javascript','application/javascript']:['text/css']).includes(o.mime));
    if(!match.length)bad();
  }
}
