import {documentFor} from '../target.mjs';
// The separate broker/local reconciler checks its own ledger. The original input
// including loadingFailed goes into Lighthouse. No altered log is scored.
import {joined as brokerAndLocal} from './local-audit.mjs';
const verify=value=>{if(!value)throw Error('TRACE_BIND')};
const certify=(ok,field)=>{if(!ok)throw Error('TRACE_BIND_TERMINAL_'+field);};

import {rumURL} from '../../rum-closed/issuer-audit.mjs';
import {isBeaconURL} from '../../staging-beacon-policy-v2/beacon-read.mjs';
import {terminalCheck} from '../../inspector-terminal/terminal.mjs';
export function splitRum(p,page){
  const doc=documentFor(page);
  const {events,issuer,session}=p.rumWire;
  certify(typeof session==='string' && session.length>0 && session.length<=256 && events.length===5 && events.every(e=>e.session===session),'WIRE');
  verify(['pause,start','start,pause'].includes(events.slice(0,2).map(e=>e.kind).join(',')));
  certify(events[2].kind==='write' && ['failed,ack','ack,failed'].includes(events.slice(3).map(e=>e.kind).join(',')),'WIRE');
  const {before,after}=p.rumWire;
  const keys=['context','frame','loader','page','session'];
  for(const bound of [before,after]){
    certify(bound && Object.keys(bound).sort().join(',')===keys.join(',') &&
      keys.every(k=>typeof bound[k]==='string' && bound[k].length>0 && bound[k].length<=256) &&
      bound.session===session && bound.frame===p.frame && bound.loader===p.loader,'LINK');
  }
  certify(keys.every(k=>before[k]===after[k]),'LINK');
  const ev=Object.fromEntries(events.map(e=>[e.kind,e]));
  const n=ev.start.network,h=ev.pause.handle;
  certify(typeof n==='string'&&n.length>0&&typeof h==='string'&&h.length>0&&ev.pause.network===n&&ev.failed.network===n,'LINK');
  verify(ev.pause.method==='POST'&&rumURL(ev.pause.url)&&ev.pause.type==='XHR'&&ev.pause.frame===p.frame);
  certify(ev.write.handle===h&&ev.write.reason==='BlockedByClient'&&Number.isSafeInteger(ev.write.cmd)&&ev.write.cmd>0&&
    ev.ack.cmd===ev.write.cmd&&ev.ack.resultEmpty===true,'COMMAND');
  verify(!p.operations.some(o=>o.network===n||o.url===ev.pause.url||!['GET','HEAD'].includes(o.method))&&
    !p.localEvidence.some(o=>o.id===n)&&!p.brokerDeliveries.some(o=>o.id===n||o.handle===h));
  const js=p.operations.filter(o=>isBeaconURL(o.url));
  verify(js.length===1&&js[0].network===issuer&&js[0].type==='Script'&&js[0].pauseType==='Script'&&js[0].bytes>0);
  const prior=p.brokerDeliveries.filter(d=>d.id===issuer);
  verify(prior.length===1&&['reply','ack','response','terminal','disposed'].every(k=>prior[0][k]===true));
  const rows=p.log.filter(e=>e.params.requestId===n);
  if(rows.length!==2||rows[0].method!=='Network.requestWillBeSent'||rows[1].method!=='Network.loadingFailed')throw Error('TRACE_BIND_TERMINAL_RECORDS');
  const q=rows[0].params, r=q.request,t=rows[1].params,top=q.initiator?.stack?.callFrames?.[0];
  verify(q.frameId===p.frame&&q.loaderId===p.loader&&q.documentURL===doc&&q.type==='XHR'&&
    q.initiator?.type==='script'&&top?.url===js[0].url&&typeof top.scriptId==='string'&&top.scriptId.length>0&&
    r.url===ev.pause.url&&r.method==='POST'&&r.hasPostData===true&&!r.urlFragment&&!q.redirectResponse&&!q.redirectHasExtraInfo&&
    JSON.stringify(ev.pause.signals)===JSON.stringify([true,Object.hasOwn(r,'postData'),Object.hasOwn(r,'postDataEntries')]));
  verify(!Object.hasOwn(p.rumWire,'attribution') && js[0].method==='GET' &&
    ['text/javascript','application/javascript'].includes(js[0].mime) &&
    Number.isSafeInteger(js[0].bytes) && js[0].bytes<=96*1024);
  const done=p.log.findIndex(e=>e.method==='Network.loadingFinished'&&e.params.requestId===issuer);
  verify(done>=0&&done<p.log.indexOf(rows[0]));
  terminalCheck(t);
  verify(p.operations.length+p.localEvidence.length+1<=400);
  return p.log.filter(e=>e.params.requestId!==n);
}
import {checkContentPairs} from './content-audit.mjs';
export function joined(p,page){
  const own=p.campaignOwner;
  verify(own && Object.keys(own).sort().join(',')==='context,frame,loader,page,session' &&
    Object.values(own).every(v=>typeof v==='string' && v.length>0 && v.length<=256) &&
    own.frame===p.frame && own.loader===p.loader && own.session===p.selectedSession);
  const hasRum=p.rumWire!==null;
  if(hasRum)verify(Object.keys(own).every(key=>p.rumWire.before?.[key]===own[key]));
  const requests=p.log.filter(e=>e.method==='Network.requestWillBeSent');
  verify(requests.length<=400 && requests.every(e=>e.params.documentURL===documentFor(page)) &&
    requests.filter(e=>e.params.request.method==='POST').length===Number(hasRum));
  checkContentPairs(p,page);
  const subset=hasRum?splitRum(p,page):p.log;
  const result=brokerAndLocal({...p,log:subset},page);
  return {...result,observed_starts:result.observed_starts+Number(hasRum),rum_refused:Number(hasRum)};
}
