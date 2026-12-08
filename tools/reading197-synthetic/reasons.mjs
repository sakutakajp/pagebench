// The fixed reason classifier is diagnostic only. The caller checks the original verdict independently.
import {createRequire} from 'node:module';
import {checkPaint} from '../navigation-performance/profile.mjs';
import {verifyOrdinary} from '../navigation-performance/ordinary-document.mjs';
const jpeg = createRequire(new URL('../lighthouse-once/package.json', import.meta.url))('jpeg-js');

function checkPaintWithReason(trace, frame, loader, spec, view, inspectFinal, report) {
  function bad(reason) {
    report?.(reason);
    throw Error('NAV_PAINT');
  }
  if (!view || Object.keys(view).sort().join(',')!=='crops,functional,marker,state' ||
      view.state!=='READ'||view.marker!==spec.marker||view.functional!=='NOT_VERIFIED_LIVE' ||
      !Array.isArray(view.crops)||view.crops.length<spec.initial.length+2||view.crops.length>96) bad('VIEW_CROPS');
  const events=trace.traceEvents;
  const nav=events.filter(e=>e.name==='navigationStart'&&e.args?.frame===frame&&
    e.args?.data?.navigationId===loader&&e.args.data.documentLoaderURL===spec.url);
  if(nav.length!==1) bad('NAV_COUNT');
  const shots=events.filter(e=>e.name==='Screenshot'&&Number.isFinite(e.ts)&&e.ts>nav[0].ts).sort((a,b)=>a.ts-b.ts);
  const last=shots.at(-1);
  // In a cold single-page context demand one compositor stream. Never fall back to a better-looking earlier frame.
  if (!last) bad('NO_SCREENSHOT');
  if (!shots.every(e=>e.cat==='disabled-by-default-devtools.screenshot' &&
      (Object.hasOwn(e,'id') || Object.hasOwn(e.args??{},'source_id')))) bad('SCREENSHOT_METADATA');
  if (!Number.isSafeInteger(last.pid) || !Number.isSafeInteger(last.tid)) bad('STREAM_ID');
  if (!shots.every(e=>e.pid===last.pid && e.tid===last.tid &&
      e.args?.source_id===last.args?.source_id)) bad('STREAM_CHANGED');
  if (!events.some(e=>e.name==='firstContentfulPaint' && e.args?.frame===frame &&
      e.ts>=nav[0].ts && e.ts<=last.ts)) bad('FCP_WINDOW');
  if (events.some(e=>e.ts>last.ts && ['Layout','Paint','LayoutShift'].includes(e.name) &&
      (e.args?.frame??e.args?.data?.frame??e.args?.beginData?.frame??frame)===frame)) bad('LATE_RENDER');
  const encoded=last.args?.snapshot;
  if(typeof encoded!=='string'||!encoded.length) bad('SNAPSHOT_MISSING');
  if(encoded.length>2*1024*1024) bad('SNAPSHOT_SIZE');
  const raw=Buffer.from(encoded,'base64');
  if(raw.toString('base64')!==encoded) bad('SNAPSHOT_ENCODING');
  let image;
  try { image=jpeg.decode(raw,{useTArray:true,maxResolutionInMP:2,maxMemoryUsageInMB:32,tolerantDecoding:false}); } catch { bad('JPEG_DECODE'); }
  const {width,height,data}=image;
  if(width<160 || height<300 || Math.abs(height-width*823/412)>2) bad('IMAGE_GEOMETRY');
  for (const box of view.crops) {
    if(!Array.isArray(box)||box.length!==4||!box.every(Number.isFinite))bad('CROP_FORMAT');
    const [l,t,r,b]=box;
    if(l<0||t<0||r>412||b>823||r<=l||b<=t)bad('CROP_BOUNDS');
    const x0=Math.ceil(l*width/412),x1=Math.floor(r*width/412),y0=Math.ceil(t*height/823),y1=Math.floor(b*height/823);
    if(x1-x0<2||y1-y0<2)bad('CROP_PIXELS');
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
  if(inspectFinal)inspectFinal(image);
}

export function closedFinalEvidence(input, spec) {
  return evaluateFinal(input, spec, true);
}

function evaluateFinal(input, spec, detail) {
  const unconfirmed = reason => detail ? 'FRAME_UNCONFIRMED ' + reason : 'FRAME_UNCONFIRMED';
  const reading = input.existingDocument?.pilot197;
  if (reading?.state !== 'READ') return 'DOM_UNCONFIRMED';
  const events = input.trace?.traceEvents;
  if (!Array.isArray(events)) return unconfirmed('TRACE_EVENTS');
  const nav = events.filter(e => e.name === 'navigationStart' && e.args?.frame === input.frame &&
    e.args?.data?.navigationId === input.loader && e.args.data.documentLoaderURL === spec.url);
  if (nav.length === 0) return unconfirmed('NAV_MISSING');
  if (nav.length !== 1) return unconfirmed('NAV_COUNT');
  if (!Number.isFinite(nav[0].ts)) return unconfirmed('NAV_TIME');
  if (events.some(e => e !== nav[0] &&
      e.name === 'navigationStart' && e.args?.frame === input.frame && e.ts >= nav[0].ts)) return unconfirmed('NAV_REPLACED');
  let paintReason = 'UNKNOWN';
  const paint = detail
    ? (...args) => checkPaintWithReason(...args, reason => { paintReason = reason; })
    : checkPaint;
  try {
    verifyOrdinary(input.trace, input.frame, input.loader, spec, reading, paint);
    return 'DOM_AND_LAST_FRAME_CHECKS_PASSED';
  } catch (error) {
    if (error.message === 'NAV_CONTRAST' || error.message === 'FIELD_COVER') return 'LAST_FRAME_REJECTED';
    if (error.message === 'FIELD_GEOMETRY') return unconfirmed('FIELD_GEOMETRY');
    if (error.message === 'FINAL_FRAME') return unconfirmed('FINAL_FRAME');
    return unconfirmed(paintReason);
  }
}
