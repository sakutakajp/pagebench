import {proveFinal,frameBytes,sample,corroborates,mutateLast} from './paint.mjs';
import {route} from './fixture.mjs';
const idx=Number(process.argv[2]),url=route(idx).url, chunks=[];let size=0;
for await(const b of process.stdin){size+=b.length;if(size>40*1024*1024)throw Error('SIZE');chunks.push(b);}
const {trace,frame,loader,boxes,baseline}=JSON.parse(Buffer.concat(chunks));
const owner={url,frame,loader}, actual=proveFinal(trace,owner,boxes);
if(['blank','pattern','wrong','lostInput','lostMethod'].includes(process.argv[3])){
  const fcp=trace.traceEvents.find(e=>e.name==='firstContentfulPaint'&&e.args.frame===frame&&e.ts>
    trace.traceEvents.find(n=>n.name==='navigationStart'&&n.args.frame===frame).ts);
  const shots=trace.traceEvents.filter(e=>e.name==='Screenshot'&&e.ts>=fcp.ts).sort((a,b)=>a.ts-b.ts);
  if(shots.length>80||!baseline||!shots.slice(0,-1).some(s=>{
    const raw=Buffer.from(s.args.snapshot,'base64');
    if(raw.length>1500000||raw.toString('base64')!==s.args.snapshot)throw Error('EARLY_FRAME');
    return corroborates(baseline,sample(raw,boxes));
  }))throw Error('NO_GOOD_PREDECESSOR');
}
if(process.argv[3]==='flow'){
  if(actual.masks.some(k=>k===null))throw Error('NO_INK');
  const bytes=frameBytes(trace,owner);
  const last=trace.traceEvents.filter(e=>e.name==='Screenshot').sort((a,b)=>a.ts-b.ts).at(-1);
  // Add an explicitly synthetic last frame after the good frame, at the exact JPEG dimensions
  // returned by this Chrome. Do not publish, replace or mutate the original captured trace.
  for(const kind of ['blank','pattern']){
    const extra={...last,ts:last.ts+1,args:{...last.args,snapshot:mutateLast(bytes,kind)}};
    if(corroborates(actual,proveFinal({traceEvents:[...trace.traceEvents,extra]},owner,boxes)))throw Error('LATE_COVER');
  }
}
process.stdout.write(JSON.stringify(actual));
