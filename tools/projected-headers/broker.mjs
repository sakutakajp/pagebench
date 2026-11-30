import {readFileSync,fstatSync,closeSync} from 'node:fs';
import {createInterface} from 'node:readline';
import {pathToFileURL} from 'node:url';
import {Operations,check} from './operations.mjs';
import {PinnedAgent,readResponse} from './https.mjs';
import {profile} from '../single-page-audit/audit.mjs';

const reasons=new Set('HEADER_DUPLICATE HEADER_SYNTAX HEADER_AUTHORITY HEADER_PURPOSE HEADER_SHAPE HEADER_COVERAGE REQUEST BODY METHOD REDIRECT MIME TLS HEADERS DNS STOPPED ORIGIN BEACON OWNER FRAME PAIR REPLAY LIMIT NAVIGATION CANCELLED BYTES RESPONSE_HEADERS ENCODING HTTP_STATUS HOP_HEADERS TRUNCATED REFERER UA UPGRADE TRANSPORT CONNECTION_LIMIT CREDENTIAL SCOPE CLEANUP RESOURCE_TYPE'.split(' '));
export async function serve(input,write,agent,read){
  const tasks=new Set();let ops,stopping=false,closing=false,errors=0;
  function fail(err,handle=null){ops?.stop();stopping=true;if(errors++===0)write({handle,error:reasons.has(err?.message)?err.message:'UNKNOWN'});}
  try{
    for await(const line of input){
      if(line.length>524288)throw Error('LIMIT');
      const v=JSON.parse(line);
      if(v.op==='close'){closing=true;break}
      if(stopping)continue;
      if(!ops){
        check(v.op==='bind'&&['session','frame','loader'].every(k=>typeof v[k]==='string'&&v[k].length>0&&v[k].length<=256),'OWNER');
        ops=new Operations({session:v.session,frame:v.frame,loader:v.loader},read);continue;
      }
      check(v.op==='pair'&&tasks.size<6,'LIMIT');
      const t=ops.run(v.start,v.pause).then(r=>{
        if(!stopping)write({handle:v.pause.params.requestId,...r});
      }).catch(e=>fail(e,v.pause?.params?.requestId)).finally(()=>tasks.delete(t));tasks.add(t);
    }
  }catch(e){fail(e)}
  const settled=tasks.size===0;stopping=true;ops?.stop();await Promise.allSettled(tasks);
  try{await agent.close();}catch(e){fail(e)}
  if(closing&&settled&&!errors&&ops)write({closed:true,ops:ops.ids.size,bytes:ops.bytes,peak:ops.peak});
  else process.exitCode=1;
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  // Refuse interactive or piped standalone calls without the producing parent.
  let allowed=false;
  try{
    check(process.argv.length===2&&/^[0-9]+$/.test(process.env.PB_GRANT_FD||''),'OWNER');
    const fd=Number(process.env.PB_GRANT_FD);check(fd>2&&fstatSync(fd).isFIFO(),'OWNER');
    const data=readFileSync(fd);closeSync(fd);check(data.length<512,'OWNER');
    const grant=JSON.parse(data);
    const args=readFileSync('/proc/'+process.ppid+'/cmdline','utf8').split('\0').filter(Boolean);
    allowed=args.length===5&&args[0]==='/usr/bin/python3'&&args.slice(1).join(' ')==='-I -B tools/projected-headers/producer.py --staging'&&
      grant.closed===true&&grant.attempt===1&&grant.job==='staging'&&/^[1-9][0-9]{0,14}$/.test(grant.run)&&
      /^[0-9a-f]{40}$/.test(grant.head)&&grant.binary==='08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb';
  }catch{}
  if(!allowed){process.stdout.write(JSON.stringify({error:'OWNER'})+'\0');process.exit(1);}
  const a=new PinnedAgent();
  process.stdout.write(JSON.stringify({ready:true})+'\0');
  await serve(createInterface({input:process.stdin,crlfDelay:Infinity}),o=>process.stdout.write(JSON.stringify(o)+'\0'),a,
    (op,signal,charge)=>readResponse(op,signal,charge,{agent:a,ua:profile.ua}));
}
