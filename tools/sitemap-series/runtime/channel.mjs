import {refusedImage} from './image-scope.mjs';
import {Scheduler,faults} from './scheduler.mjs';
import {check,pairFaults,nodePairFacts} from './operations.mjs';
import {profile} from '../../single-page-audit/audit.mjs';

const reasons=new Set('STYLE_HINT STYLE_DOCUMENT STYLE_MIME HEADER_DUPLICATE HEADER_SYNTAX HEADER_AUTHORITY HEADER_PURPOSE HEADER_SHAPE HEADER_COVERAGE REQUEST BODY METHOD REDIRECT MIME TLS HEADERS DNS STOPPED ORIGIN BEACON OWNER FRAME PAIR REPLAY LIMIT NAVIGATION CANCELLED BYTES RESPONSE_HEADERS ENCODING HTTP_STATUS HOP_HEADERS TRUNCATED REFERER UA UPGRADE TRANSPORT CONNECTION_LIMIT CREDENTIAL SCOPE CLEANUP RESOURCE_TYPE'.split(' '));
for(const reason of [...faults,...pairFaults])reasons.add(reason);
export async function serve(input,write,agent,read,expectedWitness='STRICT',campaignPage){
  let scheduler,receipt,stopped=false;
  function fail(code,handle=null,pairEvidence=null,moduleCheck=null,ledgerFacts=null,redirect=null,imageScope=null){
    if(stopped)return;
    const capacity=scheduler?{permitPeak:scheduler.peak,httpPeak:scheduler.ops.peak,queued:scheduler.queued,resumed:scheduler.resumed}:null;
    stopped=true;scheduler?.stop();
    write({handle,error:reasons.has(code)?code:'UNKNOWN',capacity,pairEvidence,...(imageScope?{imageScope}:{}),...(campaignPage && code==='REDIRECT' && redirect?{redirect}:{}),...(moduleCheck?{moduleCheck}:{}),...(['TRANSPORT_PARENT','DYNAMIC_LITERAL'].includes(moduleCheck)&&ledgerFacts?{ledgerFacts}:{})});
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
          check((!campaignPage||Object.keys(v).sort().join(',')==='frame,loader,op,session,witness')&&v.op==='bind'&&['session','frame','loader'].every(k=>typeof v[k]==='string'&&v[k].length>0&&v[k].length<=256),'OWNER');
          check(['STRICT','OTHER_FETCH'].includes(v.witness)&&
            (expectedWitness===null||expectedWitness===v.witness),'JS_WITNESS');
          scheduler=new Scheduler({session:v.session,frame:v.frame,loader:v.loader,witness:v.witness,campaignPage},read,write,fail,profile.ua);
        }else if(v.op==='pair')scheduler.add(v.start,v.pause,v.module);
        else if(v.op==='release')scheduler.release(v.handle,v.network,v.completedScript);
        else throw Error('OWNER');
      }catch(e){
        const pairEvidence=v.op==='pair'&&scheduler&&pairFaults.includes(e.message)?nodePairFacts(v.start,v.pause,scheduler.owner):null;
        const imageScope=v.op==='pair' && scheduler ? refusedImage(scheduler.owner,v.start,v.pause,e) : null;
        fail(e.message,v.pause?.params?.requestId??null,pairEvidence,e.moduleCheck,e.ledgerFacts,null,imageScope);break;
      }
    }
  }catch(e){fail(e.message)}
  clearInterval(timer);scheduler?.stop();
  await Promise.allSettled(scheduler?.tasks??[]);
  try{await agent.close()}catch(e){fail(e.message)}
  if(!stopped&&receipt)write(receipt);else process.exitCode=1;
}
