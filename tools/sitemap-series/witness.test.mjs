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

import {htmlProof,renderProof} from './html.mjs'
import {selectPage} from './target.mjs'
test('password tool requires both original placeholder and the route-specific mounted proof',()=>{
 const page=selectPage(194), title='ランダムパスワード生成ツール'
 const original='<html lang="ja"><body><main id="main-content"><h1>'+title+'</h1><div class="prose"><div><div><p id="p-generator-result" aria-label="生成されたパスワード">生成待ちです。</p></div><button disabled>コピー</button></div></div></main></body></html>'
 const read=s=>htmlProof(page,Buffer.from(s))
 for (const wrong of [original.replace('生成待ちです。','abcdeABCDE'),original.replace('disabled',''),original.replace('コピー','生成'),
    original.replace('class="prose"',''),original.replace('main-content','other'),original.replace('p-generator-result','other'),
    original.replace('<p id','<p hidden id'),original.replace('</p>','</p><p id="p-generator-result">生成待ちです。</p>')])
   assert.throws(()=>read(wrong),/RENDER_WITNESS/)
 const h=read(original), dom={state:'READ',fontsSettled:true,documentURL:page.url,lang:'ja',text:title,tool:'PASSWORD_INITIAL_GENERATED'}
 const fonts=[{glyphCount:1,isCustomFont:false,postScriptName:'Fixture'}]
 assert.equal(renderProof(page,h,dom,fonts).tool,'PASSWORD_INITIAL_GENERATED')
 for(const tool of [undefined,'','IMAGE_EDITOR_TEXT_CARD'])assert.throws(()=>renderProof(page,h,{...dom,tool},fonts),/RENDER_WITNESS/)
})
