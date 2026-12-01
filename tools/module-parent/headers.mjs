// Registration/ownership is a prerequisite. Header fields never select an upstream destination.
import {matchesParent} from './module-ledger.mjs';
const accept=Object.freeze({
  Document:'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
  Stylesheet:'text/css,*/*;q=0.1',Image:'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8',
  Script:'*/*',Font:'*/*',Fetch:'*/*',XHR:'*/*',Other:'*/*',Prefetch:'*/*',Media:'*/*',TextTrack:'*/*'
});
const denied=new Set(['authorization','proxy-authorization','cookie','cookie2','x-api-key','x-goog-api-key']);
const assert=(v,why)=>{if(!v)throw Error(why)};
function view(raw,url){
  assert(raw&&typeof raw==='object'&&!Array.isArray(raw)&&Object.keys(raw).length<=128,'HEADER_SYNTAX');
  const out=new Map();let n=0;
  for(const [name,value] of Object.entries(raw)){
    assert(name.length>0&&name.length<=128&&!/[^!#$%&'*+.^_`|~0-9A-Za-z-]/.test(name)&&typeof value==='string'&&
      value.length<=8192&&!/[^\x20-\x7e]/.test(value)&&(n+=name.length+value.length)<=32768,'HEADER_SYNTAX');
    const key=name.toLowerCase();
    assert(!out.has(key),'HEADER_DUPLICATE');assert(!denied.has(key),'CREDENTIAL');
    assert(!['content-length','transfer-encoding','proxy-connection','upgrade'].includes(key),'HEADER_SHAPE');
    if(key==='host')assert(value===new URL(url).host,'HEADER_AUTHORITY');
    out.set(key,value);
  }
  return out;
}
export function projectHeaders(op,ua,document,validateSheet,verifiedParent){
  const origin=new URL(document).origin;
  const start=view(op.startHeaders,op.url),pause=view(op.headers,op.url);
  assert(Object.hasOwn(accept,op.type),'HEADER_SHAPE');
  const h={'user-agent':ua,'accept-encoding':'identity',accept:
    ['HOME_METADATA','PUBLIC_ROUTE_METADATA','HOME_DIRECTORY'].includes(op.kind)?'application/json':accept[op.type]};
  for(const key of ['user-agent','origin','referer','purpose','sec-purpose']){
    const a=start.get(key),b=pause.get(key);
    // CDP exposes two different projections. Do not erase a semantic field or resolve disagreements by precedence.
    if(a===undefined&&b===undefined)continue;
    assert(a===undefined||b===undefined||a===b,'HEADER_SHAPE');
    const value=b??a;
    if(key==='user-agent')assert(value===ua,'UA');
    if(key==='origin')assert(value===origin,'ORIGIN');
    if(key==='referer'&&value==='')continue; // Blink explicitly materializes the empty no-referrer value.
    if(key==='referer'&&value!==document&&value!==origin+'/'&&!matchesParent(verifiedParent,op,value)){
      let u;try{u=new URL(value)}catch{throw Error('REFERER')}
      assert(u.href===value&&u.origin===origin&&!u.username&&!u.password&&!u.search&&!u.hash&&u.pathname.endsWith('.css'),'REFERER');
      validateSheet(value);
    }
    if(key==='purpose'||key==='sec-purpose'){
      assert(value==='prefetch'&&op.type!=='Document'&&op.method==='GET','HEADER_PURPOSE');
    }
    // A removed referrer or origin cannot be restored from the earlier Network view.
    if((key==='origin'||key==='referer')&&a&&b===undefined)throw Error('HEADER_SHAPE');
    h[key]=value;
  }
  return h;
}
