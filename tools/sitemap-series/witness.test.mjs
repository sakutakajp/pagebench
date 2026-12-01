import assert from 'node:assert/strict'
import {readExistingHeading} from './witness.mjs'
import test from 'node:test'
test('reads only existing bounded heading text; synthetic DOM',()=>{
 const h={isConnected:true,innerText:' Free online tools.\nIn your language. ',getBoundingClientRect:()=>({width:20,height:30}),checkVisibility:()=>true}
 globalThis.document={fonts:Object.assign(new Set(),{status:'loaded'}),visibilityState:'visible',documentElement:{lang:'en'},URL:'https://example.invalid/',querySelectorAll:()=>[h]}
 assert.deepEqual(readExistingHeading(),{state:'READ',fontsSettled:true,text:'Free online tools. In your language.',lang:'en',documentURL:'https://example.invalid/'})
 document.fonts.status='loading';assert.equal(readExistingHeading().state,'FONT_STATE');document.fonts.status='loaded'
 document.fonts.add({status:'error'});assert.equal(readExistingHeading().state,'FONT_STATE');document.fonts.clear()
 document.querySelectorAll=()=>[h,h]; assert.equal(readExistingHeading().state,'COUNT')
 document.querySelectorAll=()=>[h]; h.checkVisibility=()=>false; assert.equal(readExistingHeading().state,'INVISIBLE')
 h.checkVisibility=()=>true;h.innerText='x'.repeat(257);assert.equal(readExistingHeading().state,'TEXT_BOUND')
 delete globalThis.document
})
