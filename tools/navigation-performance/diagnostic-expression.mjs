// Diagnostic variant of profile.expression for the visible memory control alone.
import {createHash} from 'node:crypto';
import {selectPage} from '../sitemap-series/target.mjs';
import {readExistingHeading} from '../sitemap-series/witness.mjs';
import {route} from './profile.mjs';
import {matchDocument,physicalViewport} from './witness.mjs';
const {index,url,heading,placeholder,rows,resultSelector,initial,marker}=route(selectPage(196));
// Tag only existing throw sites in the exact pinned function. No second DOM read.
const viewport=physicalViewport.toString();
const labels=['PROFILE','DOCUMENT_SURFACE','VISIBILITY','ANCESTOR_STYLE','RECT','CLIP_X','CLIP_Y','HIT',
  'TEXT_COLOR','RANGE','TEXT_COUNT','PLACEHOLDER','AREA_SIZE','PLACEHOLDER_CROP','GENERATED_PAINT','IMAGE','OVERLAP','CROP_COUNT'];
if(createHash('sha256').update(viewport).digest('hex')!=='f016a642197a7e3f3d71097e97131f47c25272d868b978e2fd5c27b769714c4a')
  throw Error('WITNESS_PIN');
// Only the existing first rejected rectangle pair is projected. The width and height
// are the intersection, rounded up to quarter CSS pixels; absolute positions stay private.
function describePair(element, box, rect, nodes) {
  const result=nodes.results[0], target=box.el, targetRect=box.rect;
  const role=el=>el===nodes.heading?'HEADING':el===nodes.area?'INPUT':el===result?'RESULT':
    el===nodes.area.parentElement?'INPUT_WRAP':el===result.parentElement?'RESULT_WRAP':'OTHER';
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
let i=0;
const tagged=viewport.replace(/\bfail\(\);/g,()=>{
  const label=labels[i++];
  const observe=label==='OVERLAP'?'try{pair=describePair(e,b,rect,nodes);}catch{pair=null;}':'';
  return '{detail='+JSON.stringify(label)+';'+observe+'fail();}';
});
if(i!==labels.length)throw Error('WITNESS_PIN');
function read(spec) {
  let nodes,crops;
  try {nodes=matchDocument(document,spec);} catch {return {state:'REJECT',phase:'DOCUMENT'};}
  try {crops=physicalViewport(window,nodes);} catch {return {state:'REJECT',phase:'VIEWPORT',detail,...(pair?{pair}:{})};}
  const h=readExistingHeading();
  if(h.state!=='READ'||h.text!==spec.heading||h.documentURL!==spec.url)return {state:'REJECT',phase:'HEADING'};
  return {...h,navigationView:{state:'READ',marker:spec.marker,functional:'NOT_VERIFIED_LIVE',crops}};
}
process.stdout.write("(()=>{let detail=null,pair=null;"+[describePair,matchDocument,tagged,readExistingHeading,read].map(f=>f.toString()).join('\n')+
  ';return read('+JSON.stringify({index,url,heading,placeholder,rows,resultSelector,initial,marker})+');})()');
