// Only numeric counts and fixed enums leave the process. The existing private
// journal still attests every decision. These additional counts describe the
// request as received by the loopback proxy; they cannot identify its initiator.
import {isIP} from 'node:net';
import {
  journalReady as baseReady, openPrivateDenials as openBase,
  recordDenial as writeBase, validDenialReceipt as validBase,
} from '../native-trace-closed/private-denials.mjs';

const layers=['HTTP','CONNECT','UPGRADE'];
const timing=['BEFORE_DOCUMENT','DOCUMENT_OPEN','AFTER_DOCUMENT','UNKNOWN'];
const comparisons=['FIXTURE_HTTP','OTHER_HTTP','FIXTURE_CONNECT','FIXTURE_HOST_DIFFERENT_PORT',
  'OTHER_HOST_443','OTHER_HOST_DIFFERENT_PORT','UNKNOWN'];
const agreement=['MATCH','CONFLICT','FROM_HOST_ONLY','MISSING','UNKNOWN'];
const shapes=['DOCUMENT_PATH','FONT_PATH','PREFETCH_PATH','OTHER_REDACTED','NO_PATH','UNKNOWN'];
const reasons={HTTP:['DISABLED','OVERFLOW','METHOD','HOST','CREDENTIAL','ROUTE','DUPLICATE','MARKER','ORDER','UNKNOWN'],
  CONNECT:['TUNNEL_DENIED'],UPGRADE:['UPGRADE_DENIED']};
const buckets=['FIXED_DOCUMENT','FIXED_FONT','FIXED_PREFETCH','OTHER_REDACTED','MISSING'];
const groupFields=['layer','reason','bucket','target','host','shape','phase'];
const MAX_ROWS=2048,MAX_GROUPS=128;
const keys=(o,ks)=>!!o&&Object.getPrototypeOf(o)===Object.prototype&&Object.keys(o).length===ks.length&&ks.every(k=>Object.hasOwn(o,k));
const numeric=n=>Number.isInteger(n)&&n>=0&&n<=MAX_ROWS;
let collector;
const ip='127.0.0.1',port=47500;

function authority(raw, defaultPort) {
  if(typeof raw!=='string'||raw.length>260)return null;
  const match=/^([a-z0-9.-]{1,253})(?::([1-9][0-9]{0,4}))?$/i.exec(raw);
  if(!match)return null;
  const name=match[1].toLowerCase(),n=match[2]?Number(match[2]):defaultPort;
  if(!n||n>65535||!/^[a-z0-9]/.test(name))return null;
  if(isIP(name)!==4) {
    // Exclude alternate IPv4 spellings, including hexadecimal/numeric last labels.
    const labels=name.split('.');
    if(labels.some(l=>!(/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(l)))||
      /^(?:[0-9]+|0x[0-9a-f]+)$/i.test(labels.at(-1)))return null;
  }
  return {name,port:n};
}
const pathShape=p=>p==='/fixture'?'DOCUMENT_PATH':p==='/font-a.ttf'?'FONT_PATH':
  p==='/closed-prefetch.txt'?'PREFETCH_PATH':'OTHER_REDACTED';

