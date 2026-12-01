import {logoURL,logoDeclared,logoPage,maxSheet,policyTag} from './logo-css.mjs';
import {verifyPair} from './operations.mjs';

export function verifyLogo(p,page){
  const require=v=>{if(!v)throw Error('TRACE_BIND')};
  require(logoPage(page));
  const rows=p.operations.filter(o=>o.url===logoURL);
  require(rows.length===1&&rows[0].type==='Stylesheet'&&rows[0].pauseType==='Stylesheet'&&
    rows[0].method==='GET'&&rows[0].mime==='text/css'&&rows[0].bytes>0&&rows[0].bytes<=maxSheet);
  const proof=p.logoPause, owner=p.campaignOwner;
  require(proof&&owner?.session===p.selectedSession&&owner.frame===p.frame&&owner.loader===p.loader);
  const events=p.log.filter(e=>e.params.requestId===rows[0].network&&
    ['Network.requestWillBeSent','Network.responseReceived','Network.loadingFinished','Network.loadingFailed'].includes(e.method));
  require(events.map(e=>e.method).join(',')==='Network.requestWillBeSent,Network.responseReceived,Network.loadingFinished');
  const op=verifyPair({sessionId:proof.startSessionId,params:events[0].params},proof,{...owner,campaignPage:page});
  const response=events[1].params,r=response.response,end=events[2].params;
  require(response.frameId===owner.frame&&response.loaderId===owner.loader&&response.type==='Stylesheet'&&
    r?.url===logoURL&&r.status===200&&r.mimeType==='text/css'&&!r.fromDiskCache&&!r.fromServiceWorker&&!r.fromPrefetchCache&&
    Number.isSafeInteger(end.encodedDataLength)&&end.encodedDataLength>=rows[0].bytes);
  const delivery=p.brokerDeliveries.filter(d=>d.id===op.network);
  require(op.kind==='LOGO_CSS'&&delivery.length===1&&delivery[0].handle===op.handle&&
    ['ack','terminal','response','reply','disposed'].every(k=>delivery[0][k]===true));
  // verifyPresentation has independently bound these unchanged bytes to the document receipt.
  logoDeclared(Buffer.from(p.originalHTML,'base64'));
  const fonts=p.logoGlyphs;
  if(!Array.isArray(fonts)||!fonts.length||fonts.length>32||
    !fonts.every(f=>Number.isSafeInteger(f.glyphCount)&&f.glyphCount>=0&&f.glyphCount<=1024&&
      (f.glyphCount===0||(f.isCustomFont===true&&f.familyName==='Montserrat')))||
    fonts.reduce((n,f)=>n+f.glyphCount,0)<'HIRAMEKI.DEV'.length)throw Error('RENDER_GLYPHS');
  return policyTag;
}
