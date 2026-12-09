// Private synthetic worker. All browser commands use a pipe. No score or receipt is produced.
import {readFileSync, readlinkSync, writeSync} from 'node:fs';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {setTimeout as delay} from 'node:timers/promises';
import {profile, settingsDigest} from '../sitemap-series/runtime/audit.mjs';
import {prepare, sequence, takeResponse, verdict} from './fixtures.mjs';

import {observedLaunch} from './launch.mjs';

const requireLH = createRequire(new URL('../lighthouse-once/package.json', import.meta.url));
const {launch} = await import(pathToFileURL(requireLH.resolve('puppeteer-core')));
const stops = new Set(['BOUNDARY', 'PROFILE', 'BROWSER', 'SANDBOX', 'SCOPE', 'DELIVERY',
  'NAVIGATION', 'TRACE', 'MODULE', 'WORLD', 'FRAME_BINDING', 'CHROME_LAUNCH_UNCONFIRMED',
  'CHROME_SPAWN', 'CHROME_EXIT_BEFORE_READY', 'CDP_STARTUP_AFTER_SPAWN', 'CDP_VERSION',
  'SANDBOX_PROOF', 'CDP_SETUP', 'CDP_CLOSE']);
function check(value, reason) {
  if (!value) throw Error(reason);
}
function boundary() {
  const status = readFileSync('/proc/self/status', 'utf8');
  check(process.getuid() !== 0 && /^NoNewPrivs:\s+1$/m.test(status) &&
    /^CapBnd:\s+0+$/m.test(status) && readlinkSync('/proc/self/ns/net') !==
    readFileSync('/app/host-netns', 'utf8').trim(), 'BOUNDARY');
  check(process.version === 'v22.19.0' && process.arch === 'x64' &&
    requireLH('lighthouse/package.json').version === '13.6.0' &&
    settingsDigest === 'e4a216ffab10c3f9bbb8202197b5586edf92523c7ab7ef27d7b92cf7be7d8d84', 'PROFILE');
}

async function readTrace(cdp, handle) {
  const chunks = [];
  let size = 0;
  while (size <= 40 * 1024 * 1024) {
    const {data, base64Encoded, eof} = await cdp.send('IO.read', {handle, size: 65536});
    const chunk = Buffer.from(data, base64Encoded ? 'base64' : 'utf8');
    size += chunk.length;
    check(size <= 40 * 1024 * 1024 && (chunk.length || eof), 'TRACE');
    chunks.push(chunk);
    if (eof) {
      await cdp.send('IO.close', {handle});
      return JSON.parse(Buffer.concat(chunks).toString('utf8'));
    }
  }
  throw Error('TRACE');
}

