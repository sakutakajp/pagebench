import assert from 'node:assert/strict';
import test from 'node:test';
import {setImmediate as turn,setTimeout as sleep} from 'node:timers/promises';
import {Scheduler} from './scheduler.mjs';
import {serve} from './channel.mjs';
import {outgoing,readResponse} from '../module-parent/https.mjs';
import {memorySource} from './fixture-source.mjs';
import {profile} from '../single-page-audit/audit.mjs';
import {verifyPair} from '../quoted-source/operations.mjs';

const base='https://staging.hirameki.dev',doc=base+'/ja/',js=base+'/_nuxt/';
const parent=js+'parent.js',child=js+'child.js',owner={session:'s',loader:'l',frame:'f',witness:'OTHER_FETCH'};
const claim={network:'np',handle:'hp'};
const src="export async function start(){return import('./child.js')}";
const reply=(s,mime='text/javascript')=>({mime,body:Buffer.from(s).toString('base64'),bytes:Buffer.byteLength(s),responseCode:200});
function pair(id,url,type,ref){
  const req={url,method:'GET',headers:ref?{referer:ref}:{}};
  const a={request:structuredClone(req),requestId:'n'+id,frameId:'f',loaderId:'l',documentURL:doc,type};
  const b={request:structuredClone(req),requestId:'h'+id,networkId:'n'+id,frameId:'f',resourceType:type};
  return [{sessionId:'s',params:a},{sessionId:'s',params:b}];
}
async function scenario(mode,requestAtWire){
  const read=[], replies=[], failures=[];
  let program=src,mime='text/javascript';
  if(mode==='static')program="import './child.js'";
  if(mode==='comment')program="// import('./child.js')";
  if(mode==='string')program='const s="import(\'./child.js\')"';
  if(mode==='expression')program="import('./child'+'.js')";
  if(mode==='other_edge')program="import('./sibling.js')";
  if(mode==='oversize')program=' '.repeat(8*1024*1024)+src;
  if(mode==='bad_source')program='export + '+src;
  if(mode==='mime')mime='application/json';
  const q=new Scheduler(owner,async(op,signal,charge,ticket)=>{
    if(op.network==='nc'){
      // A fresh verifyPair result with identical scalar IDs has no ticket for this object.
      assert.throws(()=>outgoing({...op},profile.ua,ticket),/REFERER/);
    }
    if(op.network==='nc'&&requestAtWire){
      const result=await readResponse(op,signal,charge,{ua:profile.ua,parent:ticket,request:requestAtWire});
      read.push({id:op.network,ref:outgoing(op,profile.ua,ticket).referer});return result;
    }
    read.push({id:op.network,ref:outgoing(op,profile.ua,ticket).referer});
    const r=op.url===doc?reply('<p>test</p>','text/html'):reply(program,mime);
    charge(r.bytes);return r;
  },r=>replies.push(r),(code,h)=>{failures.push(code);q.stop()},profile.ua);
  const add=(...args)=>q.add(...args);
  const finish=async (n)=>{for(let i=0;i<100&&!replies.some(r=>r.handle==='h'+n)&&!failures.length;i++)await sleep(5);};
  try{
    add(...pair('d',doc,'Document'));await finish('d');q.release('hd','nd');
    add(...pair('p',parent,mode==='parent_class'?'Other':'Script',doc));await finish('p');
    if(mode!=='unreleased')q.release('hp','np',mode!=='no_browser_proof');
    if(mode==='ambiguous'){add(...pair('p2',parent,'Script',doc));await finish('p2');q.release('hp2','np2',true);}
    const parts=pair('c',child,'Script',parent);
    const [a,b]=parts.map(x=>x.params);
    if(mode==='wrong_session')parts[1].sessionId='other';
    if(mode==='wrong_loader')a.loaderId='other';
    if(mode==='wrong_frame')a.frameId='other';
    if(mode==='mismatch')b.request.headers.referer=js+'sibling.js';
    if(mode==='missing')delete b.request.headers.referer;
    if(mode==='foreign')a.request.headers.referer=b.request.headers.referer='https://example.invalid/_nuxt/parent.js';
    if(mode==='outside')a.request.headers.referer=b.request.headers.referer=base+'/parent.js';
    if(mode==='query')a.request.url=b.request.url=child+'?';
    if(mode==='fragment')a.request.headers.referer=b.request.headers.referer=parent+'#';
    if(mode==='userinfo')a.request.headers.referer=b.request.headers.referer=parent.replace('https://','https://test@');
    if(mode==='redirect')a.redirectResponse={};
    if(mode==='post')a.request.method=b.request.method='POST';
    if(mode==='body')b.request.hasPostData=true;
    if(mode==='credential')b.request.headers.Authorization='inert';
    if(mode==='different_class')a.type=b.resourceType='XHR';
    if(mode==='beacon')a.request.url=b.request.url='https://static.cloudflareinsights.com/beacon.min.js';
    const proposed=mode==='no_claim'?undefined:mode==='wrong_handle'?{...claim,handle:'hx'}:
      mode==='wrong_id'?{...claim,network:'nx'}:claim;
    if(mode==='ok'){
      add(...parts,proposed);await finish('c');
      assert.deepEqual(failures,[]);assert.equal(read.at(-1).ref,parent);
      q.release('hc','nc',true);await turn();assert.equal(q.receipt().ops,3);
    }else{
      assert.throws(()=>add(...parts,proposed));await turn();
      assert(!read.some(x=>x.id==='nc'));assert(!replies.some(x=>x.handle==='hc'));
    }
  }finally{q.stop();await Promise.allSettled(q.tasks);}
}
test('transport/completion/issuer counterfactuals never read or deliver the refused child',async t=>{
  for(const mode of 'ok static comment string expression other_edge oversize bad_source mime parent_class unreleased no_browser_proof ambiguous wrong_session wrong_loader wrong_frame mismatch missing foreign outside query fragment userinfo redirect post body credential different_class beacon no_claim wrong_handle wrong_id'.split(' ')){
    await t.test(mode,()=>scenario(mode));
  }
});
test('a string, a URL-shaped object and a forged proof cannot authorize the header',()=>{
  const op=verifyPair(...pair('c',child,'Script',parent),owner);
  for(const token of [parent,{parent,child,network:'nc',handle:'hc'},null,undefined])
    assert.throws(()=>outgoing(op,profile.ua,token),/REFERER/);
});
test('one real HTTPS request over a private Unix socket presents the exact observed Referer',async()=>{
  const https=await import('node:https'),fs=await import('node:fs/promises');
  const {execFileSync}=await import('node:child_process'),{join}=await import('node:path'),{tmpdir}=await import('node:os');
  const d=await fs.mkdtemp(join(tmpdir(),'pb-module-')),sock=join(d,'s'),cert=join(d,'cert'),key=join(d,'key');
  let server,requests=0;
  try{
    execFileSync('openssl',['req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=fixture',
      '-addext','subjectAltName=DNS:staging.hirameki.dev','-keyout',key,'-out',cert],{stdio:'ignore',env:{PATH:'/usr/bin:/bin'}});
    const ca=await fs.readFile(cert);
    server=https.createServer({cert:ca,key:await fs.readFile(key)},(req,res)=>{
      assert.equal(req.url,'/_nuxt/child.js');assert.equal(req.method,'GET');
      assert.equal(req.headers.referer,parent);assert(!req.headers.authorization&&!req.headers.cookie);
      requests++;res.writeHead(200,{'content-type':'text/javascript'});res.end('export const proof=94;');
    });
    await new Promise((ok,no)=>server.once('error',no).listen(sock,ok));
    await scenario('ok',(opts,cb)=>https.request({...opts,agent:false,ca,socketPath:sock,servername:'staging.hirameki.dev'},cb));
    assert.equal(requests,1);
  }finally{if(server?.listening){server.closeAllConnections();await new Promise(ok=>server.close(ok));}await fs.rm(d,{recursive:true,force:true});}
});
test('actual fourth memory source and channel exercise the graph, marked prefetch, six permits and all 18 returns',async()=>{
  const f=await memorySource(30,false,false,true), rows=[],received=[];
  const parentURL=js+'burst-0.js',childURL=js+'burst-7.js', reads=new Map();
  const messages=async function*(){
    yield JSON.stringify({op:'bind',...owner});
    function msg(id,url,type,ref,more={}){
      const [start,pause]=pair(id,url,type,ref);
      if(url===js+'future.js'){start.params.type='Other';pause.params.resourceType='Fetch';pause.params.request.headers['sec-purpose']='prefetch';}
      return JSON.stringify({op:'pair',start,pause,...more});
    }
    const release=r=>JSON.stringify({op:'release',network:'n'+r.handle.slice(1),handle:r.handle,completedScript:r.handle==='hp'});
    yield msg('d',doc,'Document');
    while(!rows.length)await turn();
    yield release(rows[0]);
    const urls=f.urls.filter(u=>u!==doc&&u!==childURL);
    for(const [i,u] of urls.entries()){
      const type=u.endsWith('.css')?'Stylesheet':u.endsWith('.woff2')?'Font':u.endsWith('.svg')?'Image':'Script';
      yield msg(u===parentURL?'p':String(i),u,type,doc);
    }
    let done=1;
    while(done<17){if(rows.length<=done){await sleep(1);continue;}assert(!rows[done].error);yield release(rows[done++]);}
    yield msg('c',childURL,'Script',parentURL,{module:claim});
    while(rows.length<18)await sleep(1);
    assert(!rows[17].error);yield release(rows[17]);yield JSON.stringify({op:'close'});
  };
  await serve(messages(),o=>rows.push(o),{close:async()=>f.verify()},async(...args)=>{
    const r=await f.read(...args),url=args[0].url;
    if([doc,parentURL,childURL].includes(url))reads.set(url,Buffer.from(r.body,'base64').toString());
    received.push(args[0].network);return r;
  },'OTHER_FETCH');
  const last=rows.at(-1);
  assert.equal(received.length,18);assert.equal(last.ops,18);assert.equal(last.peak,6);assert.equal(last.httpPeak,6);
  assert(last.closed&&last.queued>0&&last.queued===last.resumed);
  assert(!reads.get(doc).includes(childURL));assert(reads.get(doc).includes('type=module'));
  assert(reads.get(parentURL).includes("import(`./burst-7.js`)"));assert(reads.get(childURL).includes('export const proof=94'));
});

