// Offline fixture runner. Supply an installed jsdom module. No resource loader or page JS.
import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {createRequire} from 'node:module'
import {selectPage} from './target.mjs'
import {verifyPresentation} from './presentation.mjs'
const {JSDOM} = createRequire(import.meta.url)(process.argv[2])
// Use exactly the expression assembled by native/cold.py for the owned isolated world.
const body = readFileSync(new URL('witness.mjs',import.meta.url),'utf8').split('export function readExistingHeading()')[1]
const expression = '(function()' + body + ')()'
const cases = [
  [166,'割引計算ツール','から 0％ 割引きした数字は','1000','DISCOUNT_1000_AT_0'],
  [170,'パーセント計算ツール','の 0％ は','0','PERCENTAGE_1000_AT_0'],
]
let checked=0
for (const [index,heading,relation,value,label] of cases) {
  const page=selectPage(index), discount=index===166
  const result = '<strong>結果：</strong>1000'+relation+' <strong>'+value+'</strong> です。'
  const extra = '<label for="discount-percent">割引率（0〜100％・小数可）</label><input id="discount-percent" type="text" aria-invalid="false" value="0">'
  const controls = '<button>0％</button>'+(discount?extra:'')+'<label>計算したい数字を入力してください。</label><input '+(discount?'id="discount-amount"':'')+' value="1000"><input type="range" min="0" max="10000" value="1000">'
  function html(resultHTML) {
    return '<!doctype html><html lang="ja"><body><h1>'+heading+'</h1><div class="prose"><div>'+controls+
      '<div '+(discount?'role="status"':'')+'><p>'+resultHTML+'</p></div></div></div></body></html>'
  }
  const placeholder = discount?'有効な数値を入力すると結果が表示されます。':result.replace('<strong>0</strong>','<strong></strong>')
  const ssr=Buffer.from(html(placeholder))
  const fixture=html(result)
  const variants=[
    [fixture,true],[html(placeholder),false],[html(''),false],[html(result.replace('<strong>'+value+'</strong>','<strong>NaN</strong>')),false],
    [html(result.replace('<strong>'+value+'</strong>','<strong>'+(discount?'0':'1000')+'</strong>')),false],
    [html(result.replace(relation,discount?cases[1][2]:cases[0][2])),false],
    [fixture.replace('value="1000"','value=""'),false],[fixture.replace('<button>0％','<button>10％'),false],
    [fixture.replace('max="10000"','max="100"'),false],[fixture.replace('<strong>'+value,'<strong hidden>'+value),false],
    [fixture.replace('<button>','<button disabled>'),false],[fixture.replace('<h1>','<h1 hidden>'),false],
    [fixture.replace(heading,'別のページ'),false],[html(result+'<strong>0</strong>'),false],
    [fixture.replace('<button>','<button>0％</button><button>'),false],
    [fixture.replace('<p>','<p>'+result+'</p><p>'),false],
    [fixture.replace('type="range"','hidden type="range"'),false],
  ]
  if(discount) variants.push([fixture.replace('aria-invalid="false"','aria-invalid="true"'),false],
    [fixture.replace('role="status"','role="alert"'),false],[fixture.replace('id="discount-amount"','id="wrong"'),false])
  for (const [markup,valid] of variants) {
    const dom=new JSDOM(markup,{url:page.url,runScripts:'outside-only',pretendToBeVisual:true})
    try {
      const {HTMLElement,document}=dom.window
      // jsdom has selectors and form semantics but no layout, glyph rendering or font set.
      Object.defineProperty(HTMLElement.prototype,'innerText',{get(){return this.textContent}})
      HTMLElement.prototype.checkVisibility=function(){return !this.closest('[hidden]')}
      HTMLElement.prototype.getBoundingClientRect=()=>({width:20,height:12})
      Object.defineProperty(document,'fonts',{value:Object.assign(new Set(),{status:'loaded'})})
      const observed=dom.window.eval(expression)
      const proof=()=>verifyPresentation({
        log:[{method:'Network.requestWillBeSent',params:{requestId:'fixture',type:'Document',request:{url:page.url,method:'GET',headers:{}}}}],
        operations:[{type:'Document',url:page.url,method:'GET',mime:'text/html',network:'fixture',bytes:ssr.length}],
        originalHTML:ssr.toString('base64'),existingDocument:observed,headingGlyphs:[{glyphCount:8,isCustomFont:false,postScriptName:'Fixture'}],
        brokerDeliveries:[{id:'fixture',documentBodyDigest:createHash('sha256').update(ssr).digest('hex'),reply:true,ack:true,response:true,terminal:true,disposed:true}],
      },page)
      if(valid)assert.equal(proof().calculator,label)
      else assert.throws(proof,/RENDER_WITNESS/)
      checked++
    } finally {dom.window.close()}
  }
}
console.log(checked+' offline DOM fixtures passed (layout modeled)')
