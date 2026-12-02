import {verifySource} from './source.mjs';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
import {documentFor} from '../sitemap-series/target.mjs';
import {readExistingHeading} from '../sitemap-series/witness.mjs';
import {matchDocument,physicalViewport,inspect} from './witness.mjs';

export const series='STAGING_BROKERED_MOBILE_NAVIGATION_RENDER_ONLY_V1';
const bytes=readFileSync(new URL('routes.json',import.meta.url));
const hash=x=>createHash('sha256').update(x).digest('hex');
if (hash(bytes)!=='156a24cef555b0d946a6b3a3d2d000b4d7ba3acb8fa581cee855a787536ac6ba') throw Error('NAV_PIN');
const routes=JSON.parse(bytes);
export function route(page) {
  const spec=routes[page.index];
  if(!spec || spec.url!==documentFor(page)) throw Error('NAV_ROUTE');
  return structuredClone(spec);
}
// Run as the expression in the original read_presentation call. No extra browser command.
export function expression(page,explain=false) {
  const spec=route(page);
  const {index,url,heading,placeholder,rows,resultSelector,initial,marker}=spec;
  const publicExpected={index,url,heading,placeholder,rows,resultSelector,initial,marker};
  return '(()=>{'+[matchDocument,physicalViewport,inspect,readExistingHeading].map(f=>f.toString()).join('\n')+
    ';const spec='+JSON.stringify(publicExpected)+';const explain='+JSON.stringify(explain===true)+';const nav=inspect(window,spec,explain);if(nav.state!=="READ")return nav;'+
    'const reject=reason=>explain?{state:"REJECT",reason}:{state:"REJECT"};const h=readExistingHeading();'+
    'if(h.state!=="READ")return reject(({COUNT:"HEADING_COUNT",INVISIBLE:"HEADING_INVISIBLE",FONT_STATE:"HEADING_FONTS",TEXT_BOUND:"HEADING_BOUND"})[h.state]??"HEADING_OTHER");'+
    'if(h.text!==spec.heading)return reject("HEADING_TEXT");if(h.documentURL!==spec.url)return reject("HEADING_URL");'+
    'return {...h,navigationView:nav};})()';
}
const parentRoot=fileURLToPath(new URL('../sitemap-series/campaign.py',import.meta.url));
import {realpathSync} from 'node:fs';
import {dirname,join} from 'node:path';
const requireLH=createRequire(join(dirname(realpathSync(parentRoot)),'../lighthouse-once/package.json'));
const jpeg=requireLH('jpeg-js');

export function checkPaint(trace,frame,loader,spec,view) {
  const bad=()=>{throw Error('NAV_PAINT');};
  if (!view || Object.keys(view).sort().join(',')!=='crops,functional,marker,state' ||
      view.state!=='READ'||view.marker!==spec.marker||view.functional!=='NOT_VERIFIED_LIVE' ||
      !Array.isArray(view.crops)||view.crops.length<spec.initial.length+2||view.crops.length>96) bad();
  const events=trace.traceEvents;
  const nav=events.filter(e=>e.name==='navigationStart'&&e.args?.frame===frame&&
    e.args?.data?.navigationId===loader&&e.args.data.documentLoaderURL===spec.url);
  if(nav.length!==1) bad();
  const shots=events.filter(e=>e.name==='Screenshot'&&Number.isFinite(e.ts)&&e.ts>nav[0].ts).sort((a,b)=>a.ts-b.ts);
  const last=shots.at(-1);
  // In a cold single-page context demand one compositor stream. Never fall back to a better-looking earlier frame.
  if (!last || !shots.every(e=>e.cat==='disabled-by-default-devtools.screenshot' &&
        (Object.hasOwn(e,'id') || Object.hasOwn(e.args??{},'source_id'))) || !Number.isSafeInteger(last.pid)||!Number.isSafeInteger(last.tid)||
      !shots.every(e=>e.pid===last.pid&&e.tid===last.tid&&e.args?.source_id===last.args?.source_id)||
      !events.some(e=>e.name==='firstContentfulPaint'&&e.args?.frame===frame&&e.ts>=nav[0].ts&&e.ts<=last.ts) ||
      events.some(e=>e.ts>last.ts && ['Layout','Paint','LayoutShift'].includes(e.name) &&
         (e.args?.frame??e.args?.data?.frame??e.args?.beginData?.frame??frame)===frame)) bad();
  const encoded=last.args?.snapshot;
  if(typeof encoded!=='string'||!encoded.length||encoded.length>2*1024*1024) bad();
  const raw=Buffer.from(encoded,'base64');
  if(raw.toString('base64')!==encoded) bad();
  let image;
  try { image=jpeg.decode(raw,{useTArray:true,maxResolutionInMP:2,maxMemoryUsageInMB:32,tolerantDecoding:false}); } catch { bad(); }
  const {width,height,data}=image;
  if(width<160 || height<300 || Math.abs(height-width*823/412)>2) bad();
  for (const box of view.crops) {
    if(!Array.isArray(box)||box.length!==4||!box.every(Number.isFinite))bad();
    const [l,t,r,b]=box;
    if(l<0||t<0||r>412||b>823||r<=l||b<=t)bad();
    const x0=Math.ceil(l*width/412),x1=Math.floor(r*width/412),y0=Math.ceil(t*height/823),y1=Math.floor(b*height/823);
    if(x1-x0<2||y1-y0<2)bad();
    // Require a repeatable foreground/background contrast inside each text run and
    // inside the textarea placeholder line, excluding its border. Never export pixels.
    const histogram=new Uint32Array(256);
    for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
      const n=4*(y*width+x);
      histogram[(54*data[n]+183*data[n+1]+19*data[n+2])>>8]++;
    }
    let lo=0,hi=255,a=0,z=0;
    const minimum=Math.max(2,Math.ceil((x1-x0)*(y1-y0)*0.015));
    while(lo<255 && (a+=histogram[lo])<minimum)lo++;
    while(hi>0 && (z+=histogram[hi])<minimum)hi--;
    if(hi-lo<18)throw Error('NAV_CONTRAST');
  }
}
export async function auditNavigation(input,page) {
  const spec=route(page);
  // Never interpolate reported values. The existing audit validates original HTML and owner,
  // delivery/ACK/terminal, allowlist, frame, log, trace and pinned Lighthouse scoring.
  const {audit}=await import('../sitemap-series/runtime/audit.mjs');
  verifySource(Buffer.from(input.originalHTML,'base64'),spec,input.operations);
  checkPaint(input.trace,input.frame,input.loader,spec,input.existingDocument.navigationView);
  const result=await audit(input,page);
  return {...result,navigation:{series,marker:spec.marker,viewport:'INITIAL_412_823',functional:'NOT_VERIFIED_LIVE'}};
}