test('a second parent pairing while the child is queued invalidates its send-time join',async()=>{
  const calls=[],fault=[];
  const q=new Scheduler(owner,async(op,s,charge,ticket)=>{
    outgoing(op,profile.ua,ticket);calls.push(op.network);
    const result=op.url===doc?reply('doc','text/html'):reply(src);
    charge(result.bytes);return result;
  },()=>{},(why,h,pair,label,facts)=>{fault.push({why,h,label,facts});q.stop()},profile.ua);
  try{
    q.add(...pair('d',doc,'Document'));await turn();q.release('hd','nd');
    q.add(...pair('p',parent,'Script',doc));await turn();q.release('hp','np',true);
    for(let i=0;i<6;i++)q.add(...pair(i,js+'hold-'+i+'.js','Script',doc));
    await turn();
    q.add(...pair('c',child,'Script',parent),claim);
    q.add(...pair('p2',parent,'Script',doc));
    assert.equal(q.queue.length,2);
    q.release('h0','n0');await turn();
    assert.equal(fault.length,1);const [r]=fault;assert.equal(r.why,'REFERER');assert.equal(r.h,'hc');
    assert.equal(r.label,'TRANSPORT_PARENT');assert.equal(r.facts.phase,'PRE_READ');assert.equal(r.facts.uniqueParent,false);
    assert(r.facts.ledgerReleased && !calls.includes('nc'));
  }finally{q.stop();await Promise.allSettled(q.tasks);}
});
test('the fourth native fixture memory receiver also denies unproven children with zero child reads',async t=>{
  for(const mode of ['incomplete','forged','mismatch','class','origin','outside','foreign_session']){
    await t.test(mode,async()=>{
      const f=await memorySource(0,false,false,true),reads=[],packets=[];
      const p=js+'burst-0.js',c=js+'burst-7.js';
      function wire(id,url,type,ref,claimValue){
        const [start,pause]=pair(id,url,type,ref);
        if(id==='c'&&mode==='mismatch')pause.params.request.headers.referer=js+'other.js';
        if(id==='c'&&mode==='foreign_session')start.sessionId='other';
        return JSON.stringify({op:'pair',start,pause,module:claimValue});
      }
      async function* inputs(){
        yield JSON.stringify({op:'bind',...owner});yield wire('d',doc,'Document');
        while(!packets.length)await turn();yield JSON.stringify({op:'release',handle:'hd',network:'nd'});
        yield wire('p',p,'Script',doc);while(packets.length<2)await sleep(1);
        if(mode!=='incomplete')yield JSON.stringify({op:'release',handle:'hp',network:'np',completedScript:true});
        yield wire('c',c,mode==='class'?'XHR':'Script',mode==='origin'?'https://example.invalid/_nuxt/a.js':
          mode==='outside'?base+'/a.js':p,mode==='forged'?{network:'nd',handle:'hd'}:claim);
      }
      const prior=process.exitCode;
      try{
        await serve(inputs(),pkt=>packets.push(pkt),{close:async()=>{}},(...args)=>{
          reads.push(args[0].network);return f.read(...args);
        },'OTHER_FETCH');
        assert.deepEqual(reads,['nd','np']);assert.equal(packets.length,3);
        assert(['REFERER','JS_START_SESSION'].includes(packets[2].error));assert.equal(packets[2].handle,'hc');
      }finally{process.exitCode=prior;}
    });
  }
});
