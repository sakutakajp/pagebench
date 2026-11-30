// Observe the closed fixture's existing teardown. All gateway calls, including
// fail(), still reach the unmodified implementation. No transport is created here.
import {isDeepStrictEqual} from 'node:util';
import {validBudget} from './budget.mjs';

const phases=['MEASURING','SEALED','CLEANUP','DISPOSED','CLIENT_CLOSE','DISCONNECTED'];
const keys=['phase','measurement','disconnect_stops','other_stop','sequence_fault','late_message','wire_error','wire_close'];
export function validShutdown(s){
  return !!s&&typeof s==='object'&&!Array.isArray(s)&&Object.keys(s).length===keys.length&&keys.every(k=>Object.hasOwn(s,k))&&
    phases.includes(s.phase)&&(s.measurement===null||validBudget(s.measurement))&&
    Number.isInteger(s.disconnect_stops)&&s.disconnect_stops>=0&&s.disconnect_stops<=2&&
    ['other_stop','sequence_fault','late_message','wire_error'].every(k=>typeof s[k]==='boolean')&&
    ['UNOBSERVED','ORDERLY','UNEXPECTED'].includes(s.wire_close);
}
export function cleanShutdown(s,finalBudget){
  if(!validShutdown(s)||!validBudget(finalBudget)||s.phase!=='DISCONNECTED'||s.disconnect_stops!==1||
    s.other_stop||s.sequence_fault||s.late_message||s.wire_error||s.wire_close!=='ORDERLY')return false;
  const b=s.measurement;
  if(!b?.healthy||b.coverage!=='COMPLETE'||b.pauses===0||b.denials!==0||
     b.pauses!==b.issued||b.issued!==b.completed||b.active!==0||b.queued!==0||finalBudget.healthy!==false)return false;
  // No other counter or coverage bit may change, including after wire close.
  const {healthy:before,...atEnd}=b;
  const {healthy:after,...atClose}=finalBudget;
  return isDeepStrictEqual(atEnd,atClose);
}
export function withMeasuredShutdown(Base){
  return class extends Base {
    #s={phase:'MEASURING',measurement:null,disconnect_stops:0,other_stop:false,sequence_fault:false,
      late_message:false,wire_error:false,wire_close:'UNOBSERVED'};
    constructor(...args){
      super(...args);
      this.wire.addEventListener('error',()=>{this.#s.wire_error=true;});
      this.wire.addEventListener('close',e=>{
        this.#s.wire_close=this.#s.phase==='DISCONNECTED'&&e.wasClean&&(e.code===1000||e.code===1005)?'ORDERLY':'UNEXPECTED';
      },{once:true});
    }
    #transition(from,to){
      if(this.#s.phase!==from)this.#s.sequence_fault=true;
      this.#s.phase=to;
    }
    sealMeasurementBudget(){
      this.#transition('MEASURING','SEALED');
      this.#s.measurement??=this.closedBudget.snapshot();
    }
    shutdownEvidence(){return structuredClone(this.#s);}
    beginCleanup(){this.#transition('SEALED','CLEANUP');return super.beginCleanup();}
    dispose(){
      if(this.#s.phase!=='CLEANUP'||this.wire.readyState!==WebSocket.OPEN)this.#s.sequence_fault=true;
      const result=super.dispose();
      this.#transition('CLEANUP','DISPOSED');
      return result;
    }
    close(){
      this.#transition('DISPOSED','CLIENT_CLOSE');
      try{return super.close();}
      finally{this.#transition('CLIENT_CLOSE','DISCONNECTED');}
    }
    fail(code){
      if(code==='CDP_LOST'&&this.#s.phase==='CLIENT_CLOSE'&&this.stopping===true&&
        this.wire.readyState===WebSocket.CLOSING&&!this.stats.fatal){
        this.#s.disconnect_stops=Math.min(2,this.#s.disconnect_stops+1);
      }else{this.#s.other_stop=true;}
      return super.fail(code);
    }
    receive(raw){
      // Normal local disconnect produces a WebSocket close frame, no CDP
      // application messages after the seal. Avoid parsing or retaining any.
      if(this.#s.phase!=='MEASURING')this.#s.late_message=true;
      return super.receive(raw);
    }
  };
}
