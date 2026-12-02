import {browser} from '../signed-stable/profile.mjs';
// Offline auditor. No browser connection and no navigation API.
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {reconcileTypes} from './pair-audit.mjs';
import {joined} from './local-audit.mjs';
import {sampleState} from '../ab-observe/state.mjs';
import {digest,settings,canonical,series} from './contract.mjs';
import {TARGET as doc} from '../staging-beacon-policy-v2/policy.mjs';
import {SETTINGS} from '../lighthouse-once/guard.mjs';
const req=createRequire(new URL('../lighthouse-once/package.json',import.meta.url));
const lh=(name)=>import(pathToFileURL(req.resolve('lighthouse/'+name)).href);
const {emulate}=await lh('core/lib/emulation.js');
const {ProcessedTrace}=await lh('core/computed/processed-trace.js');
const {default:NetworkUA}=await lh('core/gather/gatherers/network-user-agent.js');
const {auditFlowArtifacts,traceCategories}=await import(pathToFileURL(req.resolve('lighthouse')).href);
const {defaultSettings}=await import(pathToFileURL(req.resolve('lighthouse/core/config/constants.js')).href);
const check=(v, label='AUDIT_INPUT')=>{if(!v)throw Error(label)};
const weights={'first-contentful-paint':10,'largest-contentful-paint':25,'speed-index':10,
  'total-blocking-time':30,'cumulative-layout-shift':25};
const screen=defaultSettings.screenEmulation;
// Generate the three fixed emulation operations with the pinned Lighthouse code.
// The controller checks this exact browser version natively before applying them.
const plans=[];
await emulate({sendCommand:async(method,params)=>{
  if(method==='Browser.getVersion')return {product:browser.product};
  plans.push({method,params});return {};
}},defaultSettings);
export const profile={categories:traceCategories,plans,ua:plans[0].params.userAgent,
  width:screen.width,height:screen.height,dpr:screen.deviceScaleFactor};
