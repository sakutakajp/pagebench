import {createHash} from 'node:crypto';
import test from 'node:test';
import assert from 'node:assert/strict';
import {ModuleLedger} from './module-ledger.mjs';
import {ModuleLedger as Slot99} from '../literal-fanout/module-ledger.mjs';
import {ModuleLedger as Previous} from '../parent-index/module-ledger.mjs';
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
  if(size>262144){assert.equal(v.ledger.retained,'\nchild.js\n'.length);assert(v.ledger.retained<256);}
});
const fanout = Array.from({length:2048},(_,i)=>"import('./m"+i+".js');").join('');
for(const size of [128*1024,1024**2,limits.response])test('requested last after 2048 entries, bytes '+size,()=>{
  const v=cycle(size,{code:fanout+literal});assert.equal(v.read,true);
  assert.equal(v.ledger.scripts.get(parent.network).edges.size,2049);
  assert(v.ledger.retained<24000);
});
test('identical million-byte source isolates previous count stop',()=>{
  const v=cycle(1024**2,{Type:Previous,code:fanout+literal});
  assert.equal(v.check,'TRANSPORT_PARENT');assert.equal(v.facts.index,'EDGE_COUNT');
});
test('refuses an exact-looking comment after large fanout',()=>{
  const v=cycle(1024**2,{code:fanout+"/*import('./child.js')*/"});assert.equal(v.read,false);
  assert.equal(v.check,'DYNAMIC_LITERAL');assert.equal(v.facts.index,'INDEXED');
});
test('never uses a partial dictionary on private output overflow',()=>{
  const text=Array.from({length:2048},(_,i)=>"import('./"+createHash('sha256').update(String(i)).digest('hex')+".js');").join('');
  const v=cycle(1024**2,{code:literal+';'+text});assert.equal(v.read,false);
  assert.equal(v.facts.index,'INDEX_OUTPUT');
});
test('duplicate literal paths share one exact member',()=>{
  const v=cycle(262144,{code:(literal+';import("/_nuxt/child.js");').repeat(512)});assert(v.read);
  assert.equal(v.ledger.scripts.get(parent.network).edges.size,1);
});
const negatives=[
 ['above delivery maximum',{},limits.response+1,'OVER_LIMIT'],
 ['wrong MIME',{edit:r=>r.mime='text/plain'}],['wrong status',{edit:r=>r.responseCode=206}],
 ['mismatched length',{edit:r=>r.bytes++}],['invalid base64',{edit:r=>r.body='!'+r.body.slice(1)}],
 ['invalid UTF8',{edit:r=>{const a=Buffer.from(r.body,'base64');a[0]=255;r.body=a.toString('base64');}}],
 ['expression',{code:"import('./chi'+'ld.js')"}],['static',{code:"import './child.js'"}],
 ['comment',{code:"/*import('./child.js')*/"}],['invalid syntax',{code:"const x = ;import('./child.js')"}],
 ['late syntax error',{code:fanout+literal+';const q=;'}],['no completion',{signal:false}],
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
test('shared dictionary budget exact boundary and no debit on overflow',()=>{
  const cost=10;
  for(const room of [cost,cost-1]){
    const v=cycle(1024**2,{edit:(_r,l)=>{l.retained=4*1024*1024-room;}});
    assert.equal(v.read,room===cost);
    if(v.read)assert.equal(v.ledger.retained,4*1024*1024);
    else {assert.equal(v.facts.index,'STORAGE');assert.equal(v.facts.retainedAtReceipt,false);}
  }
});
test('parsed large edges cannot authorize a different child',()=>{
  const v=cycle(1048576,{code:"export async function f(){return import('./sibling.js')}"});
  assert.equal(v.read,false);assert.equal(v.check,'DYNAMIC_LITERAL');assert.equal(v.facts.index,'INDEXED');
  assert.equal(v.facts.phase,'PAIR');assert(v.facts.ledgerReleased);
});

const templateFanout=Array.from({length:1024},(_,i)=>"import(`./part-"+i+".js`);").join('');
const templateSource="/*日本🌱*/"+templateFanout+"import(`./child.js`)";
test('same million-byte template parent, requested last, previous and current ledgers',()=>{
  const previous=cycle(1048576,{Type:Slot99,code:templateSource});
  assert.equal(previous.check,'DYNAMIC_LITERAL');
  assert.equal(previous.facts.index,'NO_EDGE');
  const current=cycle(1048576,{code:templateSource});
  assert(current.read);
  assert.equal(current.ledger.scripts.get(parent.network).edges.size,1025);
});
for(const [label,code] of [
  ['substitution','import(`./${part}.js`)'],
  ['escape','import(`./ch\\x69ld.js`)'],
  ['root relative','import(`/_nuxt/child.js`)'],
  ['white space','import( `./child.js` )'],
  ['commented call','import /* gap */ (`./child.js`)'],
  ['options','import(`./child.js`,{})'],
  ['expression','import(`./chi`+`ld.js`)'],
  ['static','import "./child.js"'],['reexport','export * from "./child.js"'],
  ['comment','/* import(`./child.js`) */'],
  ['remote','import(`https://else.invalid/child.js`)'],
  ['query','import(`./child.js?q`)'],['traversal','import(`../child.js`)'],
  ['raw newline','import(`./chi\nld.js`)'],
  ['preload membership',"const table=['./child.js'];import(`./different.js`)"]
])test('no template grant for '+label,()=>{
  const result=cycle(262160,{code});
  assert.equal(result.read,false);
  assert.equal(result.check,'DYNAMIC_LITERAL');
  assert.equal(result.facts.index,label==='preload membership'?'INDEXED':'NO_EDGE');
});
