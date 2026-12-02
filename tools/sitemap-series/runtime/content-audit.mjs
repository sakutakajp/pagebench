import {novel,fontURL,samplePin} from '../sample/policy.mjs';
import {documentFor} from '../target.mjs';
// Private inputs. The scorer keeps the complete original Network log, including its Fetch type.
import {reconcileTypes} from '../../quoted-source/pair-audit.mjs';
import {checkStylePairs} from './style-audit.mjs';
import {verifyPair} from './operations.mjs';
function requireProof(value) { if (!value) throw Error('TRACE_BIND'); }
export function checkContentPairs(p,page) {
  const {length,digest}=samplePin(page);
  const pairs=p.operations.filter(o=>o.type==='Fetch' && o.pauseType==='XHR');
  const others=p.operations.filter(o=>!(o.type==='Fetch' && o.pauseType==='XHR'));
  const styles=checkStylePairs(p,others,page);
  requireProof(reconcileTypes(others.filter(o=>!styles.has(o.network)),p.witness)+styles.size===p.pairedPrefetchViews);
  const samples=p.samplePauses??[];
  requireProof(Array.isArray(samples) && samples.length===(novel(page)?1:0));
  requireProof(pairs.filter(o=>o.url===fontURL).length===samples.length);
  requireProof(Array.isArray(p.contentPauses) && p.contentPauses.length+samples.length===pairs.length && pairs.length<=400);
  const evidence=new Map([...p.contentPauses,...samples.map(s=>s.pause)].map(e=>[e.params.networkId,e]));
  requireProof(evidence.size===pairs.length);
  const rows=new Map(pairs.map(o=>[o.network,[]]));
  requireProof(rows.size===pairs.length);
  const lifecycle=new Set(['Network.requestWillBeSent','Network.responseReceived','Network.loadingFinished','Network.loadingFailed']);
  for (const e of p.log) {
    if (lifecycle.has(e.method)) rows.get(e.params.requestId)?.push(e);
  }
  for (const op of pairs) {
    const events=rows.get(op.network);
    requireProof(events.map(e=>e.method).join(',')==='Network.requestWillBeSent,Network.responseReceived,Network.loadingFinished');
    const [start,response,end]=events.map(e=>e.params);
    const owner=p.campaignOwner, pause=evidence.get(op.network);
    requireProof(pause && owner.frame===p.frame && owner.loader===p.loader && owner.session===p.selectedSession);
    const verified=verifyPair({sessionId:pause.startSessionId,params:start},pause,{...owner,campaignPage:page});
    requireProof((verified.contentPair || verified.samplePair) && op.pauseMarked===false && op.method==='GET' && verified.url===op.url &&
      p.brokerDeliveries.some(d=>d.id===op.network && d.handle===verified.handle &&
        ['reply','ack','response','terminal','disposed'].every(k=>d[k]===true)));
    const sample=verified.kind==='NOVEL_SAMPLE';
    if(sample)requireProof(verified.url===fontURL && samples[0]?.pause===pause &&
      samples[0].digest===digest && op.bytes===length);
    const r=response.response;
    requireProof(response.frameId===owner.frame && response.loaderId===owner.loader && response.type==='Fetch' &&
      r.status===200 && r.url===op.url && r.mimeType===(sample?'font/woff2':'application/json') && r.mimeType===op.mime &&
      !r.fromDiskCache && !r.fromServiceWorker && !r.fromPrefetchCache &&
      Number.isSafeInteger(op.bytes) && op.bytes>0 && Number.isSafeInteger(end.encodedDataLength) &&
      end.encodedDataLength>=op.bytes);
  }
  return pairs.length;
}
