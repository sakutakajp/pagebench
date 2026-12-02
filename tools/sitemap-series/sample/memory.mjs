// Private fixture only. Loading this module never constructs an HTTP agent.
import {readFileSync} from 'node:fs';
import {createInterface} from 'node:readline';
import {serve} from '../runtime/channel.mjs';
import {checkContentPairs} from '../runtime/content-audit.mjs';
import {closedFixturePage,documentURL,fontURL} from './policy.mjs';

const page=closedFixturePage();
if(process.argv[2]==='audit'){
  let n=0;const chunks=[];
  for await(const chunk of process.stdin){
    n+=chunk.length;if(n>1024*1024)throw Error('LIMIT');
    chunks.push(chunk);
  }
  if(checkContentPairs(JSON.parse(Buffer.concat(chunks)),page)!==1)throw Error('TRACE_BIND');
}else{
  const emit=value=>process.stdout.write(JSON.stringify(value)+'\0');
  emit({ready:true});
  await serve(createInterface({input:process.stdin}),emit,{close(){}},async (op,signal,charge)=>{
    if(signal.aborted)throw Error('CANCELLED');
    const doc=op.kind==='MAIN_HTML' && op.url===documentURL;
    if(!doc && !(op.kind==='NOVEL_SAMPLE' && op.url===fontURL))throw Error('SCOPE');
    const bytes=readFileSync(new URL(doc?'fixture.html':'../../font-ab-closed/assets/font.woff2',import.meta.url));
    const mime=doc?'text/html':'font/woff2';
    charge(bytes.length);
    return {responseCode:200,responseHeaders:[{name:'content-type',value:mime}],
      body:bytes.toString('base64'),mime,bytes:bytes.length};
  },'OTHER_FETCH',page);
}
