import {assets,route} from './resources.mjs';

// Retain fixed counts only. Unrelated events do not prove a required resource.
export function auditNetwork(log){
  if(!Array.isArray(log)||log.length>16000)throw Error('DEVTOOLS_LOG');
  const seen=new Map(),ids=new Set();
  for(const m of log){
    if(m?.method!=='Network.requestWillBeSent')continue;
    const p=m.params,k=route(p?.request?.url);
    if(!k)continue;
    if(typeof p.requestId!=='string'||!p.requestId||ids.has(p.requestId)||seen.has(k)||p.request.method!=='GET'||p.redirectResponse)
      throw Error('TRACE_BINDING');
    ids.add(p.requestId);seen.set(k,p.requestId);
  }
  const summary={};
  for(const [k,arr] of Object.entries(assets)){
    const id=seen.get(k);if(!id)throw Error('TRACE_RESOURCE');
    const ev=log.filter(x=>x?.params?.requestId===id);
    const relevant=ev.filter(x=>['Network.requestWillBeSent','Network.responseReceived','Network.loadingFailed','Network.loadingFinished'].includes(x.method));
    if(relevant.map(x=>x.method).join(',')!=='Network.requestWillBeSent,Network.responseReceived,Network.loadingFinished')throw Error('TRACE_ORDER');
    const r=relevant[1].params.response;
    if(route(r?.url)!==k||r.status!==200||r.mimeType!==arr[2]||r.fromDiskCache||r.fromPrefetchCache||r.fromServiceWorker)throw Error('TRACE_RESPONSE');
    const bytes=relevant[2].params.encodedDataLength;
    summary[k]=Number.isSafeInteger(bytes)&&bytes>=0&&bytes<=2**20?bytes:null;
  }
  return summary;
}
