import {browser} from '../signed-stable/profile.mjs';
// Only the fixed controller can provide the private pipe grant. No service credential
// enters this process. Per-page scope is not accepted from the browser channel.
import {readFileSync,realpathSync,readlinkSync,fstatSync,closeSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createInterface} from 'node:readline';
import {serve} from './runtime/channel.mjs';
import {PinnedAgent,readResponse} from './runtime/https.mjs';
import {profile} from '../single-page-audit/audit.mjs';
import {selectPage,planDigest} from './target.mjs';
const root=fileURLToPath(new URL('../../',import.meta.url)).replace(/\/$/,'');
const entry='tools/sitemap-series/runner.py';
const entryHash='bd86248570342c7e16a9f000a29e98c64cae3eb3a7d4f6c42b81db73f3ed27cf';
export function owner(pid,grant,env,mode='--page') {
  if(!grant||Object.keys(grant).sort().join(',')!=='attempt,binary,closed,endpointWitness,head,index,job,moduleWitness,pairWitness,plan,product,profile,run' ||
    ![113,114,115,116,117,118,119,120,122,123,124,125,126,128,129].includes(grant.index) || grant.plan!==planDigest || mode!=='--page' ||
    grant.attempt!==1 || grant.closed!==true || grant.job!=='staging' ||
    grant.moduleWitness!=='DYNAMIC_LITERAL_LOADED'||grant.endpointWitness!=='CLOSED_JA_FONT_ROLES_AND_ENDPOINT'||
    grant.pairWitness!=='OTHER_FETCH'||grant.run!==env.PB_RUN||!/^[1-9][0-9]{0,14}$/.test(grant.run)||
    grant.head!==env.PB_HEAD||!/^[0-9a-f]{40}$/.test(grant.head)||
    grant.profile!==browser.series || grant.product!==browser.product ||
    grant.binary!==browser.binary)return false;
  const proc='/proc/'+pid;
  return readFileSync(proc+'/cmdline').equals(Buffer.from(['/usr/bin/python3','-I','-B',entry,mode,String(grant.index),''].join('\0'))) &&
    readlinkSync(proc+'/exe')===realpathSync('/usr/bin/python3') && realpathSync(proc+'/cwd')===root &&
    createHash('sha256').update(readFileSync(root+'/'+entry)).digest('hex')===entryHash;
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href) {
  let page;
  try {
    if(process.argv.length!==2||!/^\d+$/.test(process.env.PB_GRANT_FD??''))throw Error();
    const fd=Number(process.env.PB_GRANT_FD);
    if(fd<=2||!fstatSync(fd).isFIFO())throw Error();
    const b=readFileSync(fd);closeSync(fd);if(b.length>=768)throw Error();
    const g=JSON.parse(b);if(!owner(process.ppid,g,process.env))throw Error();
    page=selectPage(g.index);
  }catch{process.stdout.write('{"error":"OWNER"}\0');process.exit(1)}
  const agent=new PinnedAgent();
  process.stdout.write('{"ready":true}\0');
  await serve(createInterface({input:process.stdin,crlfDelay:Infinity}),o=>process.stdout.write(JSON.stringify(o)+'\0'),agent,
     (op,signal,charge,parent)=>readResponse(op,signal,charge,{agent,ua:profile.ua,parent,page}),'OTHER_FETCH',page);
}
