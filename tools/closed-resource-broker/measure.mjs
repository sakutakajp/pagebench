import {access,mkdtemp,rm} from 'node:fs/promises';
import {constants} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {spawn} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {lstatSync,realpathSync} from 'node:fs';
import {auditNetwork} from './report.mjs';
import {install,snapshot} from '../connect-postflush-closed/net-guard.mjs';
import {openGuarded} from '../cdp-startup-diagnostic/fixture-runner.mjs';
import {openPrivateDenials} from '../prefetch-contract-closed/private-denials.mjs';
import {metricsFrom,customGlyphs} from '../mobile-baseline-closed/native.mjs';
import {checkTrace,closedConfiguration,lhImport,projectTrace} from '../native-trace-closed/native.mjs';
import {fullBinaryHash} from '../font-ab-closed/native.mjs';
import {openWorker} from './worker.mjs';
import {gatewayFor,noForward} from './gateway.mjs';
import {assets,doc} from './resources.mjs';

const chrome='/opt/google/chrome/chrome';
async function measure(){
  const result={profile:'CLOSED_BROKER_MOBILE_PROVIDED_V1',stage:'BINARY',passed:false,scoreAdopted:false};
  let b,w,proxy,journal,timer,trace,healthy=false,qualifies=false;
  try{
    const home=lstatSync(process.env.HOME);
    if(process.getuid()===0||process.env.CHROME_PATH!==chrome||process.env.HOME!==process.env.TMPDIR||
      realpathSync(process.env.HOME)!==process.env.HOME||!home.isDirectory()||home.uid!==process.getuid()||(home.mode&0o7777)!==0o700)throw Error('ENV');
    install();await access(chrome,constants.X_OK);result.binary=await fullBinaryHash();
    result.stage='SOURCE';journal=openPrivateDenials(process.env.HOME);w=await openWorker();
    result.stage='BROWSER';b=await openGuarded(gatewayFor(w),async()=>proxy=await noForward());result.chrome=b.chrome;
    result.stage='LIGHTHOUSE';
    let probes=0;
    const config=await closedConfiguration(async ctx=>{
      if(++probes!==1||ctx.gatherMode!=='navigation'||[ctx.baseArtifacts.URL.requestedUrl,ctx.baseArtifacts.URL.finalDisplayedUrl,ctx.baseArtifacts.URL.mainDocumentUrl].some(u=>u!==doc))throw Error('TARGET');
      trace=b.gateway.traceReads.seal();if(!checkTrace(trace))throw Error('TRACE');result.trace=projectTrace(trace);
      const call=(method,p={})=>b.gateway.call(method,p,b.gateway.primary);
      const {frameTree:t}=await call('Page.getFrameTree');
      if(t.frame.url!==doc||t.frame.id!==b.gateway.sessions.get(b.gateway.primary).frame||t.childFrames?.length)throw Error('FRAME');
      result.render=await b.page.evaluate(()=>{
        const p=document.querySelector('p.a'),face=[...document.fonts],rect=p?.getBoundingClientRect();
        return {js:document.querySelector('main')?.dataset.ready==='yes',css:!!p&&getComputedStyle(p).color==='rgb(23, 45, 67)',
          visible:!!p&&p.checkVisibility()&&rect.height>0&&rect.top<innerHeight&&p.textContent==='Font comparison ABC 123',
          face:face.length===1&&face[0].family==='FixtureA'&&face[0].status==='loaded'};
      });
      await call('DOM.enable');await call('CSS.enable');const {root}=await call('DOM.getDocument',{depth:0});
      const {nodeId}=await call('DOM.querySelector',{nodeId:root.nodeId,selector:'p.a'});
      result.render.glyphs=customGlyphs((await call('CSS.getPlatformFontsForNode',{nodeId})).fonts);
    });
    const {default:lh}=await lhImport('lighthouse');
    const report=await Promise.race([lh(doc,{logLevel:'silent'},config,b.page),new Promise((_,no)=>{
      timer=setTimeout(()=>{b.gateway.fail('FIXTURE_STOP');no(Error('TIME'));},90000);})]);
    clearTimeout(timer);
    const metrics=metricsFrom(report.lhr);
    result.lighthouse=report.lhr.lighthouseVersion;
    result.lighthouseEncodedBytes=auditNetwork(report.artifacts?.DevtoolsLog);
    if(!Array.isArray(report.artifacts?.Trace?.traceEvents)||!report.artifacts.Trace.traceEvents.length)throw Error('TRACE');
    if(!result.render||!Object.values(result.render).every(x=>x===true)||!trace||!b.gateway.broker.complete())throw Error('QUALITY');
    result.fixtureMetrics=metrics;result.stage='TEARDOWN';healthy=!b.gateway.stats.fatal;
    qualifies=healthy&&result.binary===await fullBinaryHash();
  }catch{/* Only the fixed phase is retained. */}
  finally{
    clearTimeout(timer);
    if(b){result.budget={...b.gateway.broker.counts};try{result.cleanup=(await b.cleanup()).status;
      result.traceUnchanged=!!trace&&b.gateway.traceReads.validSeal(trace);}catch{qualifies=false;result.cleanup='failed';}}
    if(w){try{result.upstream=await w.close();}catch{qualifies=false;result.stage='TEARDOWN';}}
    try{
      if(journal){
        const {HTTP=0,CONNECT=0,UPGRADE=0,errors=1}=proxy?.counts??{};
        result.denials=journal.finish({HTTP,CONNECT,UPGRADE,CDP:b?.gateway.broker.refusals??0});
        const u=result.upstream,net=snapshot();
        result.passed=Boolean(qualifies&&result.cleanup==='complete'&&result.traceUnchanged&&result.denials.status==='COMPLETE'&&
          result.denials.events===0&&!errors&&net.dns_attempts===0&&net.blocked_connects===0&&u?.marked===1&&u.peak<=6&&
          u.finished===u.received&&u.received===result.budget?.finished&&Object.keys(assets).every(k=>u.byKind[k]===1));
      }
    }catch{result.passed=false;result.stage='TEARDOWN';}
  }
  return result;
}

if(process.argv[1]===fileURLToPath(import.meta.url)){
  if(process.argv.length!==3||!['--closed','--child'].includes(process.argv[2]))process.exitCode=1;
  else if(process.argv[2]==='--child'){
    if(Object.keys(process.env).some(k=>!['PATH','LANG','HOME','TMPDIR','CHROME_PATH'].includes(k)))process.exitCode=1;
    else {const r=await measure();console.log(JSON.stringify(r));process.exitCode=r.passed?0:1;}
  }else{
    const home=await mkdtemp(join(tmpdir(),'pb-broker-child-'));
    try{const child=spawn(process.execPath,[fileURLToPath(import.meta.url),'--child'],{detached:true,
      env:{HOME:home,TMPDIR:home,LANG:'C',PATH:'/usr/bin:/bin',CHROME_PATH:chrome},stdio:['ignore','inherit','ignore']});
      const kill=()=>{try{process.kill(-child.pid,'SIGKILL');}catch{}};
      const timer=setTimeout(kill,120000);
      try{process.exitCode=await new Promise(ok=>child.once('exit',code=>ok(code??1)));}
      finally{clearTimeout(timer);try{process.kill(-child.pid,0);kill();process.exitCode=1;}catch{}}
    }finally{await rm(home,{recursive:true,force:true});}
  }
}
