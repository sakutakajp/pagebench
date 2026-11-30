// Only inherited process IPC accepts operations. The browser has no such fd.
import {fork} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {privateOrigin} from './source.mjs';
import {assets} from './resources.mjs';
const file=fileURLToPath(import.meta.url);
const fixed=(m,k)=>m&&Object.keys(m).length===k.length&&k.every(x=>Object.hasOwn(m,x));
if(process.argv[1]===file&&process.send){
  const source=await privateOrigin(),cancel=new AbortController();
  let last=0,active=0,closing=false,finishing=false,broken=false,revoked=false;
  async function drain(){
    if(!closing||active||finishing)return;
    finishing=true;
    try{await source.close();if(process.connected)
      await new Promise((ok,no)=>process.send({counts:source.counts},e=>e?no(e):ok()));}
    catch{broken=true;}
    finally{if(broken)process.exitCode=1;if(process.connected)process.disconnect();}
  }
  function stop(failed){
    broken||=failed;closing=true;cancel.abort();void drain();
  }
  process.once('disconnect',()=>stop(!finishing));
  process.on('message',async m=>{
    if(fixed(m,['cancel'])&&m.cancel===true){revoked=true;cancel.abort();return;}
    if(fixed(m,['close'])&&m.close===true){closing=true;await drain();return;}
    if(closing||revoked||!fixed(m,['id','key'])||m.id!==last+1||m.id>400||active>=6||!Object.hasOwn(assets,m.key)){
      stop(true);return;
    }
    last++;active++;
    try{const response=await source.read(m.key,cancel.signal);
      if(!closing&&process.connected)process.send({id:m.id,response},e=>{if(e)stop(true);});}
    catch{if(revoked&&process.connected)process.send({id:m.id,failed:true},e=>{if(e)stop(true);});else stop(true);}
    finally{active--;await drain();}
  });
  process.send({ready:true});
}

export async function openWorker(){
  const p=fork(file,[],{env:{PATH:'/usr/bin:/bin',LANG:'C'},execArgv:[],stdio:['ignore','ignore','ignore','ipc']});
  let ready,done,receipt,seq=0;
  const pending=new Map(),started=new Promise((ok,no)=>{ready={ok,no};});
  const ended=new Promise(ok=>{done=ok;});
  const terminate=()=>{if(p.exitCode===null)p.kill('SIGKILL');};
  p.on('error',()=>{ready.no(Error('SOURCE_START'));terminate();});
  p.on('exit',(code,signal)=>{ready.no(Error('SOURCE_EXIT'));for(const x of pending.values())x.no(Error('SOURCE_EXIT'));pending.clear();done(code===0&&!signal);});
  p.on('message',m=>{
    if(fixed(m,['ready'])&&m.ready===true)return ready.ok();
    if(fixed(m,['counts'])){receipt=m.counts;return;}
    const x=pending.get(m?.id);
    if(x&&fixed(m,['id','failed'])&&m.failed===true){pending.delete(m.id);x.no(Error('SOURCE_CANCELLED'));return;}
    if(!x||!fixed(m,['id','response'])){terminate();return;}pending.delete(m.id);x.ok(m.response);
  });
  const t=setTimeout(terminate,5000);
  try{await started;}finally{clearTimeout(t);}
  return {read(key){
    if(!Object.hasOwn(assets,key)||seq>=400||pending.size>=6||!p.connected)return Promise.reject(Error('SOURCE_BOUNDS'));
    const id=++seq;return new Promise((ok,no)=>{pending.set(id,{ok,no});p.send({id,key},e=>{if(e)terminate();});});
  },cancel(){if(p.connected)p.send({cancel:true},e=>{if(e)terminate();});},async close(){
    const timer=setTimeout(terminate,4000);
    try{if(p.connected)p.send({close:true},e=>{if(e)terminate();});if(!await ended||!receipt)throw Error('SOURCE_CLEANUP');return receipt;}
    finally{clearTimeout(timer);}
  }};
}
