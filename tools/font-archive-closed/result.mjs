import {empty} from '../font-ab-closed/record.mjs';
import {VERSIONS,scopedRecord,baselinePhenotype,HISTORICAL_BINARY} from './model.mjs';
import {check} from './admit.mjs';

import {projectProbe} from './probe.mjs';

export const setupCodes=['HOST_PREREQUISITE','DESTINATION_UNCONFIRMED','ARCHIVE_FETCH_FAILED','SIGNATURE_UNCONFIRMED',
  'RELEASE_UNCONFIRMED','INDEX_UNCONFIRMED','PACKAGE_UNCONFIRMED','PLACEMENT_UNCONFIRMED','READBACK_UNCONFIRMED',
  'PLACED_VERIFIED','EXISTING_VERIFIED','UNKNOWN'];
export const phases=['ADMISSION','RUNNER_STORAGE','BWRAP_SETUP','RUNNER_ISOLATION','PREPARE_36','CLOSED_36','BASELINE_INCOMPLETE',
  'BASELINE_NOT_REPRODUCED','PREPARE_88','CLOSED_88','CANDIDATE_INCOMPLETE','COMPARED','CLEANUP_UNCONFIRMED'];
const digest=x=>typeof x==='string' && /^[a-f0-9]{64}$/.test(x);
export function hashes(x){check(x && Object.keys(x).sort().join() === 'archive,binary' && digest(x.archive) && digest(x.binary));return {archive:x.archive,binary:x.binary};}
export function receipt(x,s,index,h) {
  check(x && Object.keys(x).sort().join()==='record,terminal' && Array.isArray(x.terminal) &&
    x.terminal.length===4 && x.terminal.every(t=>['FINISHED','FAILED','UNKNOWN'].includes(t)));
  const v=scopedRecord(x.record,s);
  check(v && (v.chrome===null || v.chrome==='Chrome/'+VERSIONS[index]) && (v.binary_sha256===null || v.binary_sha256===h.binary));
  return {record:v,terminal:[...x.terminal]};
}
export function complete(x) {
  return x?.record.status==='COMPLETED_CLOSED_COMPARISON' && x.record.cases.every((c,i)=>
    c.cleanup==='COMPLETE' && c.process_close==='CONFIRMED' && c.profile_close==='DELETED' &&
    c.wire_close==='CLOSED' && c.http?.closed && !c.http.open_sockets && !c.http.socket_errors &&
    !c.http.client_errors && !c.http.upstream_connections && !c.http.overflow &&
    (c.delivery==='UNKNOWN' || x.terminal[i]==='FINISHED'));
}
export const reproduced=x=>complete(x)&&baselinePhenotype(x.record);
export function project(raw,scope) {
  const fallback={kind:'CFT_CLOSED_PATCH_V1',phase:'EVIDENCE_UNCONFIRMED',copies:[],score_saved:false};
  try{
    check(scope && scopedRecord(empty(scope),scope) && JSON.stringify(raw.scope)===JSON.stringify(scope) &&
      phases.includes(raw.phase) && Array.isArray(raw.copies) && raw.copies.length<=2 &&
      /^\d{8}\.\d{1,5}(?:\.\d{1,3})?$/.test(raw.image) && ['REMOVED','NOT_CREATED','UNKNOWN'].includes(raw.storage));
    const out={...fallback,scope,image:raw.image,platform:'UBUNTU_24_04_X64',distribution:'CFT_FULL_CHROME_LINUX64',
      metadata_commit:'e358622749ad35e0a84c8759464afd54296bbc12',phase:raw.phase,storage:raw.storage};
    if(raw.phase==='RUNNER_ISOLATION' || Object.hasOwn(raw,'probe'))out.isolation_probe=projectProbe(raw.probe);
    if(!['ADMISSION','RUNNER_STORAGE'].includes(raw.phase)){
      out.package_status=setupCodes.includes(raw.package_status)?raw.package_status:'UNKNOWN';
      if(!['BWRAP_SETUP','CLEANUP_UNCONFIRMED'].includes(raw.phase))
        check(out.package_status==='PLACED_VERIFIED'||out.package_status==='EXISTING_VERIFIED');
    }
    const results=[];
    for(const [i,item] of raw.copies.entries()){
      const h=hashes(item.hashes);
      if(i===1)check(reproduced(results[0]));
      const x=item.result===null?null:receipt(item.result,scope,i,h);
      results.push(x);
      out.copies.push({version:VERSIONS[i],observed_sha256:h,cdp_product:x?.record.chrome??null,
        version_cli:x?'VERIFIED':'UNKNOWN',namespace:x?'LOOPBACK_ONLY_VERIFIED':'UNKNOWN',
        historical_binary:i===0?(h.binary===HISTORICAL_BINARY?'MATCH':'DIFFERENT'):'NOT_APPLICABLE',
        strict:x && complete(x)?(x.record.cases.every(c=>c.strict_guard==='PASSED'&&!c.http.upgrade_denied)?'PASSED':'FAILED'):'UNKNOWN',
        evidence:x});
    }
    if(raw.phase==='COMPARED')check(raw.storage==='REMOVED' && results.length===2 && reproduced(results[0]) && complete(results[1]));
    out.baseline=reproduced(results[0])?'REPRODUCED':complete(results[0])?'NOT_REPRODUCED':'UNCONFIRMED';
    out.css='UNKNOWN';out.preload_css='UNKNOWN';
    if(out.phase==='COMPARED'){out.css=results[1].record.comparison_css;out.preload_css=results[1].record.comparison_preload_css;}
    return out;
  }catch{return fallback;}
}

