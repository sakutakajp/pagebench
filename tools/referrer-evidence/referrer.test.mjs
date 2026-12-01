import assert from 'node:assert/strict';
import test from 'node:test';
import {serve} from '../quoted-source/broker.mjs';
import {outgoing} from '../quoted-source/https.mjs';
import {profile} from '../single-page-audit/audit.mjs';

const origin='https://staging.hirameki.dev', doc=origin+'/ja/';
const js=origin+'/_nuxt/parent.js', css=origin+'/_nuxt/regular.css';
const owner={session:'s',frame:'f',loader:'l',witness:'OTHER_FETCH'};
const headers=value=>value===undefined?{}:{Referer:value};
const op=(a,b)=>({url:js,method:'GET',type:'Script',startHeaders:headers(a),headers:headers(b)});
test('existing outbound projection keeps the separate success and rejection branches',()=>{
  for(const ref of [doc,origin+'/',css,'',undefined]){
    assert.equal(outgoing(op(ref,ref),profile.ua).referer,ref||undefined);
  }
  for(const [a,b,why] of [[js,js,'REFERER'],[undefined,js,'REFERER'],[js,undefined,'REFERER'],
    [css,undefined,'HEADER_SHAPE'],[doc,css,'HEADER_SHAPE'],
    ['relative','relative','REFERER'],[doc+'?x',doc+'?x','REFERER'],
    [css+'#part',css+'#part','REFERER'],[origin+'/other',origin+'/other','REFERER']]){
    assert.throws(()=>outgoing(op(a,b),profile.ua),err=>err.message===why);
  }
});
function pair(n,type,url,ref){
  const req={method:'GET',url,headers:headers(ref)};
  return {op:'pair',start:{sessionId:'s',params:{requestId:'n'+n,frameId:'f',loaderId:'l',documentURL:doc,type,request:req}},
    pause:{sessionId:'s',params:{networkId:'n'+n,requestId:'h'+n,frameId:'f',resourceType:type,request:req}}};
}
test('delivered Script representation with a matching referrer still fails before FIFO/read',async()=>{
  const replies=[],reads=[];
  const old=process.exitCode;
  function* initial(){
    yield {op:'bind',...owner};
    yield pair(0,'Document',doc,undefined);
  }
  async function* input(){
    for(const m of initial())yield JSON.stringify(m);
    await new Promise(resolve=>setImmediate(resolve));
    yield JSON.stringify({op:'release',handle:'h0',network:'n0'});
    yield JSON.stringify(pair(1,'Script',js,doc));
    await new Promise(resolve=>setImmediate(resolve));
    yield JSON.stringify({op:'release',handle:'h1',network:'n1'});
    yield JSON.stringify(pair(2,'Script',origin+'/_nuxt/child.js',js));
  }
  try{
    await serve(input(),r=>replies.push(r),{close:async()=>{}},async op=>{
      reads.push(op.handle);return {bytes:1};
    },owner.witness);
    assert.deepEqual(reads,['h0','h1']);
    assert.equal(replies[2].error,'REFERER');
    assert.equal(replies[2].handle,'h2');
    assert.equal(replies[2].capacity.queued,0);
    assert.equal(replies.length,3);
    assert.equal(process.exitCode,1);
  }finally{process.exitCode=old;}
});
