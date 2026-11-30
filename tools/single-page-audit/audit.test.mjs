import assert from 'node:assert/strict';
import test from 'node:test';
import {audit,profile} from './audit.mjs';
import {assets,doc} from '../closed-resource-broker/resources.mjs';

function inputs(){
  const frame='frame',loader='loader',origin=new URL(doc).origin;
  const log=Object.values(assets).flatMap(([path,type,mimeType],i)=>{
    const requestId=String(i), url=origin+path;
    return [
      {method:'Network.requestWillBeSent',params:{frameId:frame,loaderId:loader,requestId,type,documentURL:doc,
        timestamp:1+i*0.1,request:{url,method:'GET',headers:{'User-Agent':profile.ua}},initiator:{type:'parser'}}},
      {method:'Network.responseReceived',params:{frameId:frame,loaderId:loader,requestId,type,timestamp:1.04+i*0.1,
        response:{url,mimeType,status:200,headers:{},protocol:'http/1.1',connectionId:1,connectionReused:i>0}}},
      {method:'Network.loadingFinished',params:{requestId,timestamp:1.05+i*0.1,encodedDataLength:256}},
    ];
  });
  const ev=(name,cat,ts,args,ph='I')=>({name,cat,ts,args,ph,pid:1,tid:2});
  const trace={traceEvents:[
    ev('thread_name','__metadata',1,{name:'CrRendererMain'},'M'),
    ev('TracingStartedInBrowser','devtools.timeline',2,{data:{frames:[{frame,url:'about:blank',processId:1}]}}),
    ev('navigationStart','blink.user_timing',1000,{frame,data:{documentLoaderURL:doc,navigationId:loader}}),
    ev('firstContentfulPaint','loading',4000,{frame}),
    ev('Screenshot','disabled-by-default-devtools.screenshot',4001,{}),
  ]};
  return {frame,loader,trace,log,hostDPR:1,hostUA:'Chrome/158.0.8127.36',fetchTime:'2026-11-30T00:00:00Z'};
}
test('complete fixed mobile emulation plan from Lighthouse',()=>{
  assert.deepEqual(profile.plans.map(x=>x.method),['Network.setUserAgentOverride','Emulation.setDeviceMetricsOverride','Emulation.setTouchEmulationEnabled']);
  assert.equal(profile.plans[0].params.userAgentMetadata.mobile,true);
  assert.equal(profile.plans[0].params.userAgentMetadata.fullVersion,'158.0.0.0');
  assert.equal(profile.dpr,1.75);
});
test('same URL in an unrelated navigation cannot certify a trace',async()=>{
  const p=inputs();p.trace.traceEvents[2].args.data.navigationId='unrelated';
  await assert.rejects(audit(p),/TRACE_BIND/);
});
test('Lighthouse trace processor must select the owned frame',async()=>{
  const p=inputs(), frames=p.trace.traceEvents[1].args.data.frames;
  frames.unshift({frame:'different',url:'about:blank',processId:1});
  await assert.rejects(audit(p),/LH_FRAME|LH_TRACE/);
});
test('verified selection reaches the real Lighthouse auditor; incomplete metrics cannot qualify',async()=>{
  await assert.rejects(audit(inputs()),/LH_ENGINE|LH_REPORT|LH_METRIC/);
});
