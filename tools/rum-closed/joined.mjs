// The separate broker/local reconciler checks its own ledger. The original input
// including loadingFailed goes into Lighthouse. No altered log is scored.
import {joined as brokerAndLocal} from '../quoted-source/local-audit.mjs';
const verify=value=>{if(!value)throw Error('TRACE_BIND')};
const doc='https://staging.hirameki.dev/ja/';
import {rumURL,attributed} from './issuer-audit.mjs';
import {isBeaconURL} from '../staging-beacon-policy-v2/beacon-read.mjs';
export function splitRum(p){
  const {events,issuer,session}=p.rumWire;
  verify(typeof session==='string' && session.length>0 && session.length<=256 && events.length===5 && events.every(e=>e.session===session));
  verify(['pause,start','start,pause'].includes(events.slice(0,2).map(e=>e.kind).join(',')));
  verify(events[2].kind==='write' && ['failed,ack','ack,failed'].includes(events.slice(3).map(e=>e.kind).join(',')));
  const ev=Object.fromEntries(events.map(e=>[e.kind,e]));
  const n=ev.start.network,h=ev.pause.handle;
  verify(typeof n==='string'&&n.length>0&&typeof h==='string'&&h.length>0&&ev.pause.network===n&&ev.failed.network===n);
  verify(ev.pause.method==='POST'&&rumURL(ev.pause.url)&&ev.pause.type==='XHR'&&ev.pause.frame===p.frame);
  verify(ev.write.handle===h&&ev.write.reason==='BlockedByClient'&&Number.isSafeInteger(ev.write.cmd)&&ev.write.cmd>0&&
    ev.ack.cmd===ev.write.cmd&&ev.ack.resultEmpty===true);
  verify(!p.operations.some(o=>o.network===n||o.url===ev.pause.url||!['GET','HEAD'].includes(o.method))&&
    !p.localEvidence.some(o=>o.id===n)&&!p.brokerDeliveries.some(o=>o.id===n||o.handle===h));
  const js=p.operations.filter(o=>isBeaconURL(o.url));
  verify(js.length===1&&js[0].network===issuer&&js[0].type==='Script'&&js[0].pauseType==='Script'&&js[0].bytes>0);
  const prior=p.brokerDeliveries.filter(d=>d.id===issuer);
  verify(prior.length===1&&['reply','ack','response','terminal','disposed'].every(k=>prior[0][k]===true));
  const rows=p.log.filter(e=>e.params.requestId===n);
  verify(rows.length===2&&rows[0].method==='Network.requestWillBeSent'&&rows[1].method==='Network.loadingFailed');
  const q=rows[0].params, r=q.request,t=rows[1].params,top=q.initiator?.stack?.callFrames?.[0];
  verify(q.frameId===p.frame&&q.loaderId===p.loader&&q.documentURL===doc&&q.type==='XHR'&&
    q.initiator?.type==='script'&&top?.url===js[0].url&&typeof top.scriptId==='string'&&top.scriptId.length>0&&
    r.url===ev.pause.url&&r.method==='POST'&&r.hasPostData===true&&!r.urlFragment&&!q.redirectResponse&&!q.redirectHasExtraInfo&&
    JSON.stringify(ev.pause.signals)===JSON.stringify([true,Object.hasOwn(r,'postData'),Object.hasOwn(r,'postDataEntries')]));
  attributed(p,top,js[0],prior[0]);
  const done=p.log.findIndex(e=>e.method==='Network.loadingFinished'&&e.params.requestId===issuer);
  verify(done>=0&&done<p.log.indexOf(rows[0])&&t.type==='XHR'&&t.errorText==='net::ERR_BLOCKED_BY_CLIENT'&&
    (t.canceled??false)===false&&!t.corsErrorStatus&&[undefined,'inspector'].includes(t.blockedReason));
  verify(p.operations.length+p.localEvidence.length+1<=400);
  return p.log.filter(e=>e.params.requestId!==n);
}
export function joined(p){
  const obs=brokerAndLocal({...p,log:splitRum(p)});
  return {...obs,observed_starts:obs.observed_starts+1,rum_refused:1,rum_fail_writes:1,rum_fail_acks:1,rum_failed_terminals:1,rum_broker_ops:0,rum_http_responses:0};
}
