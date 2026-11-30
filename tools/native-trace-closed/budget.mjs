// Derivative of Slot50's closed-only accounting. Its disposition, ACK,
// terminal, cap, queue and abort ordering remain unchanged. Diagnostics label
// the deciding branch before stopping, then correlate only bounded enums.
import {AsyncLocalStorage} from 'node:async_hooks';
import {DOCUMENT,FONT} from '../font-ab-closed/config.mjs';
import {BUDGET_REASONS,BUDGET_PATHS} from '../mobile-baseline-closed/budget.mjs';
import {recordDenial} from './private-denials.mjs';
export {BUDGET_REASONS,BUDGET_PATHS,validBudget} from '../mobile-baseline-closed/budget.mjs';

const LIMIT=400,MAX_ACTIVE=6,REPORT_MAX=65535;
const identity = x=>typeof x==='string'&&x.length>0&&x.length<=256;
const pathClass = url=>url===DOCUMENT?'FIXED_DOCUMENT':url===FONT?'FIXED_FONT':typeof url==='string'&&url.length?'OTHER_REDACTED':'MISSING';
const fixedPolicy = reason=>BUDGET_REASONS.includes(reason)?reason:
  ['DUPLICATE_FONT_ID','IDENTITY','OBSERVER_UNKNOWN'].includes(reason)?'BINDING':
  ['LOCAL_INFLIGHT_LIMIT','LOCAL_EVENT_LIMIT'].includes(reason)?'LIMIT':
  reason==='NAVIGATION'?'SCOPE':'FIXTURE_POLICY';

export const CAUSES=Object.freeze(['AFTER_STOP','AFTER_CLEANUP','PAUSE_401','SESSION_SCOPE',
  'HANDLE_INVALID','NETWORK_INVALID','HANDLE_REUSED','NETWORK_REUSED','TERMINAL_BEFORE_PAUSE',
  'POLICY_REJECT','COMMAND_HANDLE_MISMATCH','COMMAND_SESSION_MISMATCH','COMMAND_HANDLE_INVALID',
  'RESERVATION_STOPPED','STOP_AFTER_RESERVATION','UNKNOWN']);
const PHASES=['RECEIVE','REQUEST','POLICY','COMMAND','ACQUIRE','BEFORE_RELEASE'];
const WINDOWS=['SETUP','LIGHTHOUSE','POST_LIGHTHOUSE','FONT_OBSERVATION','CLEANUP'];
const COMMANDS=['NONE','CONTINUE','FULFILL','ABORT'];
const TYPES=['Document','Font','Other','UNKNOWN'];
const PRIOR=['NONE','PAUSED','ISSUED','ACK_ONLY','TERMINAL_ONLY','COMPLETE','ORPHAN_TERMINAL','UNKNOWN'];
const POLICY=['NONE','SCOPE','STAGE_OR_REDIRECT','METHOD_OR_CREDENTIAL','FIXED_ROUTE','LOCAL_EVENT_LIMIT','IDENTITY',
  'NAVIGATION','DUPLICATE_FONT_ID','OBSERVER_UNKNOWN','LOCAL_INFLIGHT_LIMIT','UNKNOWN'];
const FAULTS=['UNBOUND_COMMAND','INVALID_TERMINAL_ID','ORPHAN_LIMIT','FOREIGN_ROW','DUPLICATE_TERMINAL',
  'TERMINAL_BEFORE_ISSUE','FAILED_TERMINAL','DISPOSITION_FAILED','INPUT_UNKNOWN','BAD_ACK','JOURNAL_UNCONFIRMED'];
const fixedCommand=m=>m==='Fetch.continueRequest'?'CONTINUE':m==='Fetch.fulfillRequest'?'FULFILL':m==='Fetch.failRequest'?'ABORT':'NONE';
const count=n=>Number.isSafeInteger(n)&&n>=0&&n<=REPORT_MAX;
const exact=(obj,keys)=>!!obj&&typeof obj==='object'&&!Array.isArray(obj)&&Object.keys(obj).length===keys.length&&keys.every(k=>Object.hasOwn(obj,k));
const state=r=>r.done?'COMPLETE':r.end?'TERMINAL_ONLY':r.ack?'ACK_ONLY':r.issued?'ISSUED':'PAUSED';
const privatePath=url=>url==='http://127.0.0.1:47500/closed-prefetch.txt'?'FIXED_PREFETCH':pathClass(url);

