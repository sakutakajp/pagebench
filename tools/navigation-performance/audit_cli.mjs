// Same private, bounded pipeline as the parent offline auditor. Emits only finite failures.
import {selectPage} from '../sitemap-series/target.mjs';
import {audit197} from './reading197.mjs';
try {
  const index=Number(process.argv[2]);
  if(process.argv.length!==3 || String(index)!==process.argv[2])throw Error('NAV_ROUTE');
  if(index!==197)throw Error('NAV_ROUTE');
  const page=selectPage(index);
  let size=0;const parts=[];
  for await(const part of process.stdin){
    size+=part.length;if(size>40*1024*1024)throw Error('AUDIT_INPUT');parts.push(part);
  }
  process.stdout.write(JSON.stringify(await audit197(JSON.parse(Buffer.concat(parts)),page)));
}catch(e){
  const safe=['NAV_DOCUMENT','NAV_SOURCE','NAV_PAINT','NAV_CONTRAST','NAV_ROUTE','NAV_VIEWPORT','NAV_WITNESS','HTML_HEADING','RENDER_WITNESS','TRACE_BIND','LH_REPORT'];
  process.stdout.write(JSON.stringify({fault:safe.includes(e?.message)?e.message:'AUDIT_INPUT'}));
  process.exitCode=1;
}
