import {logoURL,logoDeclared,logoPage,maxSheet,policyTag,fontURL,fontURLs,maxFont,validFontBytes,siteOrigin} from './logo-css.mjs';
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
  function raw(encoded,size,limit){
    require(typeof encoded==='string' && size>0 && size<=limit && encoded.length===4*Math.ceil(size/3));
    const body=Buffer.from(encoded,'base64');
    require(body.length===size&&body.toString('base64')===encoded);
    return body;
  }
  const declared=fontURLs(raw(p.sheetBody,rows[0].bytes,maxSheet));
  const externalFonts=p.operations.filter(o=>fontURL(o.url));
  require(declared && externalFonts.length===1);
  const f=externalFonts[0],fp=p.fontPause;
  require(declared.has(f.url)&&f.type==='Font'&&f.pauseType==='Font'&&f.method==='GET'&&f.mime==='font/woff2'&&fp);
  validFontBytes(raw(p.fontBody,f.bytes,maxFont));
  const fe=p.log.filter(e=>e.params.requestId===f.network&&
    ['Network.requestWillBeSent','Network.responseReceived','Network.loadingFinished','Network.loadingFailed'].includes(e.method));
  require(fe.map(e=>e.method).join(',')==='Network.requestWillBeSent,Network.responseReceived,Network.loadingFinished');
  // The response must follow the CSS terminal. The live broker also requires its release before admission.
  const fo=verifyPair({sessionId:fp.startSessionId,params:fe[0].params},fp,{...owner,campaignPage:page});
  const fr=fe[1].params,resp=fr.response;
  const cors=Object.entries(resp?.headers??{}).filter(([k])=>k.toLowerCase()==='access-control-allow-origin');
  require(op.network===rows[0].network&&op.url===logoURL&&fo.kind==='LOGO_FONT'&&fo.url===f.url&&fo.network===f.network&&fr.frameId===owner.frame&&fr.loaderId===owner.loader&&
    fr.type==='Font'&&resp.url===f.url&&resp.status===200&&resp.mimeType===f.mime&&
    !resp.fromDiskCache&&!resp.fromServiceWorker&&!resp.fromPrefetchCache&&cors.length===1&&['*',siteOrigin].includes(cors[0][1])&&
    Number.isSafeInteger(fe[2].params.encodedDataLength)&&fe[2].params.encodedDataLength>=f.bytes&&
    p.log.indexOf(events[2])<p.log.indexOf(fe[1]));
  const fd=p.brokerDeliveries.filter(d=>d.id===f.network);
  require(fd.length===1&&fd[0].handle===fo.handle&&['ack','terminal','response','reply','disposed'].every(k=>fd[0][k]===true));
  const fonts=p.logoGlyphs;
  if(!Array.isArray(fonts)||!fonts.length||fonts.length>32||
    !fonts.every(f=>Number.isSafeInteger(f.glyphCount)&&f.glyphCount>=0&&f.glyphCount<=1024&&
      (f.glyphCount===0||(f.isCustomFont===true&&f.familyName==='Montserrat')))||
    fonts.reduce((n,f)=>n+f.glyphCount,0)<'HIRAMEKI.DEV'.length)throw Error('RENDER_GLYPHS');
  return policyTag;
}
