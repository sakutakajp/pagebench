// Isolated fixture source. Exactly two in-memory responses, no transport client.
import {createInterface} from 'node:readline';
import {serve} from '../sitemap-series/runtime/channel.mjs';
import {outgoing} from '../sitemap-series/runtime/https.mjs';
import {profile} from '../single-page-audit/audit.mjs';
import {verifyMime} from '../sitemap-series/runtime/operations.mjs';
import {documentFor,selectPage} from '../sitemap-series/target.mjs';
import {specFor,fixture} from './ordinary-document.mjs';
import {addShell} from './ordinary-shell.mjs';
const index=Number(process.argv[2]),page=selectPage(index),doc=documentFor(page);
if(process.argv.length!==4||String(index)!==process.argv[2])throw Error('FIXTURE');
const spec=specFor(page,documentFor),mode=process.argv[3];
const {html,script}=mode.startsWith('shell')?addShell(fixture(spec),mode):fixture(spec,mode);
const files=new Map([[doc,['Document','text/html',html]],[new URL('/_nuxt/fixture.js',doc).href,['Script','text/javascript',script]]]);
const write=v=>process.stdout.write(JSON.stringify(v)+'\0');
write({ready:true});
await serve(createInterface({input:process.stdin,crlfDelay:Infinity}),write,{close(){}},async(op,signal,charge,parent)=>{
  const f=files.get(op.url);
  if(!f||op.type!==f[0]||op.method!=='GET'||signal.aborted)throw Error('SCOPE');
  outgoing(op,profile.ua,parent,page);files.delete(op.url);verifyMime(op,f[1]);const body=Buffer.from(f[2]);charge(body.length);
  return {responseCode:200,mime:f[1],bytes:body.length,body:body.toString('base64'),
    responseHeaders:[{name:'Content-Type',value:f[1]},{name:'Cache-Control',value:'no-store'}]};
},'OTHER_FETCH',page);
