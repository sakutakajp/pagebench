// Private to a single bound scheduler. The controller has no input to source bytes,
// HTTP completion, duplicate-URL accounting, or the independent read-time check.
import {createRequire} from 'node:module';
function proof(ok,label){
  if(!ok){const err=new Error('REFERER');err.moduleCheck=label;throw err;}
}
const requireLocked=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const {parseSync}=requireLocked('oxc-parser');
const pathPattern=/^https:\/\/staging\.hirameki\.dev\/_nuxt\/[A-Za-z0-9_-][A-Za-z0-9._-]{0,159}\.js$/;
const specifier=/^(?:\.\/|\/_nuxt\/)[A-Za-z0-9_-][A-Za-z0-9._-]{0,159}\.js$/;
const jsMime=/^(?:text|application)\/(?:java|ecma)script$/;
const grants=new WeakMap();
const validURL=v=>typeof v==='string'&&pathPattern.test(v)&&new URL(v).href===v;
function eligible(op){
  return op.kind==='NUXT_STATIC'&&op.type==='Script'&&op.method==='GET'&&!op.pairedPrefetch&&validURL(op.url);
}
function ref(headers){
  const matches=Object.entries(headers).filter(([k])=>k.toLowerCase()==='referer');
  return matches.length===1?matches[0][1]:null;
}
export function matchesParent(ticket,op,value){
  const g=grants.get(ticket);
  return !!g&&g.op===op&&eligible(op)&&g.parent===value;
}
function dynamicEdges(body,parent){
  const edges=new Set();
  if(body===null)return edges;
  try{
    const source=new TextDecoder('utf-8',{fatal:true}).decode(Buffer.from(body,'base64'));
    const parsed=parseSync('parent.mjs',source,{sourceType:'module'});
    if(parsed.errors.length)return edges;
    const imports=parsed.module.dynamicImports;
    if(imports.length>128)return edges;
    for(const item of imports){
      const arg=source.slice(item.moduleRequest.start,item.moduleRequest.end);
      const path=arg.slice(1,-1);
      if(arg.length>175||!(arg[0]==='"'||arg[0]==="'")||arg.at(-1)!==arg[0]||!specifier.test(path))continue;
      // Only literal one-argument calls. An expression containing a string,
      // comments/sourceURL labels, concatenation and escaped spellings do not attest an edge.
      if(source.slice(item.start,item.end)!=='import('+arg+')')continue;
      const url=new URL(path,parent).href;
      if(validURL(url)&&url!==parent)edges.add(url);
    }
  }catch{ /* This optional proof cannot contribute an edge on a decode/parse error. */ }
  return edges;
}
export class ModuleLedger{
  constructor(){
    this.scripts=new Map();this.occurrences=new Map();this.claims=new Map();this.retained=0;
  }
  register(op){
    if(validURL(op.url))this.occurrences.set(op.url,1+(this.occurrences.get(op.url)||0));
    if(eligible(op))this.scripts.set(op.network,{handle:op.handle,url:op.url,body:null,edges:null,delivered:false,released:false});
  }
  received(network,result){
    const row=this.scripts.get(network);
    if(!row||result.responseCode!==200||!jsMime.test(result.mime)||!Number.isInteger(result.bytes)||
       result.bytes<=0||result.bytes>256*1024||typeof result.body!=='string'||
       result.body.length!==4*Math.ceil(result.bytes/3)||this.retained+result.body.length>4*1024*1024)return;
    row.body=result.body;this.retained+=result.body.length;row.delivered=true;
  }
  release(network,handle,completed){
    const row=this.scripts.get(network);
    if(completed===true&&row?.delivered&&row.handle===handle)row.released=true;
  }
  verify(op,claim){
    if(!claim)return undefined;
    const row=this.scripts.get(claim.network);
    proof(eligible(op)&&row?.released&&row.handle===claim.handle&&row.url!==op.url&&
      this.occurrences.get(row.url)===1&&ref(op.startHeaders)===row.url&&ref(op.headers)===row.url,'TRANSPORT_PARENT');
    if(row.edges===null){
      row.edges=dynamicEdges(row.body,row.url);this.retained-=row.body.length;row.body=null;
    }
    proof(row.edges.has(op.url),'DYNAMIC_LITERAL');
    const ticket={};
    grants.set(ticket,{parent:row.url,op});
    return ticket;
  }
  admit(op,claim){
    if(claim===undefined)return undefined;
    proof(claim&&Object.keys(claim).sort().join(',')==='handle,network'&&
      !this.claims.has(op.network),'CLAIM_SHAPE');
    const ticket=this.verify(op,claim);
    this.claims.set(op.network,claim);
    return ticket;
  }
  verifyAtRead(op){return this.verify(op,this.claims.get(op.network));}
}
