import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {createInterface} from 'node:readline';
import {serve} from '../sitemap-series/runtime/channel.mjs';
import {outgoing} from '../sitemap-series/runtime/https.mjs';
import {limits,verifyMime} from '../sitemap-series/runtime/operations.mjs';
import {profile} from '../single-page-audit/audit.mjs';
import {selectPage} from '../sitemap-series/target.mjs';
import {fixture} from './fixture.mjs';
const page=selectPage(49),{html,script}=fixture(process.argv[2]);
const font=readFileSync(new URL('../ja-font-roles/NotoSansJP-Regular.otf',import.meta.url));
if(font.length!==4548208||createHash('sha256').update(font).digest('hex')!=='34b41de3f65166440ea2ce40121eb1c9b9c2bb92d188bd32a8e6091cd92316db')throw Error('FONT_PIN');
const files=new Map([[page.url,['Document','text/html',Buffer.from(html)]],
  [new URL('/_nuxt/fixture.js',page.url).href,['Script','text/javascript',Buffer.from(script)]],
  [new URL('/font/NotoSansJP-Regular.otf',page.url).href,['Font','font/otf',font]]]);
const write=v=>process.stdout.write(JSON.stringify(v)+'\0');
write({ready:true});
await serve(createInterface({input:process.stdin,crlfDelay:Infinity}),write,{close(){}},async(op,signal,charge,parent)=>{
  const f=files.get(op.url);
  if(!f||op.type!==f[0]||op.method!=='GET'||signal.aborted||f[2].length>limits.response)throw Error('SCOPE');
  outgoing(op,profile.ua,parent,page);verifyMime(op,f[1]);files.delete(op.url);charge(f[2].length);
  return {responseCode:200,mime:f[1],bytes:f[2].length,body:f[2].toString('base64'),
    responseHeaders:[{name:'Content-Type',value:f[1]},{name:'Cache-Control',value:'no-store'}]};
},'OTHER_FETCH',page);
