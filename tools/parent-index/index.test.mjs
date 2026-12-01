import test from 'node:test';
import assert from 'node:assert/strict';
import {ModuleLedger} from './module-ledger.mjs';
import {ModuleLedger as Previous} from '../ledger-outcome/module-ledger.mjs';
import {limits} from '../quoted-source/operations.mjs';
const dir='https://staging.hirameki.dev/_nuxt/';
const make=(id,ref)=>({network:id,handle:'h'+id,url:dir+id+'.js',kind:'NUXT_STATIC',type:'Script',method:'GET',
  startHeaders:ref?{referer:ref}:{},headers:ref?{Referer:ref}:{}});
const parent=make('parent'),child=make('child',parent.url),claim={handle:parent.handle,network:parent.network};
const literal="/*日本🌿*/import('./child.js')";
function result(size,code=literal){
  const tail=Buffer.from(code),data=Buffer.alloc(size,32);tail.copy(data,size-tail.length);
  return {responseCode:200,bytes:size,body:data.toString('base64'),mime:'text/javascript'};
}
function cycle(size,{code,edit,after,signal=true,Type=ModuleLedger}={}){
  const ledger=new Type();ledger.register(parent);const r=result(size,code);
  edit?.(r,ledger);ledger.received(parent.network,r);ledger.release(parent.network,parent.handle,signal);
  after?.(ledger,r);
  try{ledger.admit(child,claim);ledger.register(child);ledger.verifyAtRead(child);return {read:true,ledger};}
  catch(e){return {read:false,facts:e.ledgerFacts,check:e.moduleCheck};}
}
for(const size of [262144,262145,1024**2,limits.response])test('exact delivered bytes '+size,()=>{
  const v=cycle(size);assert.equal(v.read,true);const row=v.ledger.scripts.get(parent.network);
  assert.equal(row.body,null);assert.equal(row.edges.size,1);
  if(size>262144){assert.equal(v.ledger.retained,child.url.length);assert(v.ledger.retained<256);}
});
test('previous broker rejects the same one-MiB case',()=>{
  const r=cycle(1024**2,{Type:Previous});assert.equal(r.check,'TRANSPORT_PARENT');assert.equal(r.facts.size,'OVER_LIMIT');
});
const negatives=[
 ['above delivery maximum',{},limits.response+1,'OVER_LIMIT'],
 ['wrong MIME',{edit:r=>r.mime='text/plain'}],['wrong status',{edit:r=>r.responseCode=206}],
 ['mismatched length',{edit:r=>r.bytes++}],['invalid base64',{edit:r=>r.body='!'+r.body.slice(1)}],
 ['invalid UTF8',{edit:r=>{const a=Buffer.from(r.body,'base64');a[0]=255;r.body=a.toString('base64');}}],
 ['expression',{code:"import('./chi'+'ld.js')"}],['static',{code:"import './child.js'"}],
 ['comment',{code:"/*import('./child.js')*/"}],['invalid syntax',{code:"const x = ;import('./child.js')"}],
 ['too many imports',{code:(literal+';').repeat(129)}],['no completion',{signal:false}],
 ['duplicate receipt',{after:(l,r)=>l.received(parent.network,r)}],
 ['late second URL',{after:l=>l.register({...parent,network:'second',handle:'second-h'})}],
 ['budget full',{edit:(r,l)=>l.retained=4*1024*1024}],
];
for(const [name,opts,size=262160,band] of negatives)test(name+' denies before read',()=>{
  const v=cycle(size,opts);assert.equal(v.read,false);assert(v.facts);if(band)assert.equal(v.facts.size,band);
  assert(!JSON.stringify(v.facts).includes(dir));if(name==='budget full')assert.equal(v.facts.index,'STORAGE');
});
test('independent pre-read verification detects second registration',()=>{
  const l=new ModuleLedger();l.register(parent);l.received(parent.network,result(1048576));l.release(parent.network,parent.handle,true);
  l.admit(child,claim);l.register(child);l.register({...parent,network:'other',handle:'hother'});
  assert.throws(()=>l.verifyAtRead(child),e=>e.ledgerFacts?.phase==='PRE_READ'&&!e.ledgerFacts.uniqueParent);
});
test('real retained small receipts can exhaust the shared edge budget',()=>{
  const v=cycle(1024**2,{edit:(_r,l)=>{
    for(let i=0;i<12;i++){
      const f=make('f'+i);l.register(f);l.received(f.network,result(262143));
    }
    assert.equal(l.retained,12*4*Math.ceil(262143/3));
  }});
  assert.equal(v.read,false);assert.equal(v.facts.index,'STORAGE');
  assert.equal(v.facts.roomAtReceipt,false);assert.equal(v.facts.retainedAtReceipt,false);
});
test('parsed large edges cannot authorize a different child',()=>{
  const v=cycle(1048576,{code:"export async function f(){return import('./sibling.js')}"});
  assert.equal(v.read,false);assert.equal(v.check,'DYNAMIC_LITERAL');assert.equal(v.facts.index,'INDEXED');
  assert.equal(v.facts.phase,'PAIR');assert(v.facts.ledgerReleased);
});