export function validBranches(v) {
  if(!exact(v,['first','causes','total','coverage','fault'])||!count(v.total)||
    !['COMPLETE','INCOMPLETE'].includes(v.coverage)||!Array.isArray(v.causes)||v.causes.length!==CAUSES.length||
    !Array.from(v.causes).every(count)||Math.min(REPORT_MAX,v.causes.reduce((a,b)=>a+b,0))!==v.total)return false;
  if(v.fault!==null&&(v.coverage!=='INCOMPLETE'||!exact(v.fault,['code','window'])||!FAULTS.includes(v.fault.code)||!WINDOWS.includes(v.fault.window)))return false;
  const f=v.first;
  if(!v.total)return f===null;
  return exact(f,['cause','phase','window','command','route','kind','prior','policy'])&&CAUSES.includes(f.cause)&&
    v.causes[CAUSES.indexOf(f.cause)]>0&&PHASES.includes(f.phase)&&WINDOWS.includes(f.window)&&
    COMMANDS.includes(f.command)&&BUDGET_PATHS.includes(f.route)&&TYPES.includes(f.kind)&&PRIOR.includes(f.prior)&&POLICY.includes(f.policy);
}
export function validDispositions(d) {
  const keys=['pauses','issued','finished','denied','abort_sent','abort_ack','unresolved','complete'];
  if(!exact(d,keys)||!keys.slice(0,7).every(k=>count(d[k]))||typeof d.complete!=='boolean'||
    d.issued>LIMIT||d.issued>d.pauses||d.finished>d.issued||d.denied>d.pauses||d.abort_sent>d.denied||d.abort_ack>d.abort_sent||
    d.unresolved!==Math.max(0,d.pauses-d.finished-d.abort_ack))return false;
  return !d.complete || (d.pauses>0&&d.unresolved===0&&d.pauses===d.finished+d.abort_ack&&
    d.issued===d.finished&&d.denied===d.abort_sent&&d.abort_sent===d.abort_ack);
}

export class ClosedBudget {
  #pauses=0; #issued=0; #peak=0; #active=0; #done=0; #denials=0;
  #gap=false; #stopped=false; #closing=false;
  #handles=new Map(); #byNetwork=new Map(); #orphanTerminals=new Set(); #waiters=[];
  #reasons=BUDGET_REASONS.map(()=>0); #paths=BUDGET_PATHS.map(()=>0); #joint=Array(BUDGET_REASONS.length*BUDGET_PATHS.length).fill(0);

