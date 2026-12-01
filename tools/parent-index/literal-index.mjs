// Private bounded parser subprocess. No evaluation of the input or module resolution.
import {readFileSync,writeFileSync} from 'node:fs';
import {createRequire} from 'node:module';
const locked=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const {parseSync}=locked('oxc-parser');
const allowed=/^(?:\.\/|\/_nuxt\/)[A-Za-z0-9_-][A-Za-z0-9._-]{0,159}\.js$/;

function index(bytes) {
  const text=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
  const result=parseSync('parent.mjs',text,{sourceType:'module'});
  if(result.errors.length)return {status:'PARSER'};
  const imports=result.module.dynamicImports;
  if(imports.length>128)return {status:'EDGE_COUNT'};
  const paths=new Set();
  for(const item of imports){
    const start=item.moduleRequest.start,end=item.moduleRequest.end;
    if(end-start>175||item.end-item.start!==end-start+8)continue;
    const literal=text.slice(start,end);
    if((literal[0]!=="'"&&literal[0]!=='"')||literal.at(-1)!==literal[0])continue;
    const path=literal.slice(1,-1);
    if(allowed.test(path)&&text.slice(item.start,item.end)==='import('+literal+')')paths.add(path);
  }
  return {status:paths.size?'INDEXED':'NO_EDGE',paths:[...paths]};
}
let result={status:'INPUT'};
try{
  // fd 0 is a private pipe. Its only writer has already enforced the HTTP response limit.
  const bytes=readFileSync(0);
  if(bytes.length>256*1024&&bytes.length<=8*1024*1024)result=index(bytes);
}catch{/* No raw parser messages or source are returned. */}
writeFileSync(1,JSON.stringify(result));
