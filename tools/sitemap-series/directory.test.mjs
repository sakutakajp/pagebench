// Optional DOM adapter runs the exact native expression with modeled geometry and no resource loader.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createRequire} from 'node:module'
import test from 'node:test'
import {directoryProof} from './directory.mjs'
import {selectPage} from './target.mjs'
const network=[['IPアドレス確認 IPv4','network/my-ipv4','2025/08/27'],['IPアドレス確認 IPv6','network/my-ipv6','2025/08/27']]
const text=[['ひらがな・カタカナ変換ツール','text/hiragana-katakana','2025/09/08'],['ローマ字変換ツール','text/latin-alphabet','2025/09/08']]
const math=[
 ["10進数変換ツール","math/decimal","2025/09/06","radix"],
 ["パーセント計算ツール","math/percentage-calculator","2025/09/08","percent"],
 ["2進数変換ツール","math/binary","2025/09/06","radix"],
 ["割引計算ツール","math/discount-calculator","2025/09/08","percent"],
 ["12進数変換ツール","math/duodecimal","2025/09/06","radix"],
 ["16進数変換ツール","math/hexadecimal","2025/09/06","radix"],
 ["8進数変換ツール","math/octal","2025/09/06","radix"],
 ["60進数変換ツール","math/sexagesimal","2025/09/06","radix"]
]
const font=[
  ["明朝体変換ツール【フォント解説つき】","font/serif","2022/11/12"],
  ["かわいい筆記体変換ツール","font/cursive-kawaii","2022/11/10"],
  ["筆記体変換ツール","font/cursive","2022/11/10"],
  ["チョーク風フォントで黒板文字入れツール","font/font-blackboard","2024/07/20"],
  ["筆文字フォント変換ツール","font/font-brush","2025/08/25"],
  ["ゲーム風フォント変換ツール","font/font-game","2024/07/20"],
  ["英語手書き風フォント変換ツール","font/font-handwritten-english","2024/07/20"],
  ["手書き風フォント変換ツール","font/font-handwritten","2024/07/20"],
  ["血文字風フォント変換ツール","font/font-horror","2024/07/20"],
  ["丸文字フォント変換ツール","font/font-maru-moji","2025/08/25"],
  ["ネオンサイン風フォント変換ツール","font/font-neon-sign","2024/07/20"],
  ["コピペできる筆記体フォント変換 𝓕𝓸𝓷𝓽 𝓣𝓸𝓸𝓵","font/font-unicode-cursive","2025/03/14"],
  ["コピペできるフォント変換🆃🅾🅾🅻","font/font-unicode","2023/03/05"],
  ["硬筆・ボールペン字お手本ツール","font/hard-pen","2025/08/22"],
  ["書道・筆ペンお手本ツール","font/japanese-calligraphy","2025/08/21"],
  ["ゴシック体変換ツール","font/sans-serif","2022/11/12"]
]
const cases=[
 [8,'フォント','FONT_DIRECTORY_CARDS','font',font],
 [8,'フォント','FONT_DIRECTORY_CARDS','font',[font[0],font[2],font[1],...font.slice(3).reverse()],'reversed'],
 [48,'画像編集','IMAGE_EDITOR_TEXT_CARD','image-text',[['画像文字入れツール','image-editor/text','2025/03/20']]],
 [163,'数学','MATH_RADIX_DIRECTORY_CARDS','radix',math],
 [163,'数学','MATH_RADIX_DIRECTORY_CARDS','radix',[...math.slice(0,2),...math.slice(2).reverse()],'reversed'],
 [176,'ネットワーク','NETWORK_IP_CARDS','network',network],
 [176,'ネットワーク','NETWORK_IP_CARDS','network',[...network].reverse(),'reversed'],
 [201,'テキスト処理','TEXT_CONVERSION_CARDS','text-convert',text],
 [201,'テキスト処理','TEXT_CONVERSION_CARDS','text-convert',[...text].reverse(),'reversed'],
 [193,'セキュリティ','SECURITY_PASSWORD_CARD','password',[['ランダムパスワード生成ツール','security/password-generator','2024/08/24']]],
 [207,'Unicode','UNICODE_CONVERTER_CARDS','text-convert',[['文字化け変換ツール','unicode/garbled-text','2025/08/26'],['Unicode変換ツール','unicode/unicode-converter','2025/08/30']]]
]
for(const [index,heading,label,art,cards,order] of cases){
 const page=selectPage(index), src='/illustrations/tools/'+art+'.svg', url=new URL(src,page.url).href
 const rows=cards.map(([title,path,date,asset=art])=>[title,'/ja/'+path+'/',date,'/illustrations/tools/'+asset+'.svg'])
 const markupFor=rows=>'<main id="main-content"><h1>'+heading+'</h1>'+rows.map(([title,href,date,image])=>
   '<article><a aria-label="'+title+'" href="'+href+'"><img loading="lazy" src="'+image+'"></a><h3><a href="'+href+'">'+title+'</a></h3><time datetime="'+date+'">'+date+'</time></article>').join('')+'</main>'
 const markup=markupFor(rows)
 const input={operations:[{type:'Image',method:'GET',bytes:32,url,mime:'image/svg+xml',network:'i'}],
   log:[{method:'Network.responseReceived',params:{requestId:'i',type:'Image',response:{status:200,url,mimeType:'image/svg+xml'}}}],
   brokerDeliveries:[{id:'i',reply:true,ack:true,response:true,terminal:true,disposed:true}]}
 const verify=(html,live=rows,data=input)=>directoryProof(page,Buffer.from(html),live,data)
 test('delivered directory and image '+index,()=>{
   assert.equal(verify(markup),label)
   if(index===8){
     const edit=(i,newRow)=>rows.map((r,n)=>n===i?newRow:r)
     for(const wrong of [rows.slice(0,-1),edit(5,rows[4]),edit(1,[...rows[1].slice(0,2),'2000/01/01',rows[1][3]]),
       [rows[1],rows[0],...rows.slice(2)], [rows[0],rows[3],rows[2],rows[1],...rows.slice(4)]])
       assert.throws(()=>verify(markupFor(wrong),wrong),/RENDER_WITNESS/)
     assert.throws(()=>verify(markup,[...rows.slice(0,3),...rows.slice(3).reverse()]),/RENDER_WITNESS/)
   }
   if(index===163){
     // Rebuild both the delivered HTML and the live tuple list for each wrong rendering.
     const changed=(i,patch)=>rows.map((r,n)=>n===i?patch:r)
     for(const wrong of [rows.slice(0,-1), changed(7,rows[2]), changed(2,[...rows[2].slice(0,3),rows[1][3]]),
       changed(2,[rows[2][0],rows[2][1],'2025/09/08',rows[2][3]]),
       changed(2,['wrong',...rows[2].slice(1)]),changed(2,[rows[2][0],'/ja/math/',...rows[2].slice(2)]),
       [rows[1],rows[0],...rows.slice(2)], [rows[0],rows[2],rows[1],...rows.slice(3)]])
       assert.throws(()=>verify(markupFor(wrong),wrong),/RENDER_WITNESS/)
     assert.throws(()=>verify(markup,[...rows.slice(0,2),...rows.slice(2).reverse()]),/RENDER_WITNESS/)
   }
   if(index===176 || index===201){
     assert.throws(()=>verify(markup,[rows[1],rows[0]]),/RENDER_WITNESS/)
     const duplicate=markup.replaceAll(rows[1][0],rows[0][0]).replaceAll(rows[1][1],rows[0][1])
     assert.throws(()=>verify(duplicate,[rows[0],rows[0]]),/RENDER_WITNESS/)
   }
   for(const invalid of [markup.replace('article>','article hidden>'),markup.replace('<h3>','<h2>'),
     markup.replace('datetime=','wrong='),markup.replace('loading="lazy"',''),markup.replace(rows[0][1],'/'),
     markup.replace('id="main-content"',''),markup.replace('</main>','<article></article></main>')])
     assert.throws(()=>verify(invalid),/RENDER_WITNESS/)
   for(const live of [null,[],[[]],rows.concat(rows)])assert.throws(()=>verify(markup,live),/RENDER_WITNESS/)
   for(const edit of [p=>p.log[0].params.response.status=404,p=>p.log[0].params.response.url=page.url,
     p=>p.operations[0].mime='image/png',p=>p.operations[0].method='POST',p=>p.brokerDeliveries[0].ack=false,
     p=>p.brokerDeliveries[0].terminal=false,p=>p.operations.push(p.operations[0])]){
     const p=structuredClone(input);edit(p);assert.throws(()=>verify(markup,rows,p),/RENDER_WITNESS/)
   }
 })
 if(process.argv[2])test('isolated-world expression '+index,()=>{
   const {JSDOM}=createRequire(import.meta.url)(process.argv[2])
   const script=readFileSync(new URL('witness.mjs',import.meta.url),'utf8').split('export function readExistingHeading()')[1]
   for(const fault of ['none','missing','hidden','inert','covered','offscreen','zero-size','broken','wrong-image','wrong-title','wrong-link','wrong-order']){
     const original=process.argv[3]?readFileSync(process.argv[3]+'/'+index+(order?'-'+order:'')+'.html','utf8'):markup
     const dom=new JSDOM(original,
       {url:page.url,runScripts:'outside-only',pretendToBeVisual:true})
     try{
       const w=dom.window,d=w.document,card=d.querySelector('article'),a=card.querySelector('h3 a'),img=card.querySelector('img')
       const imageBox={left:10,top:10,right:50,bottom:50,width:40,height:40}
       const titleBox={...imageBox,top:60,bottom:80,height:20}
       Object.defineProperty(w.HTMLElement.prototype,'innerText',{get(){return this.textContent}})
       Object.defineProperty(d,'fonts',{value:Object.assign(new Set(),{status:'loaded'})})
       w.HTMLElement.prototype.checkVisibility=function(){return !this.closest('[hidden]')}
       w.HTMLElement.prototype.getBoundingClientRect=()=>imageBox
       w.HTMLElement.prototype.getClientRects=()=>[imageBox]
       w.Range.prototype.getClientRects=()=>[fault==='offscreen'?{...titleBox,bottom:10000}:titleBox]
       d.elementFromPoint=(x,y)=>fault==='covered'?d.body:y>50?a:img
       Object.defineProperties(img,{complete:{value:fault!=='broken'},naturalWidth:{value:fault==='zero-size'?0:1200},
         naturalHeight:{value:500},currentSrc:{value:fault==='wrong-image'?page.url:url}})
       if(fault==='hidden')a.hidden=true
       if(fault==='inert')card.setAttribute('inert','')
       if(fault==='missing')card.remove()
       if(fault==='wrong-title')a.textContent='incorrect'
       if(fault==='wrong-link')a.setAttribute('href','/')
       if(fault==='wrong-order')card.parentElement.prepend(card.cloneNode(true))
       const result=w.eval('(function()'+script+')()')
       const accept=()=>{assert.equal(result.state,'READ');return verify(original,result.directory)}
       if(fault==='none')assert.equal(accept(),label);else assert.throws(accept)
     }finally{dom.window.close()}
   }
 })
}
