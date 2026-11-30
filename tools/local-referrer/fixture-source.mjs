// Test-only controller peer. No external transport import is constructed or invoked.
import {createInterface} from 'node:readline';
import {serve} from './broker.mjs';
const fixture=new Map([
  ['/ja/',['text/html','<main id="home-content"><h1 id="home-title">Model</h1></main>']],
  ['/_nuxt/demo.css',['text/css','h1 { font-family: demo }']],
  ['/_nuxt/demo.js',['text/javascript','void 0']],
  ['/_nuxt/font.woff2',['font/woff2','wOF2-modeled']],
  ['/_nuxt/lazy.js',['text/javascript','void 0']]
]);
process.stdout.write(JSON.stringify({ready:true})+'\0');
await serve(createInterface({input:process.stdin}),o=>process.stdout.write(JSON.stringify(o)+'\0'),{close:async()=>{}},
  async(op,signal,charge)=>{
    if(signal.aborted)throw Error('CANCELLED');
    const [mime,body]=fixture.get(new URL(op.url).pathname),b=Buffer.from(body);charge(b.length);
    return {responseCode:200,mime,bytes:b.length,responseHeaders:[{name:'Content-Type',value:mime}],body:b.toString('base64')};
  },'OTHER_FETCH'); // Same witness as the modeled admitted staging entry.
