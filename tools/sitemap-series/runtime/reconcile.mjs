import {documentFor} from '../target.mjs';
import {check} from '../../brokered-staging/operations.mjs';
export function reconcile(log,operations,frame,loader,page){
  check(Array.isArray(operations)&&operations.length>0&&operations.length<=400,'AUDIT_INPUT');
  const table=new Map(operations.map(o=>[o.network,o]));check(table.size===operations.length,'AUDIT_INPUT');
  const phases=new Map();let documents=0,fonts=0;
  for(const e of log){const p=e.params;
    if(!['Network.requestWillBeSent','Network.responseReceived','Network.loadingFinished','Network.loadingFailed'].includes(e.method))continue;
    const o=table.get(p.requestId);check(o,'TRACE_BIND');const phase=phases.get(p.requestId)||0;
    if(e.method==='Network.requestWillBeSent'){
      check(phase===0&&p.frameId===frame&&p.loaderId===loader&&p.request.url===o.url&&p.request.method===o.method&&p.type===o.type&&!p.redirectResponse,'TRACE_BIND');
      if(o.type==='Document'){check(o.url===documentFor(page)&&o.method==='GET','TRACE_BIND');documents++;}
      if(o.type==='Font')fonts++;
    }else if(e.method==='Network.responseReceived'){
      const r=p.response;check(phase===1&&p.frameId===frame&&p.loaderId===loader&&p.type===o.type&&r.url===o.url&&r.status===200&&r.mimeType===o.mime&&
        !r.fromDiskCache&&!r.fromServiceWorker&&!r.fromPrefetchCache,'TRACE_BIND');
    }else check(e.method==='Network.loadingFinished'&&phase===2&&Number.isSafeInteger(p.encodedDataLength)&&Number.isSafeInteger(o.bytes)&&o.bytes>=0&&p.encodedDataLength>=o.bytes,'TRACE_BIND');
    phases.set(p.requestId,phase+1);
  }
  check(documents===1&&phases.size===table.size&&[...phases.values()].every(n=>n===3),'TRACE_BIND');
  return {pauses:table.size,expected_fonts:fonts,complete_fonts:fonts};
}
