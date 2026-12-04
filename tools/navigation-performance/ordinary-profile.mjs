import {checkPaint} from './profile.mjs';
import {verifySource} from './source.mjs';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {documentFor} from '../sitemap-series/target.mjs';
import {readExistingHeading} from '../sitemap-series/witness.mjs';
import {controlsFor,verifyLimit,fieldPatch,readOrdinary,verifyOrdinary} from './ordinary-document.mjs';
import {matchDocument,physicalViewport} from './witness.mjs';

export const series='STAGING_BROKERED_MOBILE_ORDINARY_DOCUMENT_V1';
const bytes=readFileSync(new URL('ordinary-routes.json',import.meta.url));
const hash=x=>createHash('sha256').update(x).digest('hex');
if (hash(bytes)!=='532c419d3a0af6e8df3954d8d9bd617869cdcdfe18d1ec72268110cb8168aa77') throw Error('NAV_PIN');
const routes=JSON.parse(bytes);
export function route(page) {
  const spec=routes[page.index];
  if(!spec || spec.url!==documentFor(page)) throw Error('NAV_ROUTE');
  return structuredClone(spec);
}
// Run as the expression in the original read_presentation call. No extra browser command.
export function expression(page) {
  const spec=route(page);
  const {index,url,heading,placeholder,rows,resultSelector,initial,marker,method}=spec;
  const pub={index,url,heading,placeholder,rows,resultSelector,initial,marker,method};
  return '(()=>{'+[matchDocument,physicalViewport,controlsFor,verifyLimit,fieldPatch,readOrdinary,readExistingHeading].map(f=>f.toString()).join('\n')+
    ';const spec='+JSON.stringify(pub)+';const ordinary=readOrdinary(window,spec,matchDocument,physicalViewport);if(ordinary.state!=="READ")return {state:"REJECT"};'+
    'const h=readExistingHeading();if(h.state!=="READ"||h.text!==spec.heading||h.documentURL!==spec.url)return {state:"REJECT"};'+
    'return {...h,navigationView:ordinary};})()';
}
export async function auditNavigation(input,page) {
  const spec=route(page);
  // Never interpolate reported values. The existing audit validates original HTML and owner,
  // delivery/ACK/terminal, allowlist, frame, log, trace and pinned Lighthouse scoring.
  const {audit}=await import('../sitemap-series/runtime/audit.mjs');
  verifySource(Buffer.from(input.originalHTML,'base64'),spec,input.operations);
  verifyOrdinary(input.trace,input.frame,input.loader,spec,input.existingDocument.navigationView,checkPaint);
  const result=await audit(input,page);
  return {...result,navigation:{series,marker:spec.marker,viewport:'INITIAL_412_823',functional:'NOT_VERIFIED_LIVE'}};
}
