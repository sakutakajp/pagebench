import {documentFor} from '../target.mjs';
// Reconcile independent ID sets and replay local responses from the original ordered log.
// Only the broker subset goes to the original broker checker. Lighthouse receives the full log.
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {reconcile} from './reconcile.mjs';
const verify=ok=>{if(!ok)throw Error('TRACE_BIND')};
const publicNames=new Set(['accept','accept-language','user-agent','sec-ch-ua','sec-ch-ua-mobile',
  'sec-ch-ua-platform','origin','referer']);
const hides=new Set(['strict-origin-when-cross-origin','no-referrer-when-downgrade','same-origin',
  'strict-origin','no-referrer']);
// Replay the original request, independently of the collector's classification.
function localRequestHeaders(request,page){
  const TARGET=documentFor(page);
  const h=request.headers;
  verify(h && typeof h==='object' && !Array.isArray(h));
  const names=new Set();
  let bytes=0;
  for(const [key,value] of Object.entries(h)){
    const name=key.toLowerCase();
    verify(key.length<=128&&publicNames.has(name)&&!names.has(name)&&typeof value==='string'&&
      value.length<=8192&&!/[^\x20-\x7e]/.test(value));
    names.add(name);
    bytes+=key.length+value.length;
    verify(bytes<=32768);
    if(name==='origin') verify(value===new URL(TARGET).origin);
    if(name==='referer') verify(value===TARGET||value===new URL('/',TARGET).href||
      (value===''&&hides.has(request.referrerPolicy)));
  }
}
export function joined(p,page){
  const TARGET=documentFor(page);
  const {log,operations,frame,loader,localEvidence,documentForLocal}=p;
  verify(Array.isArray(localEvidence)&&localEvidence.length<=16 && Array.isArray(operations) &&
    operations.length+localEvidence.length<=400);
  const broker=new Set(operations.map(o=>o.network)),local=new Map(),urls=new Set();
  for(const row of localEvidence){
    verify(typeof row.id==='string' && row.id.length>0 && !local.has(row.id) && !broker.has(row.id) &&
      typeof row.url==='string' && row.url.length<=8192 && !urls.has(row.url) &&
      row.rendered===true && Number.isSafeInteger(row.length) && row.length>0 && row.length<=4096);
    urls.add(row.url);local.set(row.id,{row,phase:0,data:0});
  }
  verify(broker.size===operations.length);
  const delivered=new Set(),handles=new Set();
  verify(Array.isArray(p.brokerDeliveries)&&p.brokerDeliveries.length===broker.size);
  for(const d of p.brokerDeliveries){
    verify(broker.has(d.id)&&!delivered.has(d.id)&&typeof d.handle==='string'&&d.handle.length>0&&!handles.has(d.handle)&&
      d.reply===true&&d.disposed===true&&d.ack===true&&d.response===true&&d.terminal===true);
    delivered.add(d.id);handles.add(d.handle);
  }
  const docs=operations.filter(o=>o.type==='Document');
  verify(docs.length===1&&docs[0].url===TARGET&&docs[0].method==='GET');
  if(local.size){
    verify(typeof documentForLocal==='string'&& documentForLocal.length<=349528 && docs[0].bytes<=262144);
    const documentBytes=Buffer.from(documentForLocal,'base64');
    verify(documentBytes.toString('base64')===documentForLocal&&documentBytes.length===docs[0].bytes&&
      p.brokerDeliveries.find(d=>d.id===docs[0].network).documentBodyDigest===createHash('sha256').update(documentBytes).digest('hex'));
    const child=spawnSync('/usr/bin/python3',['-I','-B',fileURLToPath(new URL('../../quoted-source/source_check.py',import.meta.url)),process.execPath],
      {input:JSON.stringify({html:documentForLocal,size:docs[0].bytes,images:localEvidence}),stdio:['pipe','ignore','ignore'],
      timeout:3000,env:{LANG:'C'}});
    verify(child.status===0&&!child.error);
  }else verify(documentForLocal===null);
  const brokerLog=[],responded=new Set(),finished=new Set();
  for(const e of log){
    verify(e.method.startsWith('Page.')||e.method.startsWith('Network.'));
    const q=e.params,n=q.requestId,v=local.get(n);
    if(!v){
      if(e.method.startsWith('Network.') && e.method!=='Network.policyUpdated'){
        verify(broker.has(n)&&['Network.requestWillBeSent','Network.requestWillBeSentExtraInfo',
          'Network.responseReceived','Network.responseReceivedExtraInfo','Network.loadingFinished',
          'Network.resourceChangedPriority','Network.dataReceived'].includes(e.method));
        if(e.method==='Network.responseReceived'){verify(!responded.has(n)&&!finished.has(n));responded.add(n);}
        if(e.method==='Network.loadingFinished'){verify(responded.has(n)&&!finished.has(n));finished.add(n);}
        if(e.method==='Network.dataReceived')verify(responded.has(n)&&!finished.has(n));
      }
      brokerLog.push(e);continue;
    }
    const {row}=v;
    switch(e.method){
      case 'Network.requestWillBeSent':{
        const r=q.request;
        verify(v.phase===0&&q.frameId===frame&&q.loaderId===loader&&q.documentURL===TARGET&&q.type==='Image'&&
          r.method==='GET'&&r.url===row.url&&!r.urlFragment&&!r.hasPostData&&!('postData' in r)&&!('postDataEntries' in r)&&
          !q.redirectResponse&&!q.redirectHasExtraInfo);
        localRequestHeaders(r,page);
        v.phase=1;break;}
      case 'Network.requestServedFromCache':verify(v.phase===1);v.phase=2;break;
      case 'Network.responseReceived':{
        const r=q.response;
        verify(v.phase===2&&q.frameId===frame&&q.loaderId===loader&&q.type==='Image'&&r.status===200&&
          r.url===row.url&&r.mimeType==='image/svg+xml'&&!q.hasExtraInfo&&!r.fromDiskCache&&!r.fromServiceWorker&&
          ['','data'].includes(r.protocol??'')&&!r.fromPrefetchCache&&!r.remoteIPAddress&&!r.remotePort&&!r.securityDetails&&!r.serviceWorkerResponseSource&&
          r.headers&&typeof r.headers==='object'&&!Array.isArray(r.headers)&&Object.keys(r.headers).every(k=>['content-type','content-length'].includes(k.toLowerCase())));
        const hs=Object.entries(r.headers).map(([k,val])=>[k.toLowerCase(),val]);
        verify(new Set(hs.map(([k])=>k)).size===hs.length&&hs.every(([k,val])=>k==='content-length'?
          val===String(row.length):typeof val==='string'&&['image/svg+xml','image/svg+xml;charset=utf-8'].includes(val.toLowerCase().replaceAll(' ',''))));
        v.phase=3;break;}
      case 'Network.dataReceived':verify(v.phase===3&&Number.isSafeInteger(q.dataLength)&&q.dataLength>=0);
        v.data+=q.dataLength;verify(v.data<=row.length);break;
      case 'Network.loadingFinished':verify(v.phase===3&&Number.isSafeInteger(q.encodedDataLength)&&
        q.encodedDataLength>=0&&q.encodedDataLength<=row.url.length);v.phase=4;break;
      default:throw Error('TRACE_BIND');
    }
  }
  verify([...local.values()].every(v=>v.phase===4));
  const o=reconcile(brokerLog,operations,frame,loader,page);
  return {...o,broker_operations:o.pauses,local_images:local.size,local_terminals:local.size,local_rendered:local.size,broker_acks:delivered.size,broker_terminals:finished.size,observed_starts:o.pauses+local.size};
}
