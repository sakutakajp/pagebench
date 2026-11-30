import {readFileSync,fstatSync,closeSync} from 'node:fs';
import {createInterface} from 'node:readline';
import {pathToFileURL} from 'node:url';
import {Scheduler,faults} from './scheduler.mjs';
import {check,pairFaults,nodePairFacts} from './operations.mjs';
import {PinnedAgent,readResponse} from './https.mjs';
import {profile} from '../single-page-audit/audit.mjs';

const reasons=new Set('HEADER_DUPLICATE HEADER_SYNTAX HEADER_AUTHORITY HEADER_PURPOSE HEADER_SHAPE HEADER_COVERAGE REQUEST BODY METHOD REDIRECT MIME TLS HEADERS DNS STOPPED ORIGIN BEACON OWNER FRAME PAIR REPLAY LIMIT NAVIGATION CANCELLED BYTES RESPONSE_HEADERS ENCODING HTTP_STATUS HOP_HEADERS TRUNCATED REFERER UA UPGRADE TRANSPORT CONNECTION_LIMIT CREDENTIAL SCOPE CLEANUP RESOURCE_TYPE'.split(' '));
for(const reason of [...faults,...pairFaults])reasons.add(reason);
export async function serve(input,write,agent,read,expectedWitness='STRICT'){
  let scheduler,receipt,stopped=false;
  function fail(code,handle=null,pairEvidence=null){
    if(stopped)return;
    const capacity=scheduler?{permitPeak:scheduler.peak,httpPeak:scheduler.ops.peak,queued:scheduler.queued,resumed:scheduler.resumed}:null;
    stopped=true;scheduler?.stop();
    write({handle,error:reasons.has(code)?code:'UNKNOWN',capacity,pairEvidence});
  }
  const timer=setInterval(()=>scheduler?.expire(),100);timer.unref();
  try{
    for await(const line of input){
      if(stopped)break;
      if(line.length>524288)throw Error('PAIR_MESSAGE');
      const v=JSON.parse(line);
      try{
        if(v.op==='close'){receipt=scheduler?.receipt();break;}
        if(!scheduler){
          check(v.op==='bind'&&['session','frame','loader'].every(k=>typeof v[k]==='string'&&v[k].length>0&&v[k].length<=256),'OWNER');
          check(['STRICT','PREFETCH_FETCH'].includes(v.witness)&&
            (expectedWitness===null||expectedWitness===v.witness),'JS_WITNESS');
          scheduler=new Scheduler({session:v.session,frame:v.frame,loader:v.loader,witness:v.witness},read,write,fail,profile.ua);
        }else if(v.op==='pair')scheduler.add(v.start,v.pause);
        else if(v.op==='release')scheduler.release(v.handle,v.network);
        else throw Error('OWNER');
      }catch(e){
        const pairEvidence=v.op==='pair'&&scheduler&&pairFaults.includes(e.message)?nodePairFacts(v.start,v.pause,scheduler.owner):null;
        fail(e.message,v.pause?.params?.requestId??null,pairEvidence);break;
      }
    }
  }catch(e){fail(e.message)}
  clearInterval(timer);scheduler?.stop();
  await Promise.allSettled(scheduler?.tasks??[]);
  try{await agent.close()}catch(e){fail(e.message)}
  if(!stopped&&receipt)write(receipt);else process.exitCode=1;
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  // Refuse interactive or piped standalone calls without the producing parent.
  let allowed=false,witness;
  try{
    check(process.argv.length===2&&/^[0-9]+$/.test(process.env.PB_GRANT_FD||''),'OWNER');
    const fd=Number(process.env.PB_GRANT_FD);check(fd>2&&fstatSync(fd).isFIFO(),'OWNER');
    const data=readFileSync(fd);closeSync(fd);check(data.length<512,'OWNER');
    const grant=JSON.parse(data);witness=grant.pairWitness;
    check(['STRICT','PREFETCH_FETCH'].includes(witness),'OWNER');
    const args=readFileSync('/proc/'+process.ppid+'/cmdline','utf8').split('\0').filter(Boolean);
    allowed=args.length===5&&args[0]==='/usr/bin/python3'&&args.slice(1).join(' ')==='-I -B tools/pair-evidence/producer.py --staging'&&
      grant.closed===true&&grant.attempt===1&&grant.job==='staging'&&/^[1-9][0-9]{0,14}$/.test(grant.run)&&
      /^[0-9a-f]{40}$/.test(grant.head)&&grant.binary==='08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb';
  }catch{}
  if(!allowed){process.stdout.write(JSON.stringify({error:'OWNER'})+'\0');process.exit(1);}
  const a=new PinnedAgent();
  process.stdout.write(JSON.stringify({ready:true})+'\0');
  await serve(createInterface({input:process.stdin,crlfDelay:Infinity}),o=>process.stdout.write(JSON.stringify(o)+'\0'),a,
    (op,signal,charge)=>readResponse(op,signal,charge,{agent:a,ua:profile.ua}),witness);
}
