// Inspect only after independent joined() has validated original starts, responses, ACKs and terminals.
import {createHash} from 'node:crypto';
const origin='https://staging.hirameki.dev';
const stage=[
 ['NotoSerifJP_一期一会.woff',1976,'650443674a0921f23baf40f243b502bd8d13ccccdfb36d3ee13f4a641d3d270d','NotoSerifJP-Regular',4],
 ['NotoSansJP_晴耕雨読.woff',2152,'5d0c1104dbe8b63d7a0bb29be22ea1fc51f04d19034b6250a5d476735fcc6f8d','NotoSansJP-Regular',4],
 ['Damion-Regular.ttf',44864,'3bc99d622fe2f7ce03cbaa572ea023c37fa305070e9d0479bd9147116e7e8a96','Damion',5],
].map(([name,...rest])=>[origin+'/font/'+encodeURIComponent(name),...rest]);
const closed=[[origin+'/_nuxt/burst.woff2',258624,'a75044e4dab293c1ac7f8eba9f20df03f183f41b9319054f43b955959981632a','DejaVuSans',3]];
const check=x=>{if(!x)throw Error('FONT_ROLE')};
function usage(rows,name,custom,min,max,allowSpaces=false){
 check(Array.isArray(rows)&&rows.length>=1&&rows.length<=16);
 let used=0,spaces=0;
 for(const f of rows){
  check(Number.isInteger(f?.glyphCount)&&f.glyphCount>=0&&f.glyphCount<=64);
  if(!f.glyphCount)continue;
  check(f.isCustomFont===custom);
  if(f.postScriptName===name)used+=f.glyphCount;
  else {check(allowSpaces&&f.postScriptName==='DejaVuSans');spaces+=f.glyphCount;}
 }
 check(used>=min&&used<=max&&spaces<=2);
}
export function fontProof(input){
 const p=input.fontProof;check(typeof p?.fixture==='boolean');
 usage(p.heading,'NotoSansJP-Regular',false,16,18,true);
 const expected=p.fixture?closed:stage;
 check(Array.isArray(p.samples)&&p.samples.length===expected.length);
 for(const [i,[url,bytes,sha,ps,max]] of expected.entries()){
  const s=p.samples[i],matches=input.operations.filter(o=>o.url===url&&o.type==='Font');
  check(matches.length===1&&matches[0].method==='GET'&&matches[0].pauseType==='Font'&&
    matches[0].network===s.network&&matches[0].bytes===bytes);
  const d=input.brokerDeliveries.filter(x=>x.id===s.network);
  check(d.length===1&&['reply','ack','response','terminal','disposed'].every(k=>d[0][k]===true));
  check(typeof s.body==='string'&&s.body.length===4*Math.ceil(bytes/3));
  const body=Buffer.from(s.body,'base64');
  check(body.length===bytes&&body.toString('base64')===s.body&&createHash('sha256').update(body).digest('hex')===sha);
  usage(s.fonts,ps,true,max,max);
 }
 return p.fixture?'FIXTURE_VERIFIED':'STAGE_VERIFIED';
}
