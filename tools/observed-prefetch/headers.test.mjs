import test from 'node:test';
import assert from 'node:assert/strict';
import {outgoing} from './https.mjs';
import {proof} from './closed-proof.mjs';
import {profile} from '../single-page-audit/audit.mjs';
const ua=profile.ua, doc='https://staging.hirameki.dev/ja/';
const base='http://127.0.0.1:47500';
const rows=()=>[['Document','/fixture'],['Stylesheet','/fixture.css'],['Script','/fixture.js'],['Font','/font-a.ttf'],['Fetch','/closed-prefetch.txt']].map(([type,p])=>({
  type,url:base+p,method:'GET',startHeaders:{Referer:p==='/fixture'?'':base+'/fixture','User-Agent':ua},headers:{
    ...(p==='/fixture'?{}:{Referer:base+'/fixture'}),Accept:'model content negotiation','Sec-CH-UA':'"Not/A)Brand";v="99", "Chromium";v="158"',
    'Sec-CH-UA-Full-Version-List':'variable','Sec-Fetch-Dest':type.toLowerCase(),...(type==='Fetch'?{'Sec-Purpose':'prefetch'}:{})}}));
test('all five independently paired fixture shapes and the real positive criterion',()=>{
  assert.deepEqual(proof(rows()),{pairs:5,marked:1});
  for(const mutate of [r=>delete r[4].headers['Sec-Purpose'],r=>r[4].headers['Sec-Purpose']='navigate',
    r=>r[2].headers.Purpose='prefetch',r=>r[4].url=r[2].url,r=>r[3].type='Document',r=>r.shift()]){
    const v=rows();mutate(v);assert.throws(()=>proof(v));
  }
});
const op=(headers={},startHeaders={},type='Document')=>({type,url:doc,method:'GET',startHeaders,headers});
test('required profile fields survive both missing hints and variable representation',()=>{
  for(const row of rows()){
    const h=outgoing(op({'Accept':'unreviewed','Sec-CH-UA':'volatile','Sec-Fetch-Mode':'volatile'},{},row.type),ua);
    assert.deepEqual(Object.keys(h).sort(),['accept','accept-encoding','user-agent']);
    assert.equal(h['user-agent'],ua);assert.equal(h['accept-encoding'],'identity');assert(!h.accept.includes('unreviewed'));
  }
  assert.equal(outgoing({...op(),kind:'HOME_METADATA'},ua).accept,'application/json');
  assert.equal(outgoing(op({Origin:new URL(doc).origin,Referer:doc}, {},'Font'),ua).referer,doc);
  assert.equal(outgoing(op({}, {Purpose:'prefetch'}, 'Fetch'),ua).purpose,'prefetch');
  assert.equal(outgoing(op({},{Referer:''}),ua).referer,undefined);
  assert.throws(()=>outgoing(op({},{Referer:doc}),ua),/^Error: HEADER_SHAPE$/);
  assert.throws(()=>outgoing(op({},{Origin:new URL(doc).origin}),ua),/^Error: HEADER_SHAPE$/);
});
test('failures cannot echo rejected raw values; validate both independently',()=>{
  const cases=[[{'x-demo':'bad\r\nprivate'},'HEADER_SYNTAX'],[{'bad\n':'private'},'HEADER_SYNTAX'],
    [{Accept:'1',aCcEpT:'2'},'HEADER_DUPLICATE'],[{Host:'unapproved.invalid'},'HEADER_AUTHORITY'],
    [{Authorization:'private'},'CREDENTIAL'],[{Cookie:'private'},'CREDENTIAL'],[{'User-Agent':'private'},'UA'],
    [{Origin:'https://private.invalid'},'ORIGIN'],[{Referer:doc+'?private'},'REFERER'],
    [{'sec-purpose':'private'},'HEADER_PURPOSE'],[{'Transfer-Encoding':'chunked'},'HEADER_SHAPE']];
  for(const [h,code] of cases)for(const v of [op(h),op({},h)])
    assert.throws(()=>outgoing(v,ua),e=>e.message===code);
  assert.throws(()=>outgoing(op({Purpose:'prefetch'}),ua),/^Error: HEADER_PURPOSE$/);
  assert.throws(()=>outgoing(op({Referer:doc},{Referer:doc+'x'}),ua),/^Error: HEADER_SHAPE$/);
});
