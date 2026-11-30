import {readFileSync, readlinkSync} from 'node:fs';
import {networkInterfaces} from 'node:os';
import {execFileSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';
import {FONT, DOCUMENT} from '../font-ab-closed/config.mjs';
import {empty} from '../font-ab-closed/record.mjs';
import {run} from '../font-ab-closed/native.mjs';
import {nodeControl} from '../font-ab-closed/control.mjs';
import {openGuarded} from '../cdp-startup-diagnostic/fixture-runner.mjs';
import {browserFileHash} from '../ab-observe/config.mjs';
import {install, snapshot} from '../connect-postflush-closed/net-guard.mjs';
import {scopedRecord, VERSIONS} from './model.mjs';

export function isolated({outer, inner, devices, interfaces, uid, status}) {
  return /^net:\[\d+\]$/.test(outer) && /^net:\[\d+\]$/.test(inner) && outer !== inner &&
    uid > 0 && devices.split('\n').slice(2).filter(Boolean).map(l=>l.split(':')[0].trim()).join() === 'lo' &&
    Object.keys(interfaces).join() === 'lo' && interfaces.lo.every(x=>x.internal && ['127.0.0.1','::1'].includes(x.address)) &&
    ['CapInh','CapPrm','CapEff','CapBnd','CapAmb'].every(name=>new RegExp('^'+name+':\\s+0+$','m').test(status));
}

// Passive classification of an already-received event; missing/ambiguous stays UNKNOWN.
export class Terminal {
  id = null; phase = 'UNKNOWN'; ambiguous = false;
  see(m, gateway) {
    if (gateway.events.stopped || !gateway.primary || m.sessionId !== gateway.primary) return;
    const p = m.params;
    if (m.method === 'Network.requestWillBeSent' && p?.type === 'Font') {
      if (this.id !== null || typeof p.requestId !== 'string' || !p.requestId || p.requestId.length > 256 ||
          p.request?.url !== FONT || p.request.method !== 'GET' || p.documentURL !== DOCUMENT ||
          !gateway.events.documentLoader || p.loaderId !== gateway.events.documentLoader ||
          !gateway.events.documentFrame || p.frameId !== gateway.events.documentFrame || p.redirectResponse) {
        this.ambiguous = true;
      } else this.id = p.requestId;
    } else if (this.id && p?.requestId === this.id && ['Network.loadingFinished','Network.loadingFailed'].includes(m.method)) {
      if (this.phase !== 'UNKNOWN') this.ambiguous = true;
      this.phase = m.method === 'Network.loadingFinished' ? 'FINISHED' : 'FAILED';
    }
  }
  result() { return this.ambiguous ? 'UNKNOWN' : this.phase; }
}

export function boundary(outer) {
  if (process.version !== 'v22.19.0' || process.env.CHROME_PATH !== '/cft/chrome' ||
      Object.keys(process.env).some(k=>!['CHROME_PATH','PATH','LANG','TMPDIR','HOME','PWD'].includes(k)) ||
      !isolated({outer, inner:readlinkSync('/proc/self/ns/net'), devices:readFileSync('/proc/net/dev','utf8'),
        interfaces:networkInterfaces(), uid:process.getuid(), status:readFileSync('/proc/self/status','utf8')})) throw Error('BOUNDARY');
}
export async function inner([version, digest, identity, outer]) {
  boundary(outer);
  const scope = JSON.parse(identity), record = empty(scope), terminals = [];
  if (!VERSIONS.includes(version) || !scopedRecord(record,scope) || !/^[0-9a-f]{64}$/.test(digest)) throw Error('BINARY');
  install();
  const hash = async () => {
    const actual = await browserFileHash();
    if (actual !== digest) throw Error('BINARY');
    return actual;
  };
  await hash();
  const cli = execFileSync('/cft/chrome',['--version'],{encoding:'utf8',timeout:10000,maxBuffer:512,stdio:['ignore','pipe','pipe']}).trim();
  if (cli !== 'Google Chrome for Testing '+version) throw Error('VERSION');
  record.admission='ADMITTED';
  record.control=await nodeControl()?'PASSED':'FAILED';
  if (record.control==='PASSED') {
    const open = async (Base, fixture) => {
      const terminal = new Terminal();
      terminals.push(terminal);
      class Passive extends Base {
        receive(raw) {
          try { if (typeof raw === 'string' && raw.length <= 1048576) terminal.see(JSON.parse(raw),this);
                else terminal.ambiguous=true; } catch { terminal.ambiguous=true; }
          return super.receive(raw);
        }
      }
      const ctx=await openGuarded(Passive, fixture);
      if (ctx.chrome !== 'Chrome/'+version) { await ctx.cleanup(); throw Error('VERSION'); }
      return ctx;
    };
    if (await run(record,{hash,open}) && !snapshot().blocked_connects && !snapshot().dns_attempts)
      record.status='COMPLETED_CLOSED_COMPARISON';
  }
  record.network=snapshot();
  if (!scopedRecord(record,scope)) throw Error('SCHEMA');
  return {record, terminal:record.cases.map((c,i)=>terminals[i]?.result()??'UNKNOWN')};
}
if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  try {
    if(process.argv.length===4 && process.argv[2]==='--boundary') {
      boundary(process.argv[3]);console.log(JSON.stringify({namespace:'LOOPBACK_ONLY'}));
    } else { const result=await inner(process.argv.slice(2)); console.log(JSON.stringify(result)); }
  }
  catch { process.exitCode=1; }
}

