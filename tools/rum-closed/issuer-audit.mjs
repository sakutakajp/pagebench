// Private validator. No returned field contains a URL, script identifier or source.
import {isBeaconURL} from '../staging-beacon-policy-v2/beacon-read.mjs';
const verify=ok=>{if(!ok)throw Error('TRACE_BIND')};
const origin='https://staging.hirameki.dev',cap=96*1024;
export function rumURL(u){
 const prefix=origin+'/cdn-cgi/rum?';
 if(typeof u!=='string'||u.length>8192||!u.startsWith(prefix))return false;
 return /^(?:[A-Za-z0-9._~!$&'()*+,;=:@/?-]|%[0-9a-fA-F]{2})*$/u.exec(u.slice(prefix.length))?.[0]===u.slice(prefix.length);
}
export function attributed(p,top,js,d){
 const a=p.rumWire.attribution, ctx=a?.context, script=a?.parsed;
 verify(a?.observerClosed===true && typeof p.rumWire.session==='string' && a.session===p.rumWire.session &&
   a.frame===p.frame && a.loader===p.loader && a.network===js.network && a.handle===d.handle);
 verify(isBeaconURL(js.url)&&ctx?.origin===origin && ctx.auxData?.frameId===p.frame && ctx.auxData?.isDefault===true &&
   ctx.auxData?.type==='default' && Number.isSafeInteger(ctx.id)&&ctx.id>0&&typeof ctx.uniqueId==='string'&&ctx.uniqueId.length>0);
 verify(script?.executionContextId===ctx.id && script.scriptId===top?.scriptId&&typeof top.scriptId==='string'&&top.scriptId.length>0&&
   top.url===js.url&&script.url===js.url&&script.embedderName===js.url&&script.isLiveEdit===false&&script.hasSourceURL===false&&
   script.isModule===false&&script.startLine===0&&script.startColumn===0&&script.scriptLanguage==='JavaScript');
 verify(typeof a.source==='string'&&a.source.length>0&&a.source.length===script.length&&
   typeof a.delivered==='string'&&a.delivered.length<=4*Math.ceil(cap/3));
 const bytes=Buffer.from(a.delivered,'base64');
 verify(bytes.length===js.bytes&&bytes.length>0&&bytes.length<=cap&&bytes.toString('base64')===a.delivered&&
   !bytes.includes(0)&&!bytes.subarray(0,3).equals(Buffer.from([0xef,0xbb,0xbf]))&&
   new TextDecoder('utf-8',{fatal:true}).decode(bytes)===a.source&&Buffer.from(a.source,'utf8').equals(bytes));
}
