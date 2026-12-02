import parse5 from '../quoted-source/vendor/parse5/lib/index.js';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {documentFor} from './target.mjs';

const file=readFileSync(new URL('plans/headings.json',import.meta.url));
const hash=data=>createHash('sha256').update(data).digest('hex');
if(hash(file)!=='ad0d042df225bd24527f78c56379d04e37dd9055397314f403b8504d3d4fbf17')throw Error('HEADING_PIN');
const expected=JSON.parse(file).records;
const normalize=s=>s.replace(/[\t\n\r\f ]+/g,' ').replace(/^ | $/g,'');
const need=(ok,reason)=>{if(!ok)throw Error(reason)};
const attr=(node,name)=>node.attrs?.find(a=>a.name===name)?.value;
export function htmlProof(page,bytes) {
  const url=documentFor(page), locale=new URL(url).pathname.split('/')[1]||'en';
  need(Buffer.isBuffer(bytes)&&bytes.length>0&&bytes.length<=262144,'HTML_LIMIT');
  const xml=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  const tree=parse5.parse(xml,{scriptingEnabled:true,onParseError:e=>need(e.code==='missing-doctype','HTML_SHAPE')});
  const html=tree.childNodes.find(x=>x.tagName==='html');
  need(html && attr(html,'lang')===locale,'HTML_LOCALE');
  const headings=[],canonicals=[],initialResults=[];
  let count=0;
  function visit(n,withinHeading,head,depth) {
    need(++count<=32768 && depth<=128,'HTML_LIMIT');
    if(n.tagName==='template'||n.tagName==='script'||n.tagName==='style'||n.tagName==='noscript'||
       attr(n,'hidden')!==undefined||attr(n,'inert')!==undefined) return '';
    if(n.tagName==='base' && attr(n,'href')!==undefined)throw Error('HTML_BASE');
    if(head && n.tagName==='link' && attr(n,'rel')?.toLowerCase().split(/\s+/).includes('canonical'))canonicals.push(attr(n,'href'));
    if(n.nodeName==='#text')return withinHeading?n.value:'';
    if(n.tagName==='br')return withinHeading?' ':'';
    if (page.index===194 && attr(n,'id')==='p-generator-result') initialResults.push(n);
    const heading=n.tagName==='h1';
    const text=(n.childNodes??[]).map(c=>visit(c,heading||withinHeading,head||n.tagName==='head',depth+1)).join('');
    if(heading)headings.push(normalize(text));
    return withinHeading?text:'';
  }
  visit(html,false,false,0);
  if (page.index===194) {
    const [p]=initialResults, panel=p?.parentNode?.parentNode;
    const copies=panel?.childNodes?.filter(n=>n.tagName==='button');
    const inAncestor=(node, predicate)=>{
      for (let a=node?.parentNode; a; a=a.parentNode) if (predicate(a)) return true;
      return false;
    };
    need(inAncestor(panel,n=>n.tagName==='div' && (attr(n,'class')||'').split(/\s+/).includes('prose')) &&
      inAncestor(panel,n=>n.tagName==='main' && attr(n,'id')==='main-content') && initialResults.length===1 && p.tagName==='p' && attr(p,'aria-label')==='生成されたパスワード' &&
      p.childNodes.length===1 && p.childNodes[0].value?.trim()==='生成待ちです。' &&
      copies?.length===1 && attr(copies[0],'disabled')!==undefined && copies[0].childNodes.length===1 &&
      copies[0].childNodes[0].value?.trim()==='コピー','RENDER_WITNESS');
  }
  const advertised='https://hirameki.dev'+new URL(url).pathname;
  need(canonicals.length<=1&&canonicals.every(v=>v===url||v===advertised),'HTML_CANONICAL');
  const expectedHash=expected[page.index].heading_sha256;
  need(headings.length===1&&headings[0].length<=256&&hash(headings[0])===expectedHash,'HTML_HEADING');
  return {locale,heading:expectedHash,documentDigest:hash(bytes),canonical:canonicals.length?'EXACT_SOURCE_PATH':'ABSENT'};
}
export function renderProof(page,html,dom,platformFonts) {
  need(dom && dom.state==='READ' && dom.fontsSettled===true && dom.documentURL===documentFor(page) && dom.lang===html.locale &&
       typeof dom.text==='string' && dom.text.length<=256 &&
       hash(normalize(dom.text))===html.heading && html.heading===expected[page.index].heading_sha256,'RENDER_WITNESS');
  need(Array.isArray(platformFonts)&&platformFonts.length>=1&&platformFonts.length<=32 &&
       platformFonts.every(f=>Number.isInteger(f.glyphCount)&&f.glyphCount>=0&&f.glyphCount<=1024&&
       typeof f.isCustomFont==='boolean'&&typeof f.postScriptName==='string'&&f.postScriptName.length>0) &&
       platformFonts.some(f=>f.glyphCount>0),'RENDER_GLYPHS');
  const proof = {template:expected[page.index].kind,locale:html.locale,heading:html.heading};
  const calculator = {166:'DISCOUNT_1000_AT_0',170:'PERCENTAGE_1000_AT_0'}[page.index];
  need(dom.calculator === calculator,'RENDER_WITNESS');
  if (calculator) proof.calculator = calculator;
  const tool = page.index===194 ? 'PASSWORD_INITIAL_GENERATED' : undefined;
  need(dom.tool===tool,'RENDER_WITNESS');
  if (tool) proof.tool=tool;
  return proof;
}
