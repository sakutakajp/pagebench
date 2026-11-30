// Closed fixture only. All Node requests use one ephemeral loopback server.
import http from 'node:http';
import {AsyncLocalStorage} from 'node:async_hooks';
import {createHash} from 'node:crypto';
import * as cfg from '../font-ab-closed/config.mjs';
import {GuardedB} from '../font-ab-closed/gateway.mjs';

async function readFixture(port, signal) {
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw Error('FIXTURE_PORT');
  return new Promise((resolve, reject) => {
    const request = http.request({
      host: '127.0.0.1', port, method: 'GET', path: cfg.FONT,
      headers: {Host: '127.0.0.1:47500'}, agent: false, signal,
    }, response => {
      const chunks = [];
      let count = 0;
      const h = response.headers;
      response.on('error', reject);
      if (response.statusCode !== 200 || h['content-type'] !== 'font/woff2' ||
          h['content-length'] !== String(cfg.FONT_BYTES) || h['cache-control'] !== 'no-store' ||
          h['content-encoding'] || h.location || h['set-cookie']) {
        request.destroy(Error('FIXTURE_RESPONSE')); return;
      }
      response.on('data', bytes => {
        count += bytes.length;
        if (count > cfg.FONT_BYTES) { request.destroy(Error('SIZE')); return; }
        chunks.push(bytes);
      });
      response.on('end', () => {
        const bytes = Buffer.concat(chunks);
        if (!response.complete || count !== cfg.FONT_BYTES ||
            createHash('sha256').update(bytes).digest('hex') !== cfg.FONT_HASH) {
          reject(Error('INCOMPLETE')); return;
        }
        resolve(bytes);
      });
    });
    const timer = setTimeout(() => request.destroy(Error('DEADLINE')), 3000);
    request.on('close', () => clearTimeout(timer));
    request.on('error', reject);
    request.end();
  });
}

// request() preserves all original fixture checks. Only the final command for
// that same accepted font is substituted, after the owner/duplicate checks.
export function fontGateway(port = null) {
  const current = new AsyncLocalStorage();
  return class extends GuardedB {
    #cancel = new AbortController();
    fulfillAcks = 0;
    fontFinish = 0;
    nativeFontAcks = 0;
    fontFailure = false;
    #network = null;
    async receive(raw) {
      if (this.#network && typeof raw==='string' && raw.length<=1048576) {
        let m;
        try {m=JSON.parse(raw);} catch {}
        if(m?.sessionId===this.primary && m.params?.requestId===this.#network) {
          if(m.method==='Network.loadingFinished')this.fontFinish++;
          if(m.method==='Network.loadingFailed')this.fontFailure=true;
        }
      }
      return super.receive(raw);
    }
    request(event, session) {
      return current.run({event, session}, () => super.request(event, session));
    }
    async call(method, params, session) {
      const context = current.getStore();
      if (method !== 'Fetch.continueRequest' || context?.event.resourceType !== 'Font') {
        return super.call(method, params, session);
      }
      const {event} = context;
      if (session !== this.primary || session !== context.session || !this.primary ||
          params.requestId !== event.requestId || event.request.url !== cfg.FONT ||
          event.request.method !== 'GET' || this.stopping || this.#cancel.signal.aborted) {
        this.fail('FIXTURE_STOP'); throw Error('UNCERTAIN');
      }
      try {
        if(this.#network!==null)throw Error('MULTIPLE_FIXTURE_FONTS');
        this.#network=event.networkId;
        if (port === null) {
          const ack = await super.call(method,params,session);
          this.nativeFontAcks++;
          return ack;
        }
        const bytes = await readFixture(port, this.#cancel.signal);
        if (this.stopping || this.#cancel.signal.aborted) throw Error('STOPPED');
        const answer = await super.call('Fetch.fulfillRequest', {
          requestId: event.requestId, responseCode: 200,
          responseHeaders: [{name:'Content-Type',value:'font/woff2'},
            {name:'Content-Length',value:String(bytes.length)},{name:'Cache-Control',value:'no-store'}],
          body: bytes.toString('base64')
        }, session);
        this.fulfillAcks++;
        return answer;
      } catch {
        this.fail('FIXTURE_RESPONSE'); throw Error('FONT_READ_FAILED');
      }
    }
    fail(code) { this.#cancel.abort(); return super.fail(code); }
    beginCleanup() { this.#cancel.abort(); return super.beginCleanup(); }
  };
}
