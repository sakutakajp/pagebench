import vm from 'node:vm';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const {expression,items}=JSON.parse(readFileSync(0));
function simulate(fault){
 const fonts=items.slice(1).map(([, ,family])=>({family,status:fault==='FACE_STATE'?'unloaded':'loaded'}));
 fonts.status=fault==='FONTS_STATE'?'loading':'loaded';
 const nodes=new Map();
 for(const [s,text,family,last] of items){
  const heading=!family;const node={textContent:fault==='TEXT'?'unknown':text,childElementCount:heading?1:0,
    firstElementChild:heading?{tagName:'BR'}:null,checkVisibility:()=>fault!=='VISIBILITY',
    getBoundingClientRect:()=>({width:18,height:20}),fontFamily:heading?(fault==='HEADING_STACK'?'serif':'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif'):(fault==='SAMPLE_STACK'?'serif':family+', '+last)};
  nodes.set(s,node);
 }
 const document={documentElement:{lang:fault==='DOCUMENT'?'en':'ja'},fonts,visibilityState:'visible',
  querySelectorAll:s=>fault==='NODE_COUNT'?[]:[nodes.get(s)]};
 return vm.runInNewContext(expression,{document,location:{href:'https://staging.hirameki.dev/ja/'},getComputedStyle:n=>n},{timeout:1000});
}
for(const label of ['MATCH','DOCUMENT','FONTS_STATE','NODE_COUNT','TEXT','VISIBILITY','HEADING_STACK','SAMPLE_STACK','FACE_STATE'])assert.equal(simulate(label),label);
