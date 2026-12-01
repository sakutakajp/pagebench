import {readFileSync,fstatSync,closeSync} from 'node:fs';
import {createInterface} from 'node:readline';
import {pathToFileURL} from 'node:url';
import {serve} from '../ledger-outcome/channel.mjs';
import {PinnedAgent,readResponse} from '../module-parent/https.mjs';
import {profile} from '../single-page-audit/audit.mjs';
import {parentMatches,grantMatches} from './owner.mjs';

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  let allowed=false;
  try{
    if(process.argv.length===2 && /^[0-9]+$/.test(process.env.PB_GRANT_FD||'')){
      const fd=Number(process.env.PB_GRANT_FD);
      if(fd>2 && fstatSync(fd).isFIFO()){
        const data=readFileSync(fd);closeSync(fd);
        allowed=data.length<512 && parentMatches(process.ppid) && grantMatches(JSON.parse(data),process.env);
      }
    }
  }catch{}
  if(!allowed){process.stdout.write(JSON.stringify({error:'OWNER'})+'\0');process.exit(1);}
  const a=new PinnedAgent();
  process.stdout.write(JSON.stringify({ready:true})+'\0');
  await serve(createInterface({input:process.stdin,crlfDelay:Infinity}),o=>process.stdout.write(JSON.stringify(o)+'\0'),a,
    (op,signal,charge,parent)=>readResponse(op,signal,charge,{agent:a,ua:profile.ua,parent}),'OTHER_FETCH');
}
