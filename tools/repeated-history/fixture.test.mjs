import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {verifyPair} from '../quoted-source/operations.mjs';
import {memorySource} from './fixture-source.mjs';
import {memorySource as previous} from '../same-document/fixture-source.mjs';

test('only one percent-fixture script changes; the delivered program replaces the same current entry twice on load', async()=>{
  const newer=await memorySource(0,false,false,true), older=await previous(0,false,false,true);
  assert.deepEqual(newer.urls,older.urls);
  const doc=newer.urls[0], inserted=[];
  for(const url of newer.urls){
    const type=url===doc?'Document':url.endsWith('.woff2')?'Font':url.endsWith('.css')?'Stylesheet':
      url.endsWith('.svg')?'Image':url.endsWith('/future.js')?'Fetch':'Script';
    const common={frameId:'f',request:{url,method:'GET',headers:{}}};
    const op=verifyPair({sessionId:'s',params:{...common,loaderId:'l',documentURL:doc,requestId:'n',type:type==='Fetch'?'Other':type}},
      {sessionId:'s',params:{...common,resourceType:type,networkId:'n',requestId:'h',
        request:{...common.request,headers:type==='Fetch'?{'Sec-Purpose':'prefetch'}:{}}}},
      {session:'s',frame:'f',loader:'l',witness:'OTHER_FETCH'});
    const args=[op,new AbortController().signal,()=>{}];
    const now=await newer.read(...args), old=await older.read(...args);
    if(now.body===old.body){assert.deepEqual(now,old);continue;}
    assert.equal(type,'Script');inserted.push(url);
    const src=Buffer.from(now.body,'base64').toString(), history={state:{},replaceState(...a){calls.push(a);}};
    const calls=[],hooks=[];
    vm.runInNewContext(src,{history,location:{href:doc},addEventListener:(...a)=>hooks.push(a)});
    assert.equal(calls.length,0);assert.equal(hooks.length,1);const [[name,fn,opts]]=hooks;
    assert.equal(name,'load');assert.equal(opts.once,true);fn();
    assert.deepEqual(calls,[[history.state,'',doc],[history.state,'',doc]]);
  }
  assert.equal(inserted.length,1);
});
