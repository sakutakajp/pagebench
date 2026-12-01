// Closed source only. The URL keys exercise the staged policy; all representations
// come from this finite map and the bundled font. No DNS, HTTPS agent, or socket.
import {createInterface} from 'node:readline';
import {setTimeout as sleep} from 'node:timers/promises';
import {pathToFileURL} from 'node:url';
import {asset} from '../font-ab-closed/fixture.mjs';
import {serve} from './channel.mjs';
import {ModuleLedger} from './module-ledger.mjs';
import {readFileSync} from 'node:fs';
const beacon='https://static.cloudflareinsights.com/beacon.min.js';
const script=readFileSync(new URL('../rum-closed/fixture-beacon.js',import.meta.url),'utf8');
import {check,verifyMime} from '../quoted-source/operations.mjs';
import {outgoing} from '../module-parent/https.mjs';
import {profile} from '../single-page-audit/audit.mjs';
const origin='https://staging.hirameki.dev',images='https://image.hirameki.dev',doc=origin+'/ja/';
const scripts=count=>Array.from({length:count},(_,i)=>origin+'/_nuxt/burst-'+i+'.js');
const img=Array.from({length:6},(_,i)=>images+'/burst-'+i+'.svg');
const style=origin+'/_nuxt/burst.css',font=origin+'/_nuxt/burst.woff2',prefetch=origin+'/_nuxt/future.js';
export async function memorySource(delay=1200,wideModel=false,inlineFixture=false,percentFixture=false){
  const js=scripts(wideModel?25:8);
  if(!percentFixture||wideModel)throw Error('CLOSED_ONLY');
  js[6]=beacon;
  let exactParent;
  const files=new Map(),seen=new Set();let open=0,peak=0,marked=0;
  const add=(url,mime,body,types,slow=false)=>files.set(url,{mime,body:Buffer.from(body),types,slow});
  add(doc,'text/html','<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width"><link rel=icon href="data:,"><link rel=stylesheet href="'+style+'">'+
    js.filter(u=>!percentFixture||u!==js[7]).map(u=>'<script '+(percentFixture&&u===js[0]?'type=module':'async')+' src="'+u+'"></script>').join('')+'<link rel=prefetch href="'+prefetch+'"><main id=home-content><h1 id=home-title>ABC 123</h1><p>Closed rendering and request concurrency control.</p>'+
    (inlineFixture?'<img id="pb-inline" width="2" height="2" src="data:image/svg+xml;base64,'+
      Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="2" height="2"><rect width="2" height="2" fill="#318b4e"/></svg>').toString('base64')+'">':'')+
    (percentFixture?'<img width="16" height="16" src="data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width=\'16\' height="16" viewBox="0 0 16 16"><g><rect width="16" height="16" fill="#318b4e"/><rect x="4" y="4" width="8" height="8" fill="#2040c0"/></g></svg>').replaceAll("'","&#39;")+'">':'')+
    img.map(u=>'<img width=8 height=8 src="'+u+'" alt="">').join('')+'</main>',['Document']);
  add(style,'text/css','@font-face{font-family:Joint;src:url("'+font+'") format("woff2");font-display:block}h1{font-family:Joint}', ['Stylesheet']);
  add(font,'font/woff2',await asset(),['Font']);
  add(prefetch,'text/javascript','void 0;',['Fetch','Other','Prefetch']);
  for(const u of js){
    const body=percentFixture && u===js[0]
      ? "addEventListener('load',()=>{history.replaceState(history.state,'',location.href); history.replaceState(history.state,'',location.href); import(`./burst-7.js`).then(m=>{if(m.proof===94){document.documentElement.dataset.moduleProof='loaded';dispatchEvent(new Event('pb-fixture-rum'));}});},{once:true});"
      : u===beacon ? script : percentFixture && u===js[7] ? 'export const proof=94;' : 'void 0;';
    // A closed bundler-like parent with the real import after the former limit.
    // The declarations are private to this fixture module and never invoked.
    let delivered=body;
    if(u===js[0]){
      const declarations=Array.from({length:12000},(_,i)=>
        'function section'+i+'(item){return item===null?null:item.value}').join(';');
      const dormant=Array.from({length:1024},(_,i)=>
        "function part"+i+"(){return import(`./chunk-"+i+".js`)}").join(';');
      // All decoys stay dormant; the only executed dynamic import is the final child.
      const decoys=[
        "/* import(`./missing.js`) */",
        "function substitution(part){return import(`./${part}.js`)}",
        "function escaped(){return import(`./esc\\x61ped.js`)}",
        "const preloadTable=['./future.js','./burst-1.js']"
      ].join(';');
      delivered=(declarations+';'+dormant+';'+decoys+';').padEnd(1024*1024-body.length,' ')+body;
    }
    add(u,'text/javascript',delivered,['Script'],true);
  }
  for(const u of img)add(u,'image/svg+xml','<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8"><rect width="8" height="8"/></svg>',['Image'],true);
  return {
    async read(op,signal,charge,parent){
      const f=files.get(op.url);check(f&&op.method==='GET'&&f.types.includes(op.type)&&!seen.has(op.url),'SCOPE');
      const h=outgoing(op,profile.ua,parent);
      if(percentFixture&&op.url===js[7])check(h.referer===js[0],'REFERER');
      const marker=(h.purpose==='prefetch'||h['sec-purpose']==='prefetch');
      check(marker===(op.url===prefetch),'HEADER_PURPOSE');if(marker)marked++;
      verifyMime(op,f.mime);seen.add(op.url);peak=Math.max(peak,++open);
      try{
        if(f.slow)await sleep(delay,undefined,{signal});
        check(!signal.aborted,'CANCELLED');charge(f.body.length);
        const result={responseCode:200,mime:f.mime,bytes:f.body.length,body:f.body.toString('base64'),
          responseHeaders:[{name:'Content-Type',value:f.mime},{name:'Cache-Control',value:'no-store'}]};
        if(op.url===js[0])exactParent={op,result};
        return result;
      }finally{open--}
    },
    verify(){
      check(seen.size===files.size&&marked===1&&!open&&peak===6&&exactParent,'PERMIT_STATE');
      // An independent, memory-only negative against the same delivered bytes. No read adapter.
      const {op,result}=exactParent;
      const ledger=new ModuleLedger();
      ledger.register(op);ledger.received(op.network,result);ledger.release(op.network,op.handle,true);
      const row=ledger.scripts.get(op.network);
      check(row?.edges?.size===1025&&row.edges.has(js[7]),'PERMIT_STATE');
      const ref={referer:op.url};
      // Each would be policy-eligible by URL. None has a literal edge from this parent.
      for(const url of [origin+'/_nuxt/missing.js',origin+'/_nuxt/substituted.js',
                        origin+'/_nuxt/escaped.js',prefetch,js[1]]){
        const missing={...op,url,network:'fixture-missing',handle:'fixture-missing',
          startHeaders:ref,headers:ref};
        let reason;
        try{ledger.admit(missing,{network:op.network,handle:op.handle});}catch(e){reason=e.moduleCheck;}
        check(reason==='DYNAMIC_LITERAL'&&!ledger.claims.has(missing.network),'PERMIT_STATE');
      }
      exactParent=null;
    },
    urls:[...files.keys()]
  };
}
async function* guard(input){
  for await(const line of input){
    if(line.length>524288)throw Error('PAIR_MESSAGE');
    const p=JSON.parse(line);
    if(p.op==='pair' && [p.start,p.pause].some(e=>e.params.request.method!=='GET'))throw Error('METHOD');
    yield line;
  }
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  const f=await memorySource(1200,process.argv[2]==='--model35',process.argv[2]==='--inline-fixture',process.argv[2]==='--percent-fixture');
  process.stdout.write(JSON.stringify({ready:true})+'\0');
  await serve(guard(createInterface({input:process.stdin})),o=>process.stdout.write(JSON.stringify(o)+'\0'),
    {close:async()=>f.verify()},f.read,null); // Memory-only source; no HTTPS agent exists.
}
