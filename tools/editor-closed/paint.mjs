import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {selectPage} from '../sitemap-series/target.mjs';
import {read} from './fixture.mjs';
const codes=['DEPENDENCY','TRACE_OWNER','TRACE_FCP','TRACE_LCP','FRAME_STREAM','FRAME_TAIL','FRAME_ENCODING',
  'JPEG_DECODE','FRAME_DIMENSIONS','REFERENCE','READ','EARLY','SIZE','BASELINE','NAV_MISSING','NAV_DUPLICATE',
  'NAV_FRAME','NAV_LOADER','NAV_BOUNDARY','LH_PROCESS','LH_ORIGIN','LH_FCP','LH_LCP'];
function need(v,k){if(!v)throw Error(k);}
const req=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
let jpeg,tp;
export function sample(raw){
  let im;
  try{im=jpeg.decode(raw,{useTArray:true,tolerantDecoding:false,maxResolutionInMP:2,maxMemoryUsageInMB:32});}
  catch{throw Error('JPEG_DECODE');}
  const {width:w,height:h,data}=im;
  need(w>=160&&w<=1024&&Math.abs(h-w*823/412)<=2,'FRAME_DIMENSIONS');
  const bins=[];
  for(let row=0;row<3;row++)for(let col=0;col<4;col++){
    for(let y=0;y<3;y++)for(let x=0;x<3;x++){
      const left=32+12+24*col+7*x+1,top=320+12+24*row+7*y+1;
      let sum=0,n=0;
      for(let j=Math.ceil(top*h/823);j<Math.ceil((top+7)*h/823);j++)
        for(let i=Math.ceil(left*w/412);i<Math.ceil((left+7)*w/412);i++){
          sum+=255-Math.max(...data.subarray(4*(w*j+i),4*(w*j+i)+3));n++;
        }
      need(n>0,'FRAME_DIMENSIONS');bins.push(Math.round(sum/n));
    }
  }
  return {w,h,bins};
}
export function matches(a,b){
  need(a?.w===b?.w&&a?.h===b?.h,'FRAME_DIMENSIONS');
  for(const e of [a,b])need(Array.isArray(e.bins)&&e.bins.length===108&&e.bins.every(x=>Number.isInteger(x)&&x>=0&&x<=255),'BASELINE');
  for(let i=0;i<108;i+=9){
    let d=0;for(let j=i;j<i+9;j++)d+=Math.abs(a.bins[j]-b.bins[j]);
    if(d>9*255*0.045)return false;
  }
  return true;
}
function bytes(e){
  const s=e.args?.snapshot;need(typeof s==='string'&&s.length>0&&s.length<=2000000,'FRAME_ENCODING');
  const b=Buffer.from(s,'base64');need(b.toString('base64')===s,'FRAME_ENCODING');return b;
}
export function analyze({trace,frame,loader,base},mode){
  const events=trace?.traceEvents;
  need(Array.isArray(events),'TRACE_OWNER');
  // As in the standard audit: count the document globally before binding its frame and loader.
  const doc=selectPage(49).url;
  const starts=events.filter(e=>e.name==='navigationStart');
  const exact=starts.filter(e=>e.args?.data?.documentLoaderURL===doc);
  need(exact.length,'NAV_MISSING');
  need(exact.length===1,'NAV_DUPLICATE');
  const [nav]=exact;
  need(typeof frame==='string'&&frame.length&&nav.args.frame===frame,'NAV_FRAME');
  need(typeof loader==='string'&&loader.length&&nav.args.data.navigationId===loader,'NAV_LOADER');
  // Filmstrip events have no document ID. Never truncate a replacement navigation to get a pass.
  need(Number.isFinite(nav.ts)&&starts.every(e=>e===nav||e.args?.frame!==frame||
    (Number.isFinite(e.ts)&&e.ts<nav.ts)),'NAV_BOUNDARY');
  need(events.every(e=>e.name!=='FrameCommittedInBrowser'||e.args?.data?.frame!==frame||
    (Number.isFinite(e.ts)&&(e.ts<nav.ts||e.args.data.url===doc))),'NAV_BOUNDARY');
  const own=events.filter(e=>e.ts>nav.ts&&e.args?.frame===frame);
  const fcp=own.filter(e=>e.name==='firstContentfulPaint');
  need(fcp.length===1&&(!Object.hasOwn(fcp[0].args.data??{},'navigationId')||fcp[0].args.data.navigationId===loader),'TRACE_FCP');
  const lc=own.filter(e=>tp.isLCPEvent(e)).sort((a,b)=>a.ts-b.ts);
  need(lc.length&&lc.every(e=>e.args.data?.navigationId===loader),'TRACE_LCP');
  const {lcp}=tp.computeValidLCPAllFrames(lc,nav,frame);
  need(lc.includes(lcp)&&lcp.ts>=fcp[0].ts&&Number.isFinite(lcp.args.data.size)&&lcp.args.data.size>0,'TRACE_LCP');
  // Use the same pinned processing as the standard audit, on the entire sealed trace.
  let processed,metrics;
  try{processed=tp.processTrace(trace);}catch{throw Error('LH_PROCESS');}
  need(processed.mainFrameInfo.frameId===frame&&processed.timeOriginEvt===nav,'LH_ORIGIN');
  try{metrics=tp.processNavigation(processed);}catch{throw Error('LH_PROCESS');}
  need(metrics.firstContentfulPaintEvt===fcp[0],'LH_FCP');
  need(metrics.largestContentfulPaintEvt===lcp,'LH_LCP');
  const film=events.filter(e=>e.name==='Screenshot');
  need(film.every(e=>Number.isFinite(e.ts)),'FRAME_STREAM');
  const shots=film.filter(e=>e.ts>nav.ts).sort((a,b)=>a.ts-b.ts),last=shots.at(-1);
  need(last&&shots.length<=80&&last.ts>=lcp.ts&&Number.isSafeInteger(last.pid)&&Number.isSafeInteger(last.tid)&&
    shots.every((e,i)=>e.cat==='disabled-by-default-devtools.screenshot'&&e.pid===last.pid&&e.tid===last.tid&&
      (Object.hasOwn(e,'id')||Object.hasOwn(e.args??{},'source_id'))&&e.args?.source_id===last.args?.source_id&&(!i||e.ts>shots[i-1].ts)),'FRAME_STREAM');
  need(!events.some(e=>e.ts>=last.ts&&['Layout','Paint','LayoutShift'].includes(e.name)&&
    (e.args?.frame??e.args?.data?.frame??e.args?.beginData?.frame??frame)===frame),'FRAME_TAIL');
  const a=sample(bytes(last));
  if(mode==='reference'){
    for(let i=0;i<108;i+=9){const g=a.bins.slice(i,i+9);need(Math.max(...g)>40&&Math.max(...g)-Math.min(...g)>20,'REFERENCE');}
    return a;
  }
  if(mode==='late')need(shots.slice(0,-1).some(e=>e.ts>=fcp[0].ts&&matches(base,sample(bytes(e)))),'EARLY');
  return {w:a.w,h:a.h,match:matches(base,a)};
}
export async function deps(){
  try{jpeg=req('jpeg-js');tp=(await import(pathToFileURL(req.resolve('lighthouse/core/lib/tracehouse/trace-processor.js')))).TraceProcessor;}
  catch{throw Error('DEPENDENCY');}
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
  try{
    if(process.argv[2]==='expression')process.stdout.write('('+read.toString()+')()');
    else{
      await deps();let n=0;const chunks=[];
      for await(const b of process.stdin){n+=b.length;need(n<=40*1024*1024,'SIZE');chunks.push(b);}
      process.stdout.write(JSON.stringify(analyze(JSON.parse(Buffer.concat(chunks)),process.argv[2])));
    }
  }catch(e){const i=codes.indexOf(e.message);process.exitCode=i<0?1:40+i;}
}
