// All JPEGs and registered glyph masks die with this process. Only private controller pipes
// receive digests of public synthetic crops; the workflow prints dimensions and case labels.
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
const lh=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const jpeg=lh('jpeg-js');
import {pathToFileURL} from 'node:url';
const {TraceProcessor}=await import(pathToFileURL(lh.resolve('lighthouse/core/lib/tracehouse/trace-processor.js')));
const must=(ok)=>{if(!ok)throw Error('FRAME');};
export function frameBytes(trace,{url,frame,loader}) {
  const timeline=trace.traceEvents;
  must(Array.isArray(timeline)&&frame&&loader);
  const starts=timeline.filter(e=>e.name==='navigationStart'&&e.args?.frame===frame);
  must(starts.length===1&&starts[0].args.data?.navigationId===loader&&starts[0].args.data.documentLoaderURL===url);
  const origin=starts[0].ts;
  const relevant=timeline.filter(e=>e.args?.frame===frame&&e.ts>origin);
  const fcp=relevant.filter(e=>e.name==='firstContentfulPaint');
  must(fcp.length===1 && (!Object.hasOwn(fcp[0].args.data??{},'navigationId')||fcp[0].args.data.navigationId===loader));
  const candidates=relevant.filter(e=>TraceProcessor.isLCPEvent(e)).sort((a,b)=>a.ts-b.ts);
  must(candidates.every(e=>e.args.data?.navigationId===loader));
  const {lcp}=TraceProcessor.computeValidLCPAllFrames(candidates,starts[0],frame);
  must(candidates.includes(lcp)&&lcp.ts>=fcp[0].ts&&Number.isFinite(lcp.args.data.size)&&lcp.args.data.size>0);
  const shots=timeline.filter(e=>e.name==='Screenshot'&&e.ts>origin).sort((a,b)=>a.ts-b.ts);
  const last=shots.at(-1);
  must(shots.length<=80&&last&&last.ts>=lcp.ts&&Number.isSafeInteger(last.pid)&&Number.isSafeInteger(last.tid)&&
    shots.every((e,i)=>e.cat==='disabled-by-default-devtools.screenshot'&&e.pid===last.pid&&e.tid===last.tid&&
      (Object.hasOwn(e,'id')||Object.hasOwn(e.args??{},'source_id'))&&e.args?.source_id===last.args?.source_id&&
      (!i||shots[i-1].ts<e.ts)));
  must(!timeline.some(e=>e.ts>=last.ts&&['Layout','LayoutShift','Paint'].includes(e.name)&&
    (e.args?.frame??e.args?.data?.frame??e.args?.beginData?.frame??frame)===frame));
  const encoded=last.args.snapshot;
  must(typeof encoded==='string'&&encoded.length>0&&encoded.length<=2000000);
  const bytes=Buffer.from(encoded,'base64');must(bytes.toString('base64')===encoded);
  return bytes;
}
export function sample(bytes,boxes) {
  const {width,height,data}=jpeg.decode(bytes,{useTArray:true,tolerantDecoding:false,maxResolutionInMP:2,maxMemoryUsageInMB:32});
  must(width>=160&&width<=1024&&height>=300&&Math.abs(height-width*823/412)<=2&&boxes.length>=3&&boxes.length<=5);
  const masks=boxes.map(box=>{
    must(box.length===4&&box.every(Number.isFinite));
    const [x,y,w,h]=box;
    must(x>=0&&y>=0&&w>=8&&h>=8&&x+w<=412&&y+h<=823);
    const bits=[];let ink=0;
    for(let j=Math.ceil(y*height/823);j<Math.floor((y+h)*height/823);j++){
      for(let i=Math.ceil(x*width/412);i<Math.floor((x+w)*width/412);i++){
        const k=4*(width*j+i),value=(54*data[k]+183*data[k+1]+19*data[k+2])>>8;
        const bit=Number(value<144);bits.push(bit);ink+=bit;
      }
    }
    return ink>=4&&bits.length-ink>=4?createHash('sha256').update(Uint8Array.from(bits)).digest('hex'):null;
  });
  return {width,height,masks};
}
export function proveFinal(trace,owner,boxes) {
  return sample(frameBytes(trace,owner),boxes);
}
export function corroborates(a,b){
  return a.width===b.width&&a.height===b.height&&a.masks.length>=3&&a.masks.length<=5&&b.masks.length===a.masks.length&&
    a.masks.every((h,i)=>typeof h==='string'&&/^[a-f0-9]{64}$/.test(h)&&h===b.masks[i]);
}
export function mutateLast(bytes,kind){
  const image=jpeg.decode(bytes,{useTArray:true,tolerantDecoding:false,maxResolutionInMP:2,maxMemoryUsageInMB:32});
  for(let y=0;y<image.height;y++)for(let x=0;x<image.width;x++){
    const k=4*(image.width*y+x);
    const v=kind==='blank'?255:(x+y)%12<6?20:239;
    image.data[k]=image.data[k+1]=image.data[k+2]=v;
  }
  return jpeg.encode(image,85).data.toString('base64');
}
