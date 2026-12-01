import {inflateRawSync} from 'node:zlib';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {ModuleLedger as ObservedLedger} from '../ledger-outcome/module-ledger.mjs';
import {limits} from '../quoted-source/operations.mjs';

const small=256*1024, storage=4*1024*1024;
const helper=fileURLToPath(new URL('./parser_exec.py',import.meta.url));
const directory='https://staging.hirameki.dev/_nuxt/';
const basename=/^[A-Za-z0-9_-][A-Za-z0-9._-]{0,159}\.js$/;
const empty=()=>({status:'NO_EDGE',cost:0,edges:new Set()});

function unpack(packet) {
  if (!packet.length || packet.length>32768) return {status:'PARSER'};
  if (packet[0]!==0) {
    const status=packet.toString('utf8');
    if (status==='NO_EDGE') return empty();
    return {status:['INPUT','PARSER','STORAGE','INDEX_OUTPUT'].includes(status)?status:'PARSER'};
  }
  const data=inflateRawSync(packet.subarray(1),{maxOutputLength:storage});
  // Latin-1 is one-to-one with bytes. The grammar below rejects every non-ASCII byte.
  const text=data.toString('latin1');
  if (!text.startsWith('\n') || !text.endsWith('\n')) return {status:'PARSER'};
  let start=1,previous='',size=0;
  while (start<data.length) {
    const end=text.indexOf('\n',start), name=text.slice(start,end);
    if (end<0 || end-start>163 || !basename.test(name) || name<=previous) return {status:'PARSER'};
    previous=name;
    size++;
    start=end+1;
  }
  if (!size) return {status:'PARSER'};
  // Retain only this byte-charged ASCII dictionary. Delimiters forbid prefix/suffix matches.
  return {status:'INDEXED',cost:data.length,edges:{size,has(url){
    if (!url.startsWith(directory)) return false;
    const name=url.slice(directory.length);
    return basename.test(name) && data.includes(Buffer.from('\n'+name+'\n','ascii'));
  }}};
}
function extract(body,bytes) {
  const data=Buffer.from(body,'base64');
  if(data.length!==bytes||data.toString('base64')!==body)return {status:'INPUT'};
  // Only a rejection shortcut: no accepted exact literal can lack these ASCII bytes.
  if (!data.includes(Buffer.from('import('))) return empty();
  const child=spawnSync('/usr/bin/python3',['-I','-B',helper,String(process.pid),process.execPath],{
    cwd:'/',env:{LANG:'C',RAYON_NUM_THREADS:'1',UV_THREADPOOL_SIZE:'1'},input:data,
    stdio:['pipe','pipe','ignore'],timeout:3000,killSignal:'SIGKILL',maxBuffer:32*1024,
  });
  if(child.error||child.status!==0)return {status:'PARSER'};
  try {return unpack(child.stdout);} catch {return {status:'PARSER'};}
}

export class ModuleLedger extends ObservedLedger {
  received(network,result){
    const seen=this.observed.get(network),row=this.scripts.get(network);
    if(seen?.http!==undefined){
      seen.index='DUPLICATE';
      if(row){row.delivered=false;row.released=false;row.body=null;row.edges=new Set();}
      return;
    }
    super.received(network,result);
    if (!row || !seen) return;
    // Drop the inherited small-body representation immediately. Never fall back to its parser.
    if (row.body!==null) {this.retained-=row.body.length;row.body=null;row.delivered=false;}
    if(!Number.isSafeInteger(result.bytes)||result.bytes<=0||result.bytes>limits.response)return;
    if(result.bytes>small)seen.size='LARGE_DELIVERABLE';
    if(seen.http!=='OK_200'||seen.mime!=='JS'||!seen.encodedLength)return;
    const {status,edges,cost}=extract(result.body,result.bytes);
    seen.index=status;
    seen.roomAtReceipt=null;
    if(!edges)return;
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
