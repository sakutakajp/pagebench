// Fixed, no-network closed control; the live transport cannot select this fixture origin.
import {pathToFileURL} from 'node:url';
import {profile} from '../single-page-audit/audit.mjs';
import {projectHeaders} from './headers.mjs';
const base='http://127.0.0.1:47500', document=base+'/fixture';
const routes=new Map([['/fixture',['Document']],['/fixture.css',['Stylesheet']],['/fixture.js',['Script']],
  ['/font-a.ttf',['Font']],['/closed-prefetch.txt',['Fetch','Other','Prefetch']]]);
const expect=v=>{if(!v)throw Error('HEADER_COVERAGE')};
export function proof(ops){
  expect(Array.isArray(ops)&&ops.length===5);const seen=new Set();let marked=0;
  for(const op of ops){
    const path=new URL(op.url).pathname;
    expect(op.method==='GET'&&op.url===base+path&&routes.get(path)?.includes(op.type)&&!seen.has(path));
    seen.add(path);
    const h=projectHeaders(op,profile.ua,document,ref=>expect(ref===base+'/fixture.css'));
    expect(h['user-agent']===profile.ua&&h['accept-encoding']==='identity'&&typeof h.accept==='string'&&h.accept.length>0);
    const prefetch=h['sec-purpose']==='prefetch'||h.purpose==='prefetch';
    expect(prefetch===(path==='/closed-prefetch.txt'));marked+=Number(prefetch);
  }
  expect(marked===1);return {pairs:seen.size,marked};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  try{let input='';for await(const c of process.stdin){input+=c;expect(input.length<=131072)}
    console.log(JSON.stringify(proof(JSON.parse(input))));
  }catch(e){console.log(['HEADER_DUPLICATE','HEADER_PURPOSE','HEADER_SHAPE','HEADER_SYNTAX','HEADER_AUTHORITY','CREDENTIAL','REFERER','ORIGIN','UA'].includes(e.message)?e.message:'HEADER_COVERAGE');process.exitCode=1}
}
