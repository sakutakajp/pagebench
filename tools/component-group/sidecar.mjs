// Private stdin/stdout only. No Chrome handle or live transport.
import {createInterface} from 'node:readline';
import {privateOrigin} from '../closed-resource-broker/source.mjs';
import {route} from '../closed-resource-broker/resources.mjs';
import {Broker} from './broker.mjs';
function deferred(){
  let resolve,reject;
  const promise=new Promise((yes,no)=>{resolve=yes;reject=no;});
  return {promise,resolve,reject};
}
const send=o=>process.stdout.write(JSON.stringify(o)+'\0');
const abort=new AbortController(),pending=new Map(),kinds=new Set();
let owner,frame,origin,broker,clean=false;
try {
  origin=await privateOrigin();
  broker=new Broker({read:k=>origin.read(k,abort.signal),cancel:()=>abort.abort()},()=>{});
  const input=createInterface({input:process.stdin,crlfDelay:Infinity});
  for await(const line of input){
    if(line.length>1048576)throw Error();
    const {op,s,f,p}=JSON.parse(line);
    if(op==='BIND'){
      if(owner||typeof s!=='string'||!s||typeof f!=='string'||!f)throw Error();
      owner=s;frame=f;send({ok:true});continue;
    }
    if(!owner||s!==owner)throw Error();
    if(op==='START'){broker.start(p,s,owner,frame);send({ok:true});}
    else if(op==='PAUSE'){
      const key=route(p.request?.url);
      if(!key||kinds.has(key)||pending.has(p.requestId))throw Error();
      kinds.add(key);
      const ready=deferred(),ack=deferred();
      const done=broker.pause(p,s,owner,frame,params=>{ready.resolve(params);return ack.promise;});
      done.catch(()=>ready.reject(Error()));
      const params=await ready.promise;
      pending.set(p.requestId,{ack,done});send({params});
    }else if(op==='ACK'){
      const x=pending.get(p);if(!x)throw Error();x.ack.resolve({});await x.done;pending.delete(p);send({ok:true});
    }else if(['Network.responseReceived','Network.loadingFinished','Network.loadingFailed'].includes(op)){
      broker.event(op,p,s,owner);send({ok:true});
    }else if(op==='SUMMARY'){
      const q=origin.counts;
      const passed=broker.complete()&&!pending.size&&broker.refusals===0&&q.received===5&&q.finished===5&&q.marked===1&&
        Object.keys(q.byKind).length===5&&Object.values(q.byKind).every(n=>n===1);
      send({passed,reads:q.received,finished:q.finished,marked:q.marked,acks:broker.counts.ack,
        terminals:broker.lifecycle.terminal,peak:broker.counts.peak});
    }else if(op==='CLOSE'){clean=true;break;}else throw Error();
  }
}catch{send({fault:'CLOSED_BROKER'});}
finally{
  broker?.stop(true);
  for(const {ack} of pending.values())ack.reject(Error());
  await Promise.allSettled([...pending.values()].map(x=>x.done));
  try{await origin?.close();}catch{clean=false;}
  send({closed:clean});process.exitCode=clean?0:1;
}
