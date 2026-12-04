// Closed controller only. No live broker, score writer or public data sink.
import {selectPage,documentFor} from '../sitemap-series/target.mjs';
import {matchDocument,physicalViewport} from './witness.mjs';
import {finalEvidence} from './reading197.mjs';
import {checkPaint} from './profile.mjs';
import {specFor,controlsFor,verifyLimit,fieldPatch,readOrdinary,verifyOrdinary} from './ordinary-document.mjs';
const [mode,rawIndex]=process.argv.slice(2);
try {
  const spec=specFor(selectPage(Number(rawIndex)),documentFor);
  if(process.argv.length!==4||String(spec.index)!==rawIndex)throw Error();
  if(mode==='--expression'){
    const functions=[matchDocument,physicalViewport,controlsFor,verifyLimit,fieldPatch,readOrdinary];
    process.stdout.write('(()=>{'+functions.map(f=>f.toString()).join('\n')+
      ';return readOrdinary(window,'+JSON.stringify(spec)+',matchDocument,physicalViewport);})()');
  }else if(mode==='--paint' || (mode==='--reading197' && spec.index===197)){
    let size=0;const parts=[];
    for await(const part of process.stdin){size+=part.length;if(size>40*1024*1024)throw Error();parts.push(part);}
    const {trace,frame,loader,reading}=JSON.parse(Buffer.concat(parts));
    if(mode==='--reading197') {
      process.stdout.write(finalEvidence({trace,frame,loader,existingDocument:{pilot197:reading}},spec));
    } else {
      verifyOrdinary(trace,frame,loader,spec,reading,checkPaint);
      process.stdout.write('PASS');
    }
  }else throw Error();
}catch(error){
  const allowed=['DOCUMENT','NAV_CONTRAST','NAV_PAINT','FIELD_COVER','FIELD_GEOMETRY','FINAL_FRAME'];
  process.stdout.write(allowed.includes(error.message)?error.message:'CONTROL_STOP');
  process.exitCode=1;
}
