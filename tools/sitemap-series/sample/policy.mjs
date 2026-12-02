import {createHash} from 'node:crypto';
import {documentFor,selectPage} from '../target.mjs';

export const documentURL='https://staging.hirameki.dev/ja/tools/novel-pdf/';
export const fontURL='https://staging.hirameki.dev/tools/fonts/HiramekiMinchoJP.sample.woff2';
export const length=139932;
export const digest='22e288dff809f7f0a476d8e48f8117fbbc9c6a3883956cc90160c24036bdfc34';
// Only the memory entry mints this capability. A serialized field cannot select it.
const fixturePages=new WeakSet();
const stagePin=Object.freeze({length,digest});
const fixturePin=Object.freeze({length:258624,digest:'a75044e4dab293c1ac7f8eba9f20df03f183f41b9319054f43b955959981632a'});
export function closedFixturePage(){
  const page=selectPage(205);
  fixturePages.add(page);
  return page;
}
export const isClosedFixture=page=>fixturePages.has(page);
export const samplePin=page=>isClosedFixture(page)?fixturePin:stagePin;
export function novel(page){
  return page?.index===205 && documentFor(page)===documentURL;
}
export function verifyBytes(response,page){
  const {length,digest}=samplePin(page);
  if(response.responseCode!==200)throw Error('HTTP_STATUS');
  if(response.mime!=='font/woff2')throw Error('MIME');
  if(response.bytes!==length || typeof response.body!=='string' ||
     response.body.length!==4*Math.ceil(length/3))throw Error('BYTES');
  const raw=Buffer.from(response.body,'base64');
  if(raw.length!==length || raw.toString('base64')!==response.body ||
    raw.toString('ascii',0,4)!=='wOF2' || createHash('sha256').update(raw).digest('hex')!==digest)throw Error('BYTES');
}
