import {readFileSync, realpathSync, readlinkSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../../',import.meta.url)).replace(/\/$/,'');
const entry='tools/literal-fanout/launch.py';
const args=Buffer.from(['/usr/bin/python3','-I','-B',entry,'--staging',''].join('\0'));
const entryHash='ee297f6670e40e406ab97550511cd824749ef933d9cab08807a9e32c0b66c40c';
export function parentMatches(pid){
  const proc='/proc/'+pid;
  return readFileSync(proc+'/cmdline').equals(args) &&
    readlinkSync(proc+'/exe')===realpathSync('/usr/bin/python3') &&
    realpathSync(proc+'/cwd')===root &&
    createHash('sha256').update(readFileSync(root+'/'+entry)).digest('hex')===entryHash;
}
export function grantMatches(g,env){
  return g && Object.keys(g).sort().join(',')==='attempt,binary,closed,head,issuerWitness,job,moduleWitness,pairWitness,run' &&
    g.issuerWitness==='CLOSED_DEFAULT_WORLD_BEACON_BYTES_RUM_FAILED' && g.moduleWitness==='DYNAMIC_LITERAL_LOADED' && g.pairWitness==='OTHER_FETCH' && g.closed===true && g.attempt===1 &&
    g.job==='staging' && g.job===env.PB_JOB &&
    typeof g.run==='string' && /^[1-9][0-9]{0,14}$/.test(g.run) && g.run===env.PB_RUN &&
    typeof g.head==='string' && /^[0-9a-f]{40}$/.test(g.head) && g.head===env.PB_HEAD &&
    g.binary==='08d5a3fba3197010b28113da201bd31a49b4439619dbf558f8040e4015c787bb';
}