export function socketShape(layer, request) {
  const raw=request?.url, header=request?.headers?.host;
  const hostFields=request?.headersDistinct?.host;
  const ambiguous=hostFields!==undefined&&(!Array.isArray(hostFields)||hostFields.length!==1||hostFields[0]!==header);
  const unknown={target:'UNKNOWN',host:'UNKNOWN',shape:'UNKNOWN'};
  if(typeof raw!=='string'||!raw.length||raw.length>2048||/[\x00-\x20\x7f\\#]/.test(raw))return unknown;
  let dest=null,fromHost=false,shape='UNKNOWN',defaultPort=80;
  if(layer==='CONNECT'){
    dest=authority(raw,null);defaultPort=null;shape='NO_PATH';
  }else if(layer==='HTTP'||layer==='UPGRADE'){
    if(raw.startsWith('/')&&!raw.startsWith('//')){
      dest=ambiguous?null:authority(header,defaultPort);fromHost=true;shape=pathShape(raw);
    }else{
      // Only unambiguous plaintext HTTP absolute-form is interpreted here.
      const m=/^http:\/\/([^/?#]+)(\/.*)?$/.exec(raw);
      if(m){dest=authority(m[1],defaultPort);shape=pathShape(m[2]??'/');}
    }
  }
  if(!dest)return {...unknown,shape};
  const h=authority(header,defaultPort);
  const host=ambiguous?'UNKNOWN':fromHost?'FROM_HOST_ONLY':header==null?'MISSING':!h?'UNKNOWN':
    h.name===dest.name&&h.port===dest.port?'MATCH':'CONFLICT';
  const fixture=dest.name===ip&&dest.port===port;
  const target=layer==='CONNECT'?(fixture?'FIXTURE_CONNECT':dest.name===ip?'FIXTURE_HOST_DIFFERENT_PORT':
    dest.port===443?'OTHER_HOST_443':'OTHER_HOST_DIFFERENT_PORT'):(fixture?'FIXTURE_HTTP':'OTHER_HTTP');
  return {target,host,shape};
}

function validGroup(g) {
  if(!keys(g,[...groupFields,'count'])||!layers.includes(g.layer)||!reasons[g.layer].includes(g.reason)||
    !buckets.includes(g.bucket)||!comparisons.includes(g.target)||!agreement.includes(g.host)||
    !shapes.includes(g.shape)||!timing.includes(g.phase)||!numeric(g.count)||g.count<1)return false;
  return g.layer==='CONNECT' ? g.bucket==='MISSING'&&['NO_PATH','UNKNOWN'].includes(g.shape)&&
    !['FIXTURE_HTTP','OTHER_HTTP'].includes(g.target) :
    ['FIXTURE_HTTP','OTHER_HTTP','UNKNOWN'].includes(g.target)&&g.shape!=='NO_PATH';
}
const groupKey=g=>groupFields.map(k=>g[k]).join('|');

export function validDenialReceipt(v) {
  if(!keys(v,['status','events','http','connect','upgrade','cdp','removed','socket']))return false;
  const {socket,...prior}=v;
  if(!validBase(prior)||!keys(socket,['coverage','groups'])||!['COMPLETE','INCOMPLETE'].includes(socket.coverage)||
    !Array.isArray(socket.groups)||socket.groups.length>MAX_GROUPS)return false;
  const sums={HTTP:0,CONNECT:0,UPGRADE:0};let previous='';
  for(const group of socket.groups){
    if(!validGroup(group))return false;
    const key=groupKey(group);if(key<=previous)return false;
    previous=key;sums[group.layer]+=group.count;
  }
  const equal=layers.every(l=>sums[l]===v[l.toLowerCase()]);
  return layers.every(l=>sums[l]<=v[l.toLowerCase()])&&(socket.coverage!=='COMPLETE'||equal)&&
    (v.status!=='COMPLETE'||socket.coverage==='COMPLETE');
}

export const recordDenial=writeBase;
export const journalReady=()=>Boolean(baseReady()&&collector&&!collector.broken);
export function recordSocketDenial(layer,reason,bucket,request,phase) {
  // First persist the original decision. An observation failure cannot
  // change its meaning; callers still send the same rejection.
  if(!writeBase(layer,reason,bucket))return false;
  if(!collector||collector.broken)return false;
  try {
    const group={layer,reason,bucket,...socketShape(layer,request),phase,count:1};
    if(!validGroup(group))throw Error('FIXED_SHAPE');
    const id=groupKey(group),old=collector.groups.get(id);
    if(old){if(old.count>=MAX_ROWS)throw Error('BOUND');old.count++;}
    else{if(collector.groups.size>=MAX_GROUPS)throw Error('BOUND');collector.groups.set(id,group);}
    return true;
  }catch{collector.broken=true;return false;}
}

export function openPrivateDenials(home) {
  const base=openBase(home);collector={broken:false,groups:new Map()};
  function project(r){
    const groups=[...collector.groups.entries()].sort(([a],[b])=>a<b?-1:a>b?1:0).map(([,g])=>({...g}));
    const exact=layers.every(l=>groups.reduce((n,g)=>n+(g.layer===l?g.count:0),0)===r[l.toLowerCase()]);
    const complete=exact&&!collector.broken&&r.status==='COMPLETE';
    return {...r,status:complete?'COMPLETE':'INCOMPLETE',socket:{coverage:complete?'COMPLETE':'INCOMPLETE',groups}};
  }
  return Object.freeze({finish:e=>project(base.finish(e)),receipt:()=>project(base.receipt())});
}
