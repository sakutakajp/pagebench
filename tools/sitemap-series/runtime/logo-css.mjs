// Frozen site f58beefdfb868f1c7aa51dc36fb3085690707301, I18nLogoText.vue
// blob 9d68fe99cdca00762e5e927ffb4902f04a5d408b. Never resolve a browser-supplied alternative.
import parse5 from '../../quoted-source/vendor/parse5/lib/index.js';
import {documentFor} from '../target.mjs';

export const logoURL='https://fonts.googleapis.com/css2?family=Montserrat:wght@800&display=swap';
export const fontHost='fonts.gstatic.com';
export const siteOrigin='https://staging.hirameki.dev';
export const maxFont=256*1024;
const fontPattern=/^https:\/\/fonts\.gstatic\.com\/s\/montserrat\/v[0-9]{1,4}\/[A-Za-z0-9_-]{1,240}\.woff2$/;
export const fontURL=url=>typeof url==='string' && fontPattern.exec(url)?.[0]===url;
export const maxSheet=65536;
export const policyTag='EN_SPIN_DECLARED_MONTSERRAT_800_WOFF2_V1';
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
    if(!fontURL(src[1]))return null;
    urls.add(src[1]);
  }
  return urls.size?urls:null;
}

const permits=new WeakMap();
export const fontTicket=Symbol('font-operation');
// A transport permit is derived only from the CSS response of this broker and
// its later release. No browser message can provide a candidate URL list.
export class DeliveredLogo {
  #page; #css; #declared; #released=false; #issued=false;
  constructor(page){this.#page=page}
  received(op,response){
    if(this.#css||!logoPage(this.#page)||op.kind!=='LOGO_CSS'||op.url!==logoURL||
      op.type!=='Stylesheet'||op.method!=='GET'||response.responseCode!==200||
      response.mime!=='text/css'||!Number.isSafeInteger(response.bytes)||response.bytes<=0||
      response.bytes>maxSheet||typeof response.body!=='string'||response.body.length!==4*Math.ceil(response.bytes/3))throw Error('STYLE_DOCUMENT');
    const body=Buffer.from(response.body,'base64');
    if(body.length!==response.bytes||body.toString('base64')!==response.body)throw Error('STYLE_DOCUMENT');
    this.#declared=fontURLs(body);
    if(!this.#declared)throw Error('STYLE_DOCUMENT');
    this.#css={handle:op.handle,network:op.network};
  }
  classification(url){
    return !this.#css?'NO_CSS_REPLY':this.#declared.has(url)?'DECLARED_WOFF2':'NOT_DECLARED';
  }
  release(handle,network){
    if(!this.#css||this.#css.handle!==handle||this.#css.network!==network||this.#released)throw Error('PERMIT_STATE');
    this.#released=true;
  }
  check(op){
    if(!this.#released||!this.#declared?.has(op.url)||!fontURL(op.url)||
       op.kind!=='LOGO_FONT'||op.type!=='Font'||op.method!=='GET')throw Error('SCOPE');
  }
  ticket(op){
    this.check(op);
    if(this.#issued)throw Error('REPLAY');
    this.#issued=true;
    const token=Object.freeze({});
    permits.set(token,{page:this.#page,url:op.url,handle:op.handle,network:op.network,used:false});
    return token;
  }
}
export function consumeFont(token,page,op){
  const v=permits.get(token);
  if(!v||v.used||v.page!==page||v.url!==op.url||v.handle!==op.handle||v.network!==op.network)throw Error('SCOPE');
  v.used=true;
}
export function socketFont(token,page,url,begin=false){
  const v=permits.get(token);
  if(!v?.used||v.page!==page||v.url!==url)return false;
  if(begin){if(v.socket)return false;v.socket=true;}
  return v.socket===true;
}
export function validFontBytes(bytes){
  if(!Buffer.isBuffer(bytes)||bytes.length<49||bytes.length>maxFont||
    bytes.toString('latin1',0,4)!=='wOF2'||bytes.readUInt32BE(8)!==bytes.length||
    ![0x00010000,0x4f54544f].includes(bytes.readUInt32BE(4))||
    !bytes.readUInt16BE(12)||bytes.readUInt16BE(12)>128||bytes.readUInt16BE(14)!==0||
    bytes.readUInt32BE(16)<12||bytes.readUInt32BE(16)>2*1024*1024||
    bytes.readUInt32BE(36)>2*1024*1024||
    !bytes.readUInt32BE(20)||bytes.readUInt32BE(20)>bytes.length-48)throw Error('MIME');
}
