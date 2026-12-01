import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {fontProof} from './font-audit.mjs';
const font=readFileSync(new URL('../font-ab-closed/assets/font.woff2',import.meta.url));
const model={
 fontProof:{fixture:true,heading:[{isCustomFont:false,glyphCount:16,postScriptName:'NotoSansJP-Regular'}],
  samples:[{network:'font',body:font.toString('base64'),fonts:[{isCustomFont:true,glyphCount:3,postScriptName:'DejaVuSans'}]}]},
 operations:[{type:'Font',pauseType:'Font',method:'GET',url:'https://staging.hirameki.dev/_nuxt/burst.woff2',bytes:font.length,network:'font'}],
 brokerDeliveries:[{id:'font',ack:true,response:true,terminal:true,reply:true,disposed:true}]};
test('original fixture bytes and both independently linked roles',()=>assert.equal(fontProof(model),'FIXTURE_VERIFIED'));
for(const [label,mutate] of Object.entries({
 fallback:p=>p.fontProof.samples[0].fonts[0].isCustomFont=false,wrongPS:p=>p.fontProof.samples[0].fonts[0].postScriptName='Other',
 partial:p=>p.fontProof.samples[0].fonts[0].glyphCount=2,wrongSystem:p=>p.fontProof.heading[0].postScriptName='DejaVuSans',
 stale:p=>p.operations[0].network='unrelated',missing:p=>p.operations=[],duplicate:p=>p.operations.push(p.operations[0]),
 late:p=>p.brokerDeliveries[0].terminal=false,bytes:p=>p.fontProof.samples[0].body='eA==',
 fixtureAsStage:p=>p.fontProof.fixture=false})){
 test(label,()=>{const p=structuredClone(model);mutate(p);assert.throws(()=>fontProof(p),/FONT_ROLE/);});
}
