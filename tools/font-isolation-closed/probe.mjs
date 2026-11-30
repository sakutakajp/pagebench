import {spawnSync} from 'node:child_process';
import {resolve} from 'node:path';
import {DIR} from './admit.mjs';

// The fourth pipe belongs to the boundary-only Python worker. It closes on exec.
// No diagnostic marker is used by the positive admission predicate.
const checkpoints = new Map([
  ['A','PYTHON_REACHED'], ['AF','TOOL_FILE_CHECK'], ['AFV','TOOL_FILE_VERIFIED'],
  ['AFVH','EXEC_ATTEMPTED']
]);
const rejects = new Map([
  ['AFM','TOOL_MISSING'], ['AFS','TOOL_STAT_FAILED'], ['AFU','HOST_UID_REJECTED'],
  ['AFT','TOOL_TYPE_REJECTED'], ['AFO','TOOL_OWNER_REJECTED'], ['AFP','TOOL_MODE_REJECTED'],
  ['AFVHX','EXEC_FAILED']
]);
const unknown = () => ({last:'UNKNOWN',failure:'UNKNOWN'});
export const beforeProbe = () => ({last:'PARENT_BEFORE_SPAWN',failure:'UNKNOWN'});
function rejectAt(last,failure){return {last,failure};}
const outcomes = [
  unknown(),beforeProbe(),rejectAt('PARENT_BEFORE_SPAWN','SPAWN_FAILED'),
  ...Array.from(checkpoints.values(),last=>rejectAt(last,'UNKNOWN')),
  ...Array.from(rejects,([k,v])=>rejectAt(checkpoints.get(k.slice(0,-1)),v)),
  rejectAt('INNER_NODE_REACHED','INNER_BOOTSTRAP_FAILED'),
  rejectAt('INNER_REQUIREMENTS_CHECK','INNER_REQUIREMENTS_FAILED'),
  rejectAt('INNER_REQUIREMENTS_VERIFIED','NONE')
];
export function projectProbe(v){
  if(!v || Object.keys(v).sort().join()!=='failure,last')return unknown();
  return outcomes.find(o=>o.last===v.last && o.failure===v.failure)??unknown();
}
export function decodeFailure(r){
  if(r.error || r.signal){
    return r.pid===0 && ['ENOENT','EACCES'].includes(r.error?.code)
      ? rejectAt('PARENT_BEFORE_SPAWN','SPAWN_FAILED') : unknown();
  }
  const marks=r.output?.[3];
  if(typeof marks!=='string'||marks.length>5)return unknown();
  if(r.status===1 && r.stdout===''){
    if(rejects.has(marks))return rejectAt(checkpoints.get(marks.slice(0,-1)),rejects.get(marks));
    return rejectAt(checkpoints.get(marks)??'UNKNOWN','UNKNOWN');
  }
  if(marks==='AFVH' && r.status===79){
    if(r.stdout==='INNER_BOOTSTRAP_FAILED\n')return rejectAt('INNER_NODE_REACHED','INNER_BOOTSTRAP_FAILED');
    if(r.stdout==='INNER_REQUIREMENTS_FAILED\n')return rejectAt('INNER_REQUIREMENTS_CHECK','INNER_REQUIREMENTS_FAILED');
  }
  return unknown();
}
export function runBoundary(version,root,node,observe){
  const r=spawnSync('/usr/bin/python3',['-IB',resolve(DIR,'worker.py'),'boundary',version,root,node],
    {env:{PATH:'/usr/bin:/bin'},encoding:'utf8',stdio:['ignore','pipe','ignore','pipe'],maxBuffer:65536,
     timeout:240000,killSignal:'SIGKILL'});
  // Same exit, signal, spawn-error and exact parsed JSON checks as Slot 47.
  let passed=false;
  if(r.status===0 && !r.signal && !r.error) {
    try{passed=JSON.stringify(JSON.parse(r.stdout))==='{"namespace":"LOOPBACK_ONLY"}';}catch{}
  }
  observe(passed ? (r.output?.[3]==='AFVH'?rejectAt('INNER_REQUIREMENTS_VERIFIED','NONE'):unknown()) : decodeFailure(r));
  return passed;
}
