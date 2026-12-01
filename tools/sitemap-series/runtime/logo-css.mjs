// Frozen site f58beefdfb868f1c7aa51dc36fb3085690707301, I18nLogoText.vue
// blob 9d68fe99cdca00762e5e927ffb4902f04a5d408b. Never resolve a browser-supplied alternative.
import parse5 from '../../quoted-source/vendor/parse5/lib/index.js';
import {documentFor} from '../target.mjs';

export const logoURL='https://fonts.googleapis.com/css2?family=Montserrat:wght@800&display=swap';
export const maxSheet=65536;
export const policyTag='EN_SPIN_DECLARED_MONTSERRAT_800_CSS_ONLY_V1';
export function logoPage(page) {
  return documentFor(page)==='https://staging.hirameki.dev/en/spin-wheel/' && page.index===1;
}
export function logoDeclared(bytes) {
  const reject=()=>{throw Error('STYLE_DOCUMENT')};
  if(!Buffer.isBuffer(bytes)||!bytes.length||bytes.length>262144)reject();
  const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  const tree=parse5.parse(text,{scriptingEnabled:true,onParseError:e=>{if(e.code!=='missing-doctype')reject()}});
  const html=tree.childNodes.find(n=>n.tagName==='html'),head=html?.childNodes.find(n=>n.tagName==='head');
  if(!head||[html,head].some(n=>n.attrs.some(a=>a.name==='inert')))reject();
  let nodes=0,matches=0;
  const stack=[tree];
  while(stack.length){
    const n=stack.pop();
    if(++nodes>32768||n.tagName==='base')reject();
    if(n.tagName==='link'){
      const a=Object.fromEntries(n.attrs.map(k=>[k.name,k.value]));
      let resolves;
      try { resolves=new URL(a.href,'https://staging.hirameki.dev/en/spin-wheel/').href; } catch {}
      if(resolves===logoURL){
        if(a.href!==logoURL)reject();
        if(n.parentNode!==head||n.namespaceURI!=='http://www.w3.org/1999/xhtml'||a.rel!=='stylesheet'||
          Object.keys(a).some(k=>!['rel','href'].includes(k)))reject();
        matches++;
      }
    }
    if(n.content)stack.push(n.content);
    for(const child of n.childNodes??[])stack.push(child);
  }
  if(matches!==1)reject();
}
// Diagnostic only. Consume the entire small, ASCII, flat @font-face grammar.
// Unrecognized syntax has a separate bucket; membership never grants a font read.
export function fontURLs(bytes) {
  if(!Buffer.isBuffer(bytes)||!bytes.length||bytes.length>maxSheet)return null;
  let css=bytes.toString('latin1');
  if(/[^\x09\x0a\x0d\x20-\x7e]/.test(css))return null;
  const urls=new Set();
  for(let i=0;(css=css.trim()).length;i++){
    if(i===64)return null;
    const block=/^(?:\/\*\s*[\w -]{1,48}\s*\*\/\s*)?@font-face\s*\{([^{}]{1,4096})\}/.exec(css);
    if(!block)return null;
    css=css.slice(block[0].length);
    const fields=new Map();
    for(const decl of block[1].trim().split(';')){
      if(!decl.trim())continue;
      const m=/^\s*([a-z-]+)\s*:\s*(.*?)\s*$/.exec(decl);
      if(!m||fields.has(m[1])||!['font-family','font-style','font-weight','font-display','src','unicode-range'].includes(m[1]))return null;
      fields.set(m[1],m[2]);
    }
    if(!["'Montserrat'",'"Montserrat"','Montserrat'].includes(fields.get('font-family'))||
       fields.get('font-style')!=='normal'||fields.get('font-weight')!=='800'||fields.get('font-display')!=='swap')return null;
    if(fields.has('unicode-range')&&!/^U\+[0-9A-F]{1,6}(?:-[0-9A-F]{1,6})?(?:,\s*U\+[0-9A-F]{1,6}(?:-[0-9A-F]{1,6})?)*$/i.test(fields.get('unicode-range')))return null;
    const src=/^url\((https:\/\/fonts\.gstatic\.com\/s\/montserrat\/v\d{1,4}\/[A-Za-z0-9_-]{1,240}\.woff2)\)\s+format\('woff2'\)$/.exec(fields.get('src')??'');
    if(!src)return null;
    urls.add(src[1]);
  }
  return urls.size?urls:null;
}
