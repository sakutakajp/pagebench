// Closed fixture admission overlay. It cannot grant a route or open a socket.
import {AsyncLocalStorage} from 'node:async_hooks';
import {DOCUMENT,FONT} from '../font-ab-closed/config.mjs';

export const BUDGET_REASONS = Object.freeze(['LIMIT','BINDING','SCOPE','STAGE_OR_REDIRECT','METHOD_OR_CREDENTIAL','FIXED_ROUTE','FIXTURE_POLICY','STOPPED','UNKNOWN']);
export const BUDGET_PATHS = Object.freeze(['FIXED_DOCUMENT','FIXED_FONT','OTHER_REDACTED','MISSING']);
const LIMIT=400, MAX_ACTIVE=6, REPORT_MAX=65535;
const identity = x=>typeof x==='string' && x.length>0 && x.length<=256;
const pathClass = url=>url===DOCUMENT?'FIXED_DOCUMENT':url===FONT?'FIXED_FONT':typeof url==='string'&&url.length?'OTHER_REDACTED':'MISSING';
const fixedPolicy = reason=>BUDGET_REASONS.includes(reason)?reason:
  ['DUPLICATE_FONT_ID','IDENTITY','OBSERVER_UNKNOWN'].includes(reason)?'BINDING':
  ['LOCAL_INFLIGHT_LIMIT','LOCAL_EVENT_LIMIT'].includes(reason)?'LIMIT':
  reason==='NAVIGATION'?'SCOPE':'FIXTURE_POLICY';

const exactKeys = ['pauses','issued','active','peak','completed','queued','denials','reasons','paths','by_reason_path','coverage','healthy'];
export function validBudget(v) {
  if(!v || Array.isArray(v) || Object.keys(v).length!==exactKeys.length || !exactKeys.every(key=>Object.hasOwn(v,key)))return false;
  const count=(x,max=REPORT_MAX)=>Number.isInteger(x)&&x>=0&&x<=max;
  const counts=(x,n)=>Array.isArray(x)&&x.length===n&&Array.from(x).every(k=>count(k));
  if(!count(v.pauses)||!count(v.issued,LIMIT)||!count(v.active,MAX_ACTIVE)||!count(v.peak,MAX_ACTIVE)||
     !count(v.completed,LIMIT)||!count(v.queued,LIMIT)||!count(v.denials)||
     typeof v.healthy!=='boolean'||!['COMPLETE','INCOMPLETE'].includes(v.coverage)||
     !counts(v.reasons,BUDGET_REASONS.length)||!counts(v.paths,BUDGET_PATHS.length)||
     !counts(v.by_reason_path,BUDGET_REASONS.length*BUDGET_PATHS.length))return false;
  if(v.active!==v.issued-v.completed||v.active>v.peak||v.peak>v.issued||
     v.queued+v.issued>v.pauses||v.denials>v.pauses||
     v.healthy&&(v.coverage!=='COMPLETE'||v.denials!==0))return false;
  const capsum=ns=>Math.min(REPORT_MAX,ns.reduce((a,b)=>a+b,0));
  if(capsum(v.reasons)!==v.denials||capsum(v.paths)!==v.denials)return false;
  const stride=BUDGET_PATHS.length;
  return v.reasons.every((n,i)=>capsum(v.by_reason_path.slice(i*stride,(i+1)*stride))===n) &&
    v.paths.every((n,i)=>capsum(v.by_reason_path.filter((_,j)=>j%stride===i))===n);
}

export class ClosedBudget {
  #pauses=0; #issued=0; #peak=0; #active=0; #done=0; #denials=0;
  #gap=false; #stopped=false; #closing=false;
  #handles=new Set(); #byNetwork=new Map(); #orphanTerminals=new Set(); #waiters=[];
  #reasons=BUDGET_REASONS.map(()=>0); #paths=BUDGET_PATHS.map(()=>0); #joint=Array(BUDGET_REASONS.length*BUDGET_PATHS.length).fill(0);

