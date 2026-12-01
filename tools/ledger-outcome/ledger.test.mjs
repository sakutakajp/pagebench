import assert from 'node:assert/strict';
import test from 'node:test';
import {ModuleLedger as Observed} from './module-ledger.mjs';
import {ModuleLedger as Original} from '../module-parent/module-ledger.mjs';

const root='https://staging.hirameki.dev/_nuxt/';
const observedProof={network:'p',handle:'hp'};
function op(id,referer) {
  const headers=referer ? {Referer:referer} : {};
  return {kind:'NUXT_STATIC',type:'Script',method:'GET',network:id,handle:'h'+id,url:root+id+'.js',
          startHeaders:headers,headers:{...headers}};
}
const literal="import('./c.js')";
function result(n=literal.length) {
  const data=Buffer.from(literal.padEnd(n,' '));
  return {responseCode:200,mime:'text/javascript',bytes:data.length,body:data.toString('base64')};
}
function cycle(Type, mode) {
  const ledger=new Type(),p=op('p'),c=op('c',p.url);
  let claim={...observedProof},pr=result(),sig=true,writes=0;
  if(mode==='capacity') {
    for(let i=0;i<12;i++){
      const other=op('f'+i);ledger.register(other);ledger.received(other.network,result(262143));ledger.release(other.network,other.handle,true);
    }
    pr=result(128); // prior retention is 48 base64 characters below the exact cap.
  }
  if(mode==='large')pr=result(262145);
  if(mode==='boundary')pr=result(262144);
  if(mode==='status')pr.responseCode=204;
  if(mode==='mime')pr.mime='text/plain';
  if(mode==='size')pr.bytes=0;
  if(mode==='encoded')pr.body='';
  if(mode==='signal_absent')sig=undefined;
  if(mode==='signal_false')sig=false;
  if(mode==='ineligible_parent')p.type='Other';
  if(mode==='unregistered')claim.network='missing';
  ledger.register(p);
  if(mode!=='no_receipt')ledger.received('p',pr);
  if(mode!=='no_release')ledger.release('p',mode==='release_handle'?'stale':p.handle,sig);
  if(mode==='handle')claim.handle='stale';
  if(mode==='same')c.url=p.url;
  if(mode==='wrong_class')c.type='Other';
  if(mode==='left')c.startHeaders={Referer:root+'else.js'};
  if(mode==='right')c.headers={Referer:root+'else.js'};
  if(mode==='duplicate')ledger.register({...p,network:'p2',handle:'hp2'});
  try{
    ledger.admit(c,claim);ledger.register(c);
    if(mode==='late_duplicate')ledger.register({...p,network:'p2',handle:'hp2'});
    ledger.verifyAtRead(c);writes++;
    return {writes};
  }catch(e){return {writes,reason:e.message,check:e.moduleCheck,f:e.ledgerFacts};}
}
const cases={
 large:{size:'OVER_LIMIT',retainedAtReceipt:false,completedSignal:'TRUE',ledgerReleased:false},
 capacity:{size:'WITHIN_LIMIT',roomAtReceipt:false,retainedAtReceipt:false,releaseSeen:true},
 status:{status:'OTHER',retainedAtReceipt:false},mime:{mime:'OTHER',ledgerReleased:false},
 size:{size:'INVALID'},encoded:{encodedLength:false,retainedAtReceipt:false},
 ineligible_parent:{priorOperation:true,priorRegistered:false,releaseHandle:null},
 unregistered:{priorOperation:false,priorRegistered:false,completedSignal:'UNOBSERVED',uniqueParent:null},
 no_receipt:{status:'UNOBSERVED',releaseSeen:true},no_release:{releaseSeen:false,completedSignal:'UNOBSERVED'},
 signal_absent:{completedSignal:'ABSENT',releaseSeen:true},signal_false:{completedSignal:'NOT_TRUE'},
 release_handle:{releaseHandle:false,claimHandle:true},handle:{releaseHandle:true,claimHandle:false},
 same:{distinctChild:false},wrong_class:{eligible:false},left:{networkReferer:false,fetchReferer:true},
 right:{fetchReferer:false,networkReferer:true},duplicate:{uniqueParent:false},
 late_duplicate:{uniqueParent:false,phase:'PRE_READ',ledgerReleased:true}
};
for(const mode of ['ok','boundary',...Object.keys(cases)])test('same authority, receipt: '+mode,()=>{
  const {f,...got}=cycle(Observed,mode),{f:unused,...before}=cycle(Original,mode);
  assert.deepEqual(got,before);
  if(!cases[mode]){assert.equal(got.writes,1);return;}
  assert.deepEqual(got,{writes:0,reason:'REFERER',check:'TRANSPORT_PARENT'});
  assert.equal(f.phase,mode==='late_duplicate'?'PRE_READ':'PAIR');
  for(const [k,v] of Object.entries(cases[mode]))assert.equal(f[k],v,k);
  assert(!JSON.stringify(f).includes(root));
});
