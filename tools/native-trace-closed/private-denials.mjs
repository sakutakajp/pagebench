// Process-local closed-test receipt. A new child is required for a new journal.
// Only ordinals and enumerated buckets can enter the file or the RAM mirror.
import * as fs from 'node:fs';
import {join,resolve} from 'node:path';

const layers=['HTTP','CONNECT','UPGRADE','CDP'];
const buckets=['FIXED_DOCUMENT','FIXED_FONT','FIXED_PREFETCH','OTHER_REDACTED','MISSING'];
const reasons={
  HTTP:['DISABLED','OVERFLOW','METHOD','HOST','CREDENTIAL','ROUTE','DUPLICATE','MARKER','ORDER','UNKNOWN'],
  CONNECT:['TUNNEL_DENIED'],UPGRADE:['UPGRADE_DENIED'],
  CDP:['LIMIT','BINDING','SCOPE','STAGE_OR_REDIRECT','METHOD_OR_CREDENTIAL','FIXED_ROUTE','FIXTURE_POLICY','STOPPED','UNKNOWN'],
};
const LIMIT=2048, pathName='closed-denials.fixed';
const c=fs.constants;
const plain=x=>x!==null && typeof x==='object' && Object.getPrototypeOf(x)===Object.prototype;
const fields=(x,keys)=>plain(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
const check=ok=>{if(!ok)throw Error('PRIVATE_DENIAL_RECEIPT');};
let active;

export function validDenialReceipt(r){
  return fields(r,['status','events','http','connect','upgrade','cdp','removed'])&&
    ['COMPLETE','INCOMPLETE'].includes(r.status)&&typeof r.removed==='boolean'&&
    [r.events,r.http,r.connect,r.upgrade,r.cdp].every(x=>Number.isInteger(x)&&x>=0&&x<=LIMIT)&&
    r.events===r.http+r.connect+r.upgrade+r.cdp&&
    (r.status!=='COMPLETE'||r.removed);
}
export function recordDenial(layer,reason,bucket){
  return active?.record(layer,reason,bucket)===true;
}
// False before open, after seal, or upon any loss. The route guard must still
// reject; failure of this evidence can never make an HTTP operation eligible.
export function journalReady(){return active?.ready()===true;}

export function openPrivateDenials(home){
  check(!active&&typeof home==='string'&&home===resolve(home)&&fs.realpathSync(home)===home);
  const dir=fs.lstatSync(home);
  check(dir.isDirectory()&&dir.uid===process.getuid()&&(dir.mode&0o7777)===0o700);
  const path=join(home,pathName), rows=[], counts=[0,0,0,0];
  let fd=fs.openSync(path,c.O_WRONLY|c.O_CREAT|c.O_EXCL|c.O_NOFOLLOW,0o600);
  let broken=false,sealed=false,verified=false,removed=false;
  const owned=s=>s.isFile()&&s.uid===dir.uid&&(s.mode&0o7777)===0o600&&s.nlink===1;
  const identity=fs.fstatSync(fd);
  const same=s=>owned(s)&&s.dev===identity.dev&&s.ino===identity.ino;
  if(!same(identity)){fs.closeSync(fd);throw Error('PRIVATE_FILE_MODE');}
  function receipt(){return {status:sealed&&verified&&!broken&&removed?'COMPLETE':'INCOMPLETE',
    events:rows.length,http:counts[0],connect:counts[1],upgrade:counts[2],cdp:counts[3],removed};}
  function record(layer,reason,bucket){
    if(sealed||broken||rows.length>=LIMIT||!layers.includes(layer)||
        !reasons[layer].includes(reason)||!buckets.includes(bucket)){
      broken=true;return false;
    }
    const line=JSON.stringify([rows.length+1,layer,reason,bucket])+'\n';
    try{
      const bytes=Buffer.from(line);
      check(fs.writeSync(fd,bytes)===bytes.length);
      rows.push(line);counts[layers.indexOf(layer)]++;
      return true;
    }catch{broken=true;return false;}
  }
  function finish(expected){
    if(sealed){broken=true;return receipt();}
    sealed=true;
    let read;
    try{
      fs.fsyncSync(fd);
      const s=fs.fstatSync(fd);check(same(s)&&s.size<=128*LIMIT);
      fs.closeSync(fd);fd=undefined;
      read=fs.openSync(path,c.O_RDONLY|c.O_NOFOLLOW);
      const other=fs.fstatSync(read);check(same(other)&&other.size===s.size);
      const buffer=Buffer.alloc(s.size), n=fs.readSync(read,buffer,0,s.size,0);
      check(n===s.size&&same(fs.fstatSync(read))&&fs.fstatSync(read).size===n);
      check(buffer.equals(Buffer.from(rows.join(''))));
      check(fields(expected,layers)&&layers.every((k,i)=>Number.isInteger(expected[k])&&expected[k]===counts[i]));
      verified=true;
    }catch{broken=true;}
    finally{
      for(const handle of [fd,read])if(handle!==undefined)try{fs.closeSync(handle);}catch{broken=true;}
      fd=undefined;
      try{
        check(same(fs.lstatSync(path)));
        fs.unlinkSync(path);
        try{fs.lstatSync(path);}catch(e){if(e.code==='ENOENT')removed=true;}
      }catch{broken=true;}
    }
    return receipt();
  }
  active={record,ready:()=>!sealed&&!broken};
  return Object.freeze({finish,receipt});
}