const {initializeConfig}=await lh('core/config/config.js');
const config={extends:'lighthouse:default',settings:{...SETTINGS,output:'json'}};
const resolved=await initializeConfig('navigation',config,{name:'Single navigation'});
export const settingsDigest=digest(resolved.resolvedConfig.settings);
export async function audit(p){
  const {trace,log,frame,loader,hostUA,hostDPR,fetchTime}=p;
  check(typeof frame==='string' && frame && typeof loader==='string' && loader &&
    typeof hostUA==='string' && hostUA.includes('Chrome/158.') &&
    Number.isFinite(hostDPR) && hostDPR>0 && Number.isFinite(Date.parse(fetchTime)));
  const observations=joined(p);
  check(reconcileTypes(p.operations,p.witness)===p.pairedPrefetchViews,'TRACE_BIND');
  const starts=log.filter(e=>e.method==='Network.requestWillBeSent');
  check(starts.length===observations.observed_starts && starts.every(e=>e.params.frameId===frame && e.params.loaderId===loader));
  const nav=trace.traceEvents.filter(e=>e.name==='navigationStart'&&e.args?.data?.documentLoaderURL===doc);
  check(nav.length===1 && nav[0].args.frame===frame && nav[0].args.data.navigationId===loader,'TRACE_BIND');
  check(trace.traceEvents.some(e=>e.name==='Screenshot') && trace.traceEvents.some(e=>e.name==='firstContentfulPaint' && e.args?.frame===frame));
  let processed;
  try {processed=await ProcessedTrace.request(trace,{computedCache:new Map()});} catch {throw Error('LH_TRACE');}
  check(processed.mainFrameInfo.frameId===frame && processed.timeOriginEvt.args?.data?.navigationId===loader,'LH_FRAME');
  const networkUA=NetworkUA.getNetworkUserAgent(log);
  check(networkUA===profile.ua,'NETWORK_UA');
  const artifacts={Trace:trace,DevtoolsLog:log,HostDPR:hostDPR,HostUserAgent:hostUA,NetworkUserAgent:networkUA,
    fetchTime,URL:{requestedUrl:doc,mainDocumentUrl:doc,finalDisplayedUrl:doc},
    GatherContext:{gatherMode:'navigation'},SourceMaps:[],Stacks:[]};
  let result;
  try {result=await auditFlowArtifacts({name:'Brokered staging mobile navigation',gatherSteps:[{artifacts,flags:{name:'Single navigation'}}]},
    {extends:'lighthouse:default',settings:{...SETTINGS,output:'json'}});} catch {throw Error('LH_ENGINE');}
  const r=result.steps[0].lhr, perf=r.categories.performance, th=r.configSettings.throttling;
  check(!r.runtimeError && r.lighthouseVersion==='13.6.0' && [r.mainDocumentUrl,r.finalDisplayedUrl,r.requestedUrl].every(u=>u===doc)
    && r.configSettings.throttlingMethod==='simulate' && th.rttMs===300 && th.throughputKbps===800 && th.cpuSlowdownMultiplier===6
    && Number.isFinite(perf.score) && perf.score>=0 && perf.score<=1,'LH_REPORT');
  const refs=perf.auditRefs.filter(x=>x.weight>0);check(refs.length===5);
  const metrics={};
  for(const [id,w] of Object.entries(weights)){
    const a=r.audits[id];check(refs.some(x=>x.id===id&&x.weight===w) && a.scoreDisplayMode==='numeric' &&
      Number.isFinite(a.score) && a.score>=0 && a.score<=1 && Number.isFinite(a.numericValue) && a.numericValue>=0,'LH_METRIC');
    metrics[id]=a.numericValue;
  }
  check(digest(r.configSettings)===settingsDigest,'LH_REPORT');
  return {version:r.lighthouseVersion,performance:perf.score,metrics,observations,
    settingsDigest,
    profile:'STAGING_BROKER_MOBILE_SIMULATED_V4',rttMs:th.rttMs,throughputKbps:th.throughputKbps,
    cpuSlowdownMultiplier:th.cpuSlowdownMultiplier,traceFrameMatched:true};
}
if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  try{
    if(process.argv[2]==='--settings')console.log(JSON.stringify({settingsDigest,publicDigest:digest(settings)}));
    else if(process.argv[2]==='--finish'){
      let raw='';for await(const part of process.stdin){raw+=part;if(raw.length>2048)throw Error('PROCESS_BARRIER');}
      const p=JSON.parse(raw);
      const bits=['source_closed','source_removed','clean_protocol','unit_collected','root_removed',
        'disposeAck','contextsEmpty','inventoryEmpty','rootSelf','ack','eof','brokerClosed','cleanPaths'];
      check(Object.keys(p).length===bits.length+3&&bits.every(k=>p[k]===true)&&
        p.unitExit==='CLEAN'&&p.dispositions===0&&p.denials===0,'PROCESS_BARRIER');
      console.log(JSON.stringify({clean:true}));
    }else if(process.argv[2]==='--encode'){
      let input='';for await(const chunk of process.stdin){input+=chunk;if(input.length>16384)throw Error();}
      const v=JSON.parse(input);check(v.method===series && v.settings_sha256===settingsDigest);
      process.stdout.write(canonical({...v,settings}) );
    }else if(process.argv[2]==='--profile')console.log(JSON.stringify({...profile,sample:"("+sampleState.toString()+")()"}));
    else if(['--audit','--join'].includes(process.argv[2])){
      let bytes=0;const parts=[];
      for await(const b of process.stdin){bytes+=b.length;check(bytes<=40*1024*1024);parts.push(b)}
      const input=JSON.parse(Buffer.concat(parts));
      console.log(JSON.stringify(process.argv[2]==='--audit'?await audit(input):{observations:joined(input)}));
    }else throw Error();
  }catch(error){
    const safe=['PROCESS_BARRIER','AUDIT_INPUT','TRACE_BIND','LH_TRACE','LH_FRAME','NETWORK_UA','LH_ENGINE','LH_REPORT','LH_METRIC'];
    console.log(JSON.stringify({status:safe.includes(error.message)?error.message:'AUDIT_INPUT'}));
    process.exitCode=1;
  }
}