async function capture(page, index, name) {
  const {spec, read, files} = prepare(index, name);
  const cdp = await page.createCDPSession();
  for (const method of ['Page.enable', 'Network.enable', 'DOM.enable', 'CSS.enable']) await cdp.send(method);
  for (const {method, params} of profile.plans) await cdp.send(method, params);
  const mobile = await page.evaluate(() => [devicePixelRatio, screen.width, screen.height, navigator.userAgent, navigator.maxTouchPoints > 0]);
  check(JSON.stringify(mobile) === JSON.stringify([profile.dpr, profile.width, profile.height, profile.ua, true]), 'PROFILE');
  const {frameTree} = await cdp.send('Page.getFrameTree');
  const frame = frameTree.frame.id;
  const seen = new Set(), delivered = new Set(), finished = new Set();
  let forbidden = false;
  cdp.on('Network.loadingFinished', e => finished.add(e.requestId));
  cdp.on('Fetch.requestPaused', async e => {
    try {
      let file;
      try {
        check(!seen.has(e.networkId), 'SCOPE');
        file = takeResponse(files, e, frame);
        seen.add(e.networkId);
      } catch {
        forbidden = true;
        await cdp.send('Fetch.failRequest', {requestId:e.requestId, errorReason:'BlockedByClient'});
        return;
      }
      await cdp.send('Fetch.fulfillRequest', {requestId:e.requestId, responseCode:200,
        responseHeaders:[{name:'Content-Type',value:file[1]}, {name:'Cache-Control',value:'no-store'}],
        body:Buffer.from(file[2]).toString('base64')});
      delivered.add(e.networkId);
    } catch { forbidden = true; }
  });
  await cdp.send('Fetch.enable', {patterns:[{urlPattern:'*', requestStage:'Request'}]});
  await cdp.send('Tracing.start', {categories:profile.categories.join(','), transferMode:'ReturnAsStream',
    options:'sampling-frequency=10000'});
  let loaded = false;
  cdp.once('Page.loadEventFired', () => { loaded = true; });
  const nav = await cdp.send('Page.navigate', {url:spec.url});
  check(nav.frameId === frame && nav.loaderId && !nav.errorText, 'NAVIGATION');
  const deadline = Date.now() + 15000;
  while (!(loaded && delivered.size === 2 && [...delivered].every(id => finished.has(id)))) {
    check(!forbidden, 'SCOPE');
    check(Date.now() < deadline, 'DELIVERY');
    await delay(25);
  }
  await delay(2000);
  check(!forbidden && files.size === 0, 'SCOPE');
  const sealed = new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(Error('TRACE')), 15000);
    cdp.once('Tracing.tracingComplete', event => { clearTimeout(timer); resolve(event); });
  });
  // Attach the timeout handler before ending the trace.
  const ending = Promise.all([sealed, cdp.send('Tracing.end')]);
  const [{stream, dataLossOccurred}] = await ending;
  check(stream && !dataLossOccurred, 'TRACE');
  const trace = await readTrace(cdp, stream);
  async function bound() {
    const {frameTree:{frame:top, childFrames}} = await cdp.send('Page.getFrameTree');
    check(top.id === frame && top.loaderId === nav.loaderId && top.url === spec.url && !childFrames?.length, 'FRAME_BINDING');
  }
  await bound();
  const {executionContextId} = await cdp.send('Page.createIsolatedWorld', {frameId:frame, worldName:'pagebench-fixture'});
  const {result, exceptionDetails} = await cdp.send('Runtime.evaluate', {contextId:executionContextId,
    expression:'({ready:document.documentElement.dataset.pbClosed==="ready",reading:'+read+'})', returnByValue:true});
  check(!exceptionDetails && result.value, 'WORLD');
  check(result.value.ready === true, 'MODULE');
  await bound();
  check(!forbidden, 'SCOPE');
  return verdict(index, name, spec, {frame, loader:nav.loaderId, trace}, result.value.reading);
}

async function physical(index, name) {
  let sandboxProof;
  try { sandboxProof = readFileSync('/app/sandbox-expression', 'utf8'); }
  catch { throw Error('SANDBOX_PROOF'); }
  const browser = await observedLaunch(launch, {executablePath:'/opt/google/chrome/chrome', pipe:true, defaultViewport:null,
    ignoreDefaultArgs:true, protocolTimeout:20000, timeout:20000, dumpio:false,
    env:{HOME:'/tmp', TMPDIR:'/tmp', LANG:'C.UTF-8', PATH:'/nonexistent'},
    args:['--headless=new', '--remote-debugging-pipe', '--no-first-run', '--no-default-browser-check',
          '--disable-background-networking', 'about:blank']});
  let stage = 'CDP_VERSION';
  let failure;
  try {
    check(await browser.version() === 'Chrome/158.0.8127.107', 'BROWSER');
    stage = 'SANDBOX_PROOF';
    const initial = (await browser.pages())[0];
    await initial.goto('chrome://sandbox/');
    check(await initial.evaluate(sandboxProof), 'SANDBOX');
    stage = 'CDP_SETUP';
    const context = await browser.createBrowserContext();
    const page = await context.newPage();
    await initial.close();
    stage = 'UNKNOWN';
    return await capture(page, index, name);
  } catch (err) {
    failure = Error(stops.has(err.message) ? err.message : stage);
    throw failure;
  } finally {
    try { await browser.close(); }
    catch { if (!failure) throw Error('CDP_CLOSE'); }
  }
}

export async function run() {
  try { boundary(); }
  catch (err) {
    const reason = err.message === 'PROFILE' ? 'PROFILE' : 'BOUNDARY';
    writeSync(1, 'SYNTHETIC STOP ' + reason + '\n');
    process.exitCode = 1;
    return;
  }
  for (const [index, name] of sequence) {
    const label = 'SYNTHETIC_' + index + ' ' + name;
    writeSync(1, label + ' START\n');
    let result;
    try { result = await physical(index, name); }
    catch (err) { result = stops.has(err.message) ? err.message : 'UNKNOWN'; }
    writeSync(1, label + (result === 'PASS' ? ' PASS' : ' STOP ' + result) + '\n');
    if (result !== 'PASS') { process.exitCode = 1; break; }
  }
}
