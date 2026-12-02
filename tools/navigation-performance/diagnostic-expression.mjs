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
let i=0;
const tagged=viewport.replace(/\bfail\(\);/g,()=>'{detail='+JSON.stringify(labels[i++])+';fail();}');
if(i!==labels.length)throw Error('WITNESS_PIN');
function read(spec) {
  let nodes,crops;
  try {nodes=matchDocument(document,spec);} catch {return {state:'REJECT',phase:'DOCUMENT'};}
  try {crops=physicalViewport(window,nodes);} catch {return {state:'REJECT',phase:'VIEWPORT',detail};}
  const h=readExistingHeading();
  if(h.state!=='READ'||h.text!==spec.heading||h.documentURL!==spec.url)return {state:'REJECT',phase:'HEADING'};
  return {...h,navigationView:{state:'READ',marker:spec.marker,functional:'NOT_VERIFIED_LIVE',crops}};
}
process.stdout.write("(()=>{let detail=null;"+[matchDocument,tagged,readExistingHeading,read].map(f=>f.toString()).join('\n')+
  ';return read('+JSON.stringify({index,url,heading,placeholder,rows,resultSelector,initial,marker})+');})()');
