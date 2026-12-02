import {directoryProof} from './directory.mjs';
import {createHash} from 'node:crypto';
import {documentFor} from './target.mjs';
import {classify} from './runtime/operations.mjs';
import {isMath,mathResourceCheck,checkMathLogoMime} from './runtime/math-assets.mjs';
import {htmlProof, renderProof} from './html.mjs';
export function verifyPresentation(input, page) {
  const docs=input.operations.filter(o=>o.type==='Document');
  if (docs.length!==1 || docs[0].url!==documentFor(page) || docs[0].method!=='GET' ||
      docs[0].mime!=='text/html' || typeof input.originalHTML!=='string' ||
      input.originalHTML.length>349528) throw Error('DOCUMENT_SOURCE');
  const bytes=Buffer.from(input.originalHTML,'base64');
  const row=input.brokerDeliveries.filter(d=>d.id===docs[0].network);
  if(bytes.toString('base64')!==input.originalHTML || bytes.length!==docs[0].bytes ||
    row.length!==1 || row[0].documentBodyDigest!==createHash('sha256').update(bytes).digest('hex') ||
    !['reply','ack','response','terminal','disposed'].every(k=>row[0][k]===true))throw Error('DOCUMENT_DELIVERY');
  if (isMath(page)) {
    const check = mathResourceCheck(page,()=>bytes);
    const starts = new Map();
    for (const {method,params} of input.log) {
      if (method !== 'Network.requestWillBeSent') continue;
      if (starts.has(params.requestId)) throw Error('DOCUMENT_DELIVERY');
      starts.set(params.requestId,params);
    }
    for (const op of input.operations) {
      const event = starts.get(op.network);
      if (!event || event.type !== op.type || event.request.url !== op.url ||
          event.request.method !== op.method) throw Error('DOCUMENT_DELIVERY');
      const kind = classify(event,op.type,page);
      const classified = {...op,kind};
      check(classified);
      checkMathLogoMime(page,classified,op.mime);
    }
  }
  const h=htmlProof(page,bytes);
  const proof=renderProof(page,h,input.existingDocument,input.headingGlyphs);
  const directory=directoryProof(page,bytes,input.existingDocument.directory,input);
  if (directory) proof.directory=directory;
  return proof;
}
