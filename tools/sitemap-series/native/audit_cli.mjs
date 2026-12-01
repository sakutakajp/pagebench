import {audit} from '../runtime/audit.mjs';
import {selectPage} from '../target.mjs';
try {
  const index=Number(process.argv[2]);
  if (process.argv.length!==3 || String(index)!==process.argv[2])throw Error('INDEX');
  const page=selectPage(index),parts=[];let bytes=0;
  for await(const chunk of process.stdin){bytes+=chunk.length;if(bytes>40*1024*1024)throw Error('INPUT_LIMIT');parts.push(chunk)}
  const input=JSON.parse(Buffer.concat(parts));const result=await audit(input,page);
  process.stdout.write(JSON.stringify(result));
} catch(e) {
  const safe=['HTML_LOCALE','HTML_HEADING','HTML_CANONICAL','DOCUMENT_SOURCE','DOCUMENT_DELIVERY','FONT_ROLE','RENDER_GLYPHS','RENDER_WITNESS','TRACE_BIND','LH_FRAME','LH_ENGINE','LH_REPORT','LH_METRIC','LH_TRACE'];
  process.stdout.write(JSON.stringify({fault:safe.includes(e.message)?e.message:'AUDIT_INPUT'}));process.exitCode=1;
}
