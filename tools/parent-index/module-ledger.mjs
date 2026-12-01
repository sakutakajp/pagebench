// Small receipts use the original ledger. Larger bodies contribute only compact
// literal edges. Ticket creation and both verification points stay in the parent.
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {ModuleLedger as ObservedLedger} from '../ledger-outcome/module-ledger.mjs';
import {limits} from '../quoted-source/operations.mjs';

const small=256*1024, storage=4*1024*1024;
const helper=fileURLToPath(new URL('./parser_exec.py',import.meta.url));
const relative=/^(?:\.\/|\/_nuxt\/)[A-Za-z0-9_-][A-Za-z0-9._-]{0,159}\.js$/;

function extract(body,bytes,parent){
  const data=Buffer.from(body,'base64');
  if(data.length!==bytes||data.toString('base64')!==body)return {status:'INPUT'};
  const child=spawnSync('/usr/bin/python3',['-I','-B',helper,String(process.pid),process.execPath],{
    cwd:'/',env:{LANG:'C',RAYON_NUM_THREADS:'1',UV_THREADPOOL_SIZE:'1'},input:data,
    stdio:['pipe','pipe','ignore'],timeout:3000,killSignal:'SIGKILL',maxBuffer:32*1024,
  });
  if(child.error||child.status!==0)return {status:'PARSER'};
  let result;
  try{result=JSON.parse(child.stdout);}catch{return {status:'PARSER'};}
  if(result?.status==='EDGE_COUNT'||result?.status==='INPUT')return {status:result.status};
  if(!['NO_EDGE','INDEXED'].includes(result?.status)||!Array.isArray(result.paths)||
     result.paths.length>128||(result.status==='NO_EDGE')!==(result.paths.length===0))return {status:'PARSER'};
  const edges=new Set();
  for(const p of result.paths){
    if(typeof p!=='string'||p.length>173||!relative.test(p))return {status:'PARSER'};
    const url=new URL(p,parent).href;
    if(url!==parent)edges.add(url);
  }
  return {status:edges.size?'INDEXED':'NO_EDGE',edges};
}

export class ModuleLedger extends ObservedLedger {
  received(network,result){
    const seen=this.observed.get(network),row=this.scripts.get(network);
    if(seen?.http!==undefined){
      // No second observation can replace a previous set of bytes, including at pre-read.
      seen.index='DUPLICATE';
      if(row){row.delivered=false;row.released=false;row.body=null;row.edges=new Set();}
      return;
    }
    super.received(network,result);
    if(!seen||!row||!Number.isSafeInteger(result.bytes)||result.bytes<=small||result.bytes>limits.response)return;
    seen.size='LARGE_DELIVERABLE';
    if(seen.http!=='OK_200'||seen.mime!=='JS'||!seen.encodedLength)return;
    const {status,edges}=extract(result.body,result.bytes,row.url);
    seen.index=status;
    seen.roomAtReceipt=null;
    if(!edges)return;
    // Keys are bounded ASCII URLs. Charge them to the SAME four-MiB evidence pool
    // as the legacy base64 (one character per byte); never retain a large body.
    const cost=[...edges].reduce((n,url)=>n+url.length,0);
    seen.roomAtReceipt=this.retained+cost<=storage;
    if(!seen.roomAtReceipt){seen.index='STORAGE';return;}
    row.edges=edges;row.delivered=true;this.retained+=cost;
  }
  refusal(phase,op,claim){
    return {...super.refusal(phase,op,claim),index:this.observed.get(claim.network)?.index??'UNOBSERVED'};
  }
  verify(op,claim){
    try{return super.verify(op,claim);}
    catch(e){
      if(e.moduleCheck==='DYNAMIC_LITERAL')e.ledgerFacts=this.refusal(this.claims.has(op.network)?'PRE_READ':'PAIR',op,claim);
      throw e;
    }
  }
}
