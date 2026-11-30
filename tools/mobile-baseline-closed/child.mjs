// The parent creates an empty HOME for exactly one closed child process.
import {lstatSync} from 'node:fs';
import {join} from 'node:path';
import {check,fixedWrite} from './protocol.mjs';
import {install,snapshot} from '../connect-postflush-closed/net-guard.mjs';
try{
  const phase=process.argv[2], keys=['PATH','LANG','TMPDIR','HOME','CHROME_PATH'];
  check(process.argv.length===3 && ['PREFETCH','FONT'].includes(phase) &&
    Object.keys(process.env).every(k=>keys.includes(k)) &&
    keys.every(k=>typeof process.env[k]==='string') && process.env.TMPDIR===process.env.HOME &&
    process.env.CHROME_PATH==='/opt/google/chrome/chrome' && process.getuid()>0);
  const home=lstatSync(process.env.HOME);
  check(home.isDirectory()&&home.uid===process.getuid()&&(home.mode&0o777)===0o700);
  install();
  let result;
  if(phase==='PREFETCH'){
    const {runPrefetch,validPrefetch}=await import('./prefetch.mjs');
    result=await runPrefetch();check(validPrefetch(result));
  }else{
    const {runFontCells,validateFontReceipt}=await import('./native.mjs');
    result=await runFontCells();check(validateFontReceipt(result));
  }
  const n=snapshot();check(n.installed&&n.blocked_connects===0&&n.dns_attempts===0);
  fixedWrite(join(process.env.HOME,'receipt.json'),result);
}catch{process.exitCode=1;}
