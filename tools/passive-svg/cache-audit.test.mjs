// The pinned recorder and the independent score verifier answer different questions.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {reconcile} from '../brokered-staging/reconcile.mjs';
const require=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const {NetworkRecorder}=await import(pathToFileURL(require.resolve('lighthouse/core/lib/network-recorder.js')).href);
const doc='https://staging.hirameki.dev/ja/',font='https://staging.hirameki.dev/_nuxt/model.woff2';
const op=(id,url,type,mime)=>({network:id,url,type,mime,bytes:3,method:'GET'});
function events(o) {
  const common={requestId:o.network,frameId:'frame',loaderId:'loader'};
  return [
    {method:'Network.requestWillBeSent',params:{...common,timestamp:1,documentURL:doc,type:o.type,
      initiator:{type:'parser'},request:{url:o.url,method:'GET',initialPriority:'High'}}},
    {method:'Network.responseReceived',params:{...common,type:o.type,response:{status:200,url:o.url,mimeType:o.mime}}},
    {method:'Network.loadingFinished',params:{requestId:o.network,encodedDataLength:3}}
  ];
}
test('an owned memory marker annotates the original recorded request without a response',()=>{
  const recorder=new NetworkRecorder();
  function dispatch(e){recorder.dispatch({...e,targetType:'page',sessionId:'session'});}
  dispatch(events(op('inline','data:image/png;base64,AA==','Image','image/png'))[0]);
  dispatch({method:'Network.requestServedFromCache',params:{requestId:'inline'}});
  const [record]=recorder.getRawRecords();
  assert.equal(record.fromMemoryCache,true);
  assert.notEqual(record.finished,true);
});
test('a completed prior URL cannot fill a second identity in the independent audit',()=>{
  const docOp=op('main',doc,'Document','text/html'),fontOp=op('font',font,'Font','font/woff2');
  const ops=[docOp,fontOp],log=ops.flatMap(events);
  assert.equal(reconcile(log,ops,'frame','loader').pauses,2);
  const second={...fontOp,network:'other'};
  const cache={method:'Network.requestServedFromCache',params:{requestId:second.network}};
  assert.throws(()=>reconcile([...log,events(second)[0],cache],ops,'frame','loader'),/TRACE_BIND/);
  assert.throws(()=>reconcile([...log,events(second)[0],cache,...events(second).slice(1)],ops,'frame','loader'),/TRACE_BIND/);
});