  #increment(n) {if(n===REPORT_MAX){this.#gap=true;return n;}return n+1;}
  begin(event,session,primary) {
    this.#pauses=this.#increment(this.#pauses);
    const row={handle:event?.requestId,network:event?.networkId,session,
      path:pathClass(event?.request?.url),error:null,denied:false,issued:false,ack:false,end:false,done:false};
    if(this.#closing || this.#stopped)row.error='STOPPED';
    else if(this.#pauses>LIMIT)row.error='LIMIT';
    else if(!identity(session)||session!==primary)row.error='SCOPE';
    else if(!identity(row.handle)||!identity(row.network)||this.#handles.has(row.handle)||
       this.#byNetwork.has(row.network)||this.#orphanTerminals.has(row.network))row.error='BINDING';
    else {this.#handles.add(row.handle);this.#byNetwork.set(row.network,row);}
    return row;
  }
  deny(row,reason) {
    if(!row.denied){
      row.denied=true;this.#denials=this.#increment(this.#denials);
      const r=BUDGET_REASONS.indexOf(reason),p=BUDGET_PATHS.indexOf(row.path);
      if(r<0||p<0||r===BUDGET_REASONS.indexOf('UNKNOWN'))this.#gap=true;
      const i=r<0?BUDGET_REASONS.indexOf('UNKNOWN'):r;
      const j=p<0?3:p;this.#reasons[i]=this.#increment(this.#reasons[i]);this.#paths[j]=this.#increment(this.#paths[j]);
      this.#joint[i*BUDGET_PATHS.length+j]=this.#increment(this.#joint[i*BUDGET_PATHS.length+j]);
    }
    this.stop();
  }
  stop(gap=false) {
    this.#gap ||= gap; this.#stopped=true;
    for(const waiter of this.#waiters.splice(0))waiter.reject(Error('STOPPED'));
  }
  cleanup() {
    this.#closing=true;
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
    if(row.ack||!row.issued||row.denied){this.stop(true);throw Error('ACK');}
    row.ack=true;this.#maybeRelease(row);
  }
  terminal(id,session,primary,success) {
    if(session!==primary || !primary)return true;
    if(!identity(id)){this.stop(true);return false;}
    const row=this.#byNetwork.get(id);
    if(!row){
      // A local non-intercepted resource can have a terminal. Never use it
      // to release another handle or allow a later pause reusing that ID.
      if(this.#orphanTerminals.size>=LIMIT&&!this.#orphanTerminals.has(id)){this.stop(true);return false;}
      this.#orphanTerminals.add(id);return true;
    }
    if(row.session!==session||row.end||!row.issued||!success){this.stop(true);return false;}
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
      if(!m){this.closedBudget.stop(true);return super.receive(raw);}
      if(m.method==='Fetch.requestPaused'){
        const row=this.closedBudget.begin(m.params,m.sessionId,this.primary);
        if(m.sessionId!==this.primary||this.stopping||this.closedBudget.snapshot().healthy===false) {
          this.closedBudget.deny(row,row.error??'STOPPED');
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
    async #abort(row,reason) {
      this.closedBudget.deny(row,reason);
      try {
        if(!this.stopping&&identity(row.handle)&&row.session===this.primary){
          await super.call('Fetch.failRequest',{requestId:row.handle,errorReason:'BlockedByClient'},row.session);
          this.abortAck++;
        }
      }finally{this.fail('FIXTURE_STOP');}
    }
    async request(event,id) {
      const row=scope.getStore()??this.closedBudget.begin(event,id,this.primary);
      // Keep the inherited narrower checks, including its duplicate abort.
      // For a ledger-only identity conflict no subsequent call may allow IO.
      if(row.error && row.error!=='BINDING')return this.#abort(row,row.error);
      return scope.run(row,()=>super.request(event,id));
    }
    async call(method,params,session) {
      if(!['Fetch.failRequest','Fetch.continueRequest','Fetch.fulfillRequest'].includes(method))
        return super.call(method,params,session);
      const row=scope.getStore();
      if(!row || params?.requestId!==row.handle || session!==row.session || !identity(row.handle)){
        if(row)this.closedBudget.deny(row,'BINDING');else this.closedBudget.stop(true);
        this.fail('FIXTURE_STOP');throw Error('UNBOUND_COMMAND');
      }
      if(method==='Fetch.failRequest'){
        this.closedBudget.deny(row,row.error??fixedPolicy(this.localReason));
        return super.call(method,params,session);
      }
      if(row.error){await this.#abort(row,row.error);throw Error('BUDGET_STOP');}
      try{await this.closedBudget.acquire(row);}
      catch{await this.#abort(row,'STOPPED');throw Error('BUDGET_STOP');}
      if(this.stopping || !this.closedBudget.snapshot().healthy){await this.#abort(row,'STOPPED');throw Error('BUDGET_STOP');}
      // For the relay, super.call reads the real fixture and resolves only
      // after Chrome's fulfill ACK. Native continue resolves on its own ACK.
      try {const result=await super.call(method,params,session);this.closedBudget.acknowledge(row);return result;}
      catch{this.closedBudget.stop(true);this.fail('FIXTURE_RESPONSE');throw Error('DISPOSITION_FAILED');}
    }
    fail(code){this.closedBudget?.stop();return super.fail(code);}
    beginCleanup(){this.closedBudget.cleanup();return super.beginCleanup();}
  };
}