  #abortSent=0; #abortAck=0; #abortedHandles=new Set(); #dispositionGap=false;
  #first=null; #fault=null; #counts=CAUSES.map(()=>0); #window='SETUP'; #detailGap=false;
  markPhase(window) {
    if(WINDOWS.includes(window))this.#window=window;
    else this.#detailGap=true;
  }
  anomaly(code) {
    this.#fault??={code,window:this.#window};
    this.#detailGap=true;
  }
  branches(){return {first:this.#first&&{...this.#first},causes:[...this.#counts],total:this.#denials,
    coverage:this.#detailGap||this.#dispositionGap?'INCOMPLETE':'COMPLETE',fault:this.#fault&&{...this.#fault}};}
  abortSent(row) {
    // Preserve the historic abort even when its evidence is ambiguous.
    const unique=identity(row.handle)&&identity(row.session)&&row.detail!=='HANDLE_REUSED'&&
      !this.#abortedHandles.has(row.handle)&&this.#abortedHandles.size<=LIMIT&&!row.abortStarted&&!row.issued;
    if(!unique)this.#dispositionGap=true;
    else this.#abortedHandles.add(row.handle);
    row.abortStarted=true;this.#abortSent=this.#increment(this.#abortSent);
  }
  abortConfirmed(row) {
    if(!row.abortStarted||row.abortFinished||!row.denied){this.#dispositionGap=true;return;}
    row.abortFinished=true;this.#abortAck=this.#increment(this.#abortAck);
  }
  dispositions() {
    const unresolved=Math.max(0,this.#pauses-this.#done-this.#abortAck);
    return {pauses:this.#pauses,issued:this.#issued,finished:this.#done,denied:this.#denials,abort_sent:this.#abortSent,
      abort_ack:this.#abortAck,unresolved,complete:this.#pauses>0&&!this.#dispositionGap&&!this.#detailGap&&
      this.#pauses===this.#done+this.#abortAck&&this.#denials===this.#abortSent&&this.#abortAck===this.#abortSent&&
      this.#issued===this.#done&&this.#active===0&&this.#waiters.length===0};
  }
  #increment(n) {if(n===REPORT_MAX){this.#dispositionGap=true;this.#gap=true;return n;}return n+1;}
  begin(event,session,primary) {
    this.#pauses=this.#increment(this.#pauses);
    const row={handle:event?.requestId,network:event?.networkId,session,
      path:pathClass(event?.request?.url),privatePath:privatePath(event?.request?.url),
      kind:TYPES.includes(event?.resourceType)?event.resourceType:'UNKNOWN',
      prior:'NONE',detail:null,error:null,denied:false,issued:false,ack:false,end:false,done:false};
    const reject=(code,detail)=>{row.error=code;row.detail=detail;};
    if(this.#closing)reject('STOPPED','AFTER_CLEANUP');
    else if(this.#stopped)reject('STOPPED','AFTER_STOP');
    else if(this.#pauses>LIMIT)reject('LIMIT','PAUSE_401');
    else if(!identity(session)||session!==primary)reject('SCOPE','SESSION_SCOPE');
    else if(!identity(row.handle))reject('BINDING','HANDLE_INVALID');
    else if(!identity(row.network))reject('BINDING','NETWORK_INVALID');
    else if(this.#handles.has(row.handle)){row.prior=state(this.#handles.get(row.handle));reject('BINDING','HANDLE_REUSED');}
    else if(this.#byNetwork.has(row.network)){row.prior=state(this.#byNetwork.get(row.network));reject('BINDING','NETWORK_REUSED');}
    else if(this.#orphanTerminals.has(row.network)){row.prior='ORPHAN_TERMINAL';reject('BINDING','TERMINAL_BEFORE_PAUSE');}
    else {this.#handles.set(row.handle,row);this.#byNetwork.set(row.network,row);}
    return row;
  }
  deny(row,reason,phase='POLICY',command='NONE',original=null,override=null) {
    if(!row.denied){
      const cause=override??row.detail??(phase==='POLICY'?'POLICY_REJECT':'UNKNOWN');
      const policy=original==null?'NONE':POLICY.includes(original)?original:'UNKNOWN';
      // These labels originate only at the bounded call sites below.
      this.#counts[CAUSES.indexOf(cause)]=this.#increment(this.#counts[CAUSES.indexOf(cause)]);
      this.#first??={cause,phase,window:this.#window,command,route:row.path,kind:row.kind,prior:row.prior,policy};
      row.denied=true;this.#denials=this.#increment(this.#denials);
      const r=BUDGET_REASONS.indexOf(reason),p=BUDGET_PATHS.indexOf(row.path);
      if(r<0||p<0||r===BUDGET_REASONS.indexOf('UNKNOWN')){this.#gap=true;this.#detailGap=true;}
      const i=r<0?BUDGET_REASONS.indexOf('UNKNOWN'):r;
      const j=p<0?3:p;this.#reasons[i]=this.#increment(this.#reasons[i]);this.#paths[j]=this.#increment(this.#paths[j]);
      this.#joint[i*BUDGET_PATHS.length+j]=this.#increment(this.#joint[i*BUDGET_PATHS.length+j]);
      // Stop reservations before any fallible IO. Recording cannot enable IO.
      this.stop();
      try {if(!recordDenial('CDP',BUDGET_REASONS[i],row.privatePath))this.anomaly('JOURNAL_UNCONFIRMED');}
      catch {this.anomaly('JOURNAL_UNCONFIRMED');}
    }
    this.stop();
  }
  stop(gap=false) {
    this.#gap ||= gap; this.#stopped=true;
    for(const waiter of this.#waiters.splice(0))waiter.reject(Error('STOPPED'));
  }
  cleanup() {
    this.#closing=true;this.markPhase('CLEANUP');
    if(this.#active || this.#waiters.length || this.#done!==this.#pauses)this.stop(true);
  }
  async acquire(row) {
    if(this.#closing||this.#stopped||row.error||row.denied||row.issued||row.end ||
       this.#byNetwork.get(row.network)!==row)throw Error('STOPPED');
    if(this.#active<MAX_ACTIVE){this.#issue(row);return;}
    await new Promise((resolve,reject)=>this.#waiters.push({row,resolve,reject}));
  }
  #issue(row) {row.issued=true;this.#issued++;this.#active++;this.#peak=Math.max(this.#peak,this.#active);}
  #maybeRelease(row) {
    if(!row.ack || !row.end)return;
    row.done=true;this.#done++;this.#active--;
    if(!this.#stopped&&!this.#closing&&this.#waiters.length){const w=this.#waiters.shift();this.#issue(w.row);w.resolve();}
  }
  acknowledge(row) {
    if(row.ack||!row.issued||row.denied){this.anomaly('BAD_ACK');this.stop(true);throw Error('ACK');}
    row.ack=true;this.#maybeRelease(row);
  }
  terminal(id,session,primary,success) {
    if(session!==primary || !primary)return true;
    if(!identity(id)){this.anomaly('INVALID_TERMINAL_ID');this.stop(true);return false;}
    const row=this.#byNetwork.get(id);
    if(!row){
      // A local non-intercepted resource can have a terminal. Never use it
      // to release another handle or allow a later pause reusing that ID.
      if(this.#orphanTerminals.size>=LIMIT&&!this.#orphanTerminals.has(id)){this.anomaly('ORPHAN_LIMIT');this.stop(true);return false;}
      this.#orphanTerminals.add(id);return true;
    }
    const fault=row.session!==session?'FOREIGN_ROW':row.end?'DUPLICATE_TERMINAL':!row.issued?'TERMINAL_BEFORE_ISSUE':!success?'FAILED_TERMINAL':null;
    if(fault){this.anomaly(fault);this.stop(true);return false;}
    row.end=true;this.#maybeRelease(row);return true;
  }
  complete(){return this.#pauses>0&&!this.#stopped&&!this.#gap&&this.#active===0&&this.#done===this.#pauses&&this.#waiters.length===0;}
  snapshot() {return {pauses:this.#pauses,issued:this.#issued,active:this.#active,peak:this.#peak,
    completed:this.#done,queued:this.#waiters.length,denials:this.#denials,reasons:[...this.#reasons],paths:[...this.#paths],by_reason_path:[...this.#joint],
    coverage:this.#gap?'INCOMPLETE':'COMPLETE',healthy:!this.#stopped&&!this.#gap};}
}

export function withClosedBudget(Base) {
  const scope=new AsyncLocalStorage();
  return class extends Base {
    closedBudget=new ClosedBudget();
    async receive(raw) {
      let m;
      if(typeof raw==='string'&&raw.length<=1048576){try{m=JSON.parse(raw);}catch{}}
      if(!m){this.closedBudget.anomaly('INPUT_UNKNOWN');this.closedBudget.stop(true);return super.receive(raw);}
      if(m.method==='Fetch.requestPaused'){
        const row=this.closedBudget.begin(m.params,m.sessionId,this.primary);
        if(m.sessionId!==this.primary||this.stopping||this.closedBudget.snapshot().healthy===false) {
          this.closedBudget.deny(row,row.error??'STOPPED','RECEIVE');
          if(!this.stopping)this.fail('FIXTURE_STOP');
          return;
        }
        return scope.run(row,()=>super.receive(raw));
      }
      if(['Network.loadingFinished','Network.loadingFailed'].includes(m.method) &&
         !this.closedBudget.terminal(m.params?.requestId,m.sessionId,this.primary,m.method==='Network.loadingFinished')){
        this.fail('FIXTURE_RESPONSE');return;
      }
      return super.receive(raw);
    }
    async #abort(row,reason,phase,command='NONE',detail=null) {
      this.closedBudget.deny(row,reason,phase,command,null,detail);
      try {
        if(!this.stopping&&identity(row.handle)&&row.session===this.primary){
          this.closedBudget.abortSent(row);
          await super.call('Fetch.failRequest',{requestId:row.handle,errorReason:'BlockedByClient'},row.session);
          this.closedBudget.abortConfirmed(row);this.abortAck++;
        }
      }finally{this.fail('FIXTURE_STOP');}
    }
    async request(event,id) {
      const row=scope.getStore()??this.closedBudget.begin(event,id,this.primary);
      // Keep the inherited narrower checks, including its duplicate abort.
      // For a ledger-only identity conflict no subsequent call may allow IO.
      if(row.error && row.error!=='BINDING')return this.#abort(row,row.error,'REQUEST');
      row.previousPolicy=this.localReason;
      return scope.run(row,()=>super.request(event,id));
    }
    async call(method,params,session) {
      if(!['Fetch.failRequest','Fetch.continueRequest','Fetch.fulfillRequest'].includes(method))
        return super.call(method,params,session);
      const row=scope.getStore();
      if(!row || params?.requestId!==row.handle || session!==row.session || !identity(row.handle)){
        if(row)this.closedBudget.deny(row,'BINDING','COMMAND',fixedCommand(method),null,
          params?.requestId!==row.handle?'COMMAND_HANDLE_MISMATCH':session!==row.session?'COMMAND_SESSION_MISMATCH':'COMMAND_HANDLE_INVALID');
        else {this.closedBudget.anomaly('UNBOUND_COMMAND');this.closedBudget.stop(true);}
        this.fail('FIXTURE_STOP');throw Error('UNBOUND_COMMAND');
      }
      if(method==='Fetch.failRequest'){
        this.closedBudget.deny(row,row.error??fixedPolicy(this.localReason),'POLICY','ABORT',row.previousPolicy?'UNKNOWN':this.localReason);
        this.closedBudget.abortSent(row);
        const ack=await super.call(method,params,session);
        this.closedBudget.abortConfirmed(row);return ack;
      }
      if(row.error){await this.#abort(row,row.error,'COMMAND',fixedCommand(method));throw Error('BUDGET_STOP');}
      try{await this.closedBudget.acquire(row);}
      catch{await this.#abort(row,'STOPPED','ACQUIRE',fixedCommand(method),'RESERVATION_STOPPED');throw Error('BUDGET_STOP');}
      if(this.stopping || !this.closedBudget.snapshot().healthy){await this.#abort(row,'STOPPED','BEFORE_RELEASE',fixedCommand(method),'STOP_AFTER_RESERVATION');throw Error('BUDGET_STOP');}
      // For the relay, super.call reads the real fixture and resolves only
      // after Chrome's fulfill ACK. Native continue resolves on its own ACK.
      try {const result=await super.call(method,params,session);this.closedBudget.acknowledge(row);return result;}
      catch{this.closedBudget.anomaly('DISPOSITION_FAILED');this.closedBudget.stop(true);this.fail('FIXTURE_RESPONSE');throw Error('DISPOSITION_FAILED');}
    }
    fail(code){this.closedBudget?.stop();return super.fail(code);}
    beginCleanup(){this.closedBudget.cleanup();return super.beginCleanup();}
  };
}
