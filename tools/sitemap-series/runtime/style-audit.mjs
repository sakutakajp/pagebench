import {documentFor} from '../target.mjs';
// Re-read the private original Network lifecycle, delivered document bytes and genuine pause.
import {createHash} from 'node:crypto';
import {styleHints,styleURL} from './style-hints.mjs';
import {verifyPair} from './operations.mjs';
const verify=ok=>{if(!ok)throw Error('TRACE_BIND')};
export function checkStylePairs(p,ops,page){
  const rows=ops.filter(o=>o.type==='Other' && o.pauseType==='Fetch' && styleURL(o.url));
  verify(Array.isArray(p.stylePauses) && p.stylePauses.length===rows.length && rows.length<=400);
  const ids=new Set(rows.map(o=>o.network));
  verify(ids.size===rows.length);
  if(!rows.length){verify(p.styleDocument===null);return ids;}
  const docs=p.operations.filter(o=>o.type==='Document'),doc=docs[0];
  verify(docs.length===1 && doc.url===documentFor(page) && doc.mime==='text/html' &&
    typeof p.styleDocument==='string' && p.styleDocument.length<=349528);
  const body=Buffer.from(p.styleDocument,'base64'), hash=createHash('sha256').update(body).digest('hex');
  const delivery=p.brokerDeliveries.find(d=>d.id===doc.network);
  verify(body.length===doc.bytes && body.toString('base64')===p.styleDocument && delivery?.documentBodyDigest===hash && delivery.ack===true);
  let declarations;try{declarations=styleHints(body,documentFor(page))}catch{throw Error('TRACE_BIND')}
  const pauses=new Map(p.stylePauses.map(e=>[e.params.networkId,e]));
  verify(pauses.size===rows.length);
  const lifecycle=new Map(rows.map(o=>[o.network,[]]));
  for(const e of p.log)if(['Network.requestWillBeSent','Network.responseReceived','Network.loadingFinished','Network.loadingFailed'].includes(e.method))
    lifecycle.get(e.params.requestId)?.push(e);
  for(const o of rows){
    const events=lifecycle.get(o.network),pause=pauses.get(o.network),owner=p.campaignOwner;
    verify(pause && o.pauseMarked===true && declarations.has(o.url) && owner.frame===p.frame &&
      owner.loader===p.loader && owner.session===p.selectedSession && p.witness==='OTHER_FETCH');
    verify(events.map(e=>e.method).join(',')==='Network.requestWillBeSent,Network.responseReceived,Network.loadingFinished');
    const [start,response,end]=events.map(e=>e.params);
    const op=verifyPair({sessionId:pause.startSessionId,params:start},pause,{...owner,witness:p.witness,campaignPage:page});
    verify(op.stylePrefetch===true && op.url===o.url && op.method===o.method && o.method==='GET' &&
      p.brokerDeliveries.some(d=>d.id===o.network && d.handle===op.handle && ['reply','disposed','ack','response','terminal'].every(k=>d[k]===true)));
    const r=response.response;
    verify(response.type==='Other' && response.frameId===p.frame && response.loaderId===p.loader &&
      r.status===200 && r.url===o.url && r.mimeType===o.mime && o.mime==='text/css' &&
      !r.fromDiskCache && !r.fromServiceWorker && !r.fromPrefetchCache && Number.isSafeInteger(o.bytes) && o.bytes>0 &&
      Number.isSafeInteger(end.encodedDataLength) && end.encodedDataLength>=o.bytes);
  }
  return ids;
}
