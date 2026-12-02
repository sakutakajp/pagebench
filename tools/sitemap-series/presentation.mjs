import {createHash} from 'node:crypto';
import {documentFor} from './target.mjs';
import {htmlProof, renderProof} from './html.mjs';
export function verifyPresentation(input, page) {
  if(page.index===205 && input.existingDocument?.novelPreview!==true)throw Error('RENDER_WITNESS');
  const docs=input.operations.filter(o=>o.type==='Document');
  if (docs.length!==1 || docs[0].url!==documentFor(page) || docs[0].method!=='GET' ||
      docs[0].mime!=='text/html' || typeof input.originalHTML!=='string' ||
      input.originalHTML.length>349528) throw Error('DOCUMENT_SOURCE');
  const bytes=Buffer.from(input.originalHTML,'base64');
  const row=input.brokerDeliveries.filter(d=>d.id===docs[0].network);
  if(bytes.toString('base64')!==input.originalHTML || bytes.length!==docs[0].bytes ||
    row.length!==1 || row[0].documentBodyDigest!==createHash('sha256').update(bytes).digest('hex') ||
    !['reply','ack','response','terminal','disposed'].every(k=>row[0][k]===true))throw Error('DOCUMENT_DELIVERY');
  const h=htmlProof(page,bytes);
  return renderProof(page,h,input.existingDocument,input.headingGlyphs);
}
