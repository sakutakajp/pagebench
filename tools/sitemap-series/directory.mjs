// Frozen 195 renderer, with the ordered contents of each directory at f58beef.
import parse5 from '../quoted-source/vendor/parse5/lib/index.js';
// Published recommended cards at f58beef. The sort key is updated; the visible date is createDate.
const directories = {
  8: {label:'FONT_DIRECTORY_CARDS', image:'/illustrations/tools/font.svg', byUpdated:true,
    cards:[
      ["明朝体変換ツール【フォント解説つき】","/ja/font/serif/","2022/11/12","/illustrations/tools/font.svg","2025/12/28"],
      ["かわいい筆記体変換ツール","/ja/font/cursive-kawaii/","2022/11/10","/illustrations/tools/font.svg","2025/10/17"],
      ["筆記体変換ツール","/ja/font/cursive/","2022/11/10","/illustrations/tools/font.svg","2025/10/17"],
      ["チョーク風フォントで黒板文字入れツール","/ja/font/font-blackboard/","2024/07/20","/illustrations/tools/font.svg","2025/10/16"],
      ["筆文字フォント変換ツール","/ja/font/font-brush/","2025/08/25","/illustrations/tools/font.svg","2025/10/16"],
      ["ゲーム風フォント変換ツール","/ja/font/font-game/","2024/07/20","/illustrations/tools/font.svg","2025/10/16"],
      ["英語手書き風フォント変換ツール","/ja/font/font-handwritten-english/","2024/07/20","/illustrations/tools/font.svg","2025/10/16"],
      ["手書き風フォント変換ツール","/ja/font/font-handwritten/","2024/07/20","/illustrations/tools/font.svg","2025/10/16"],
      ["血文字風フォント変換ツール","/ja/font/font-horror/","2024/07/20","/illustrations/tools/font.svg","2025/10/16"],
      ["丸文字フォント変換ツール","/ja/font/font-maru-moji/","2025/08/25","/illustrations/tools/font.svg","2025/10/16"],
      ["ネオンサイン風フォント変換ツール","/ja/font/font-neon-sign/","2024/07/20","/illustrations/tools/font.svg","2025/10/16"],
      ["コピペできる筆記体フォント変換 𝓕𝓸𝓷𝓽 𝓣𝓸𝓸𝓵","/ja/font/font-unicode-cursive/","2025/03/14","/illustrations/tools/font.svg","2025/10/16"],
      ["コピペできるフォント変換🆃🅾🅾🅻","/ja/font/font-unicode/","2023/03/05","/illustrations/tools/font.svg","2025/10/16"],
      ["硬筆・ボールペン字お手本ツール","/ja/font/hard-pen/","2025/08/22","/illustrations/tools/font.svg","2025/10/16"],
      ["書道・筆ペンお手本ツール","/ja/font/japanese-calligraphy/","2025/08/21","/illustrations/tools/font.svg","2025/10/16"],
      ["ゴシック体変換ツール","/ja/font/sans-serif/","2022/11/12","/illustrations/tools/font.svg","2025/10/16"]
    ]},
  48: {label:'IMAGE_EDITOR_TEXT_CARD', image:'/illustrations/tools/image-text.svg',
    cards:[['画像文字入れツール','/ja/image-editor/text/','2025/03/20']]},
  // The source sorts by updated (last column) but displays createDate (third column).
  163: {label:'MATH_RADIX_DIRECTORY_CARDS', image:'/illustrations/tools/radix.svg', byUpdated:true,
    cards:[
      ["10進数変換ツール","/ja/math/decimal/","2025/09/06","/illustrations/tools/radix.svg","2026/10/13"],
      ["パーセント計算ツール","/ja/math/percentage-calculator/","2025/09/08","/illustrations/tools/percent.svg","2025/09/08"],
      ["2進数変換ツール","/ja/math/binary/","2025/09/06","/illustrations/tools/radix.svg","2025/09/06"],
      ["割引計算ツール","/ja/math/discount-calculator/","2025/09/08","/illustrations/tools/percent.svg","2025/09/06"],
      ["12進数変換ツール","/ja/math/duodecimal/","2025/09/06","/illustrations/tools/radix.svg","2025/09/06"],
      ["16進数変換ツール","/ja/math/hexadecimal/","2025/09/06","/illustrations/tools/radix.svg","2025/09/06"],
      ["8進数変換ツール","/ja/math/octal/","2025/09/06","/illustrations/tools/radix.svg","2025/09/06"],
      ["60進数変換ツール","/ja/math/sexagesimal/","2025/09/06","/illustrations/tools/radix.svg","2025/09/06"]
    ]},
  176: {label:'NETWORK_IP_CARDS', image:'/illustrations/tools/network.svg', tiedPair:true,
    cards:[['IPアドレス確認 IPv4','/ja/network/my-ipv4/','2025/08/27'],
           ['IPアドレス確認 IPv6','/ja/network/my-ipv6/','2025/08/27']]},
  201: {label:'TEXT_CONVERSION_CARDS', image:'/illustrations/tools/text-convert.svg', tiedPair:true,
    cards:[['ひらがな・カタカナ変換ツール','/ja/text/hiragana-katakana/','2025/09/08'],
           ['ローマ字変換ツール','/ja/text/latin-alphabet/','2025/09/08']]},
  193: {label:'SECURITY_PASSWORD_CARD', image:'/illustrations/tools/password.svg',
    cards:[['ランダムパスワード生成ツール','/ja/security/password-generator/','2024/08/24']]},
  207: {label:'UNICODE_CONVERTER_CARDS', image:'/illustrations/tools/text-convert.svg',
    cards:[['文字化け変換ツール','/ja/unicode/garbled-text/','2025/08/26'],
           ['Unicode変換ツール','/ja/unicode/unicode-converter/','2025/08/30']]},
};
const requireCard = value => { if (!value) throw Error('RENDER_WITNESS'); };
const attr = (n,k) => n?.attrs?.find(a=>a.name===k)?.value;
const text = n => n.nodeName==='#text' ? n.value : (n.childNodes || []).map(text).join('');
function nodes(n,tag) {
  if (['script','style','template','noscript'].includes(n.tagName) ||
      attr(n,'hidden')!==undefined || attr(n,'inert')!==undefined) return [];
  return [...(n.tagName===tag?[n]:[]), ...(n.childNodes || []).flatMap(c=>nodes(c,tag))];
}
function one(n,tag) {
  const matches=nodes(n,tag);
  requireCard(matches.length===1);
  return matches[0];
}
// htmlProof has already bounded the document, its node count and depth.
export function directoryProof(page, bytes, live, input) {
  const spec=directories[page.index];
  if (!spec) { requireCard(live===undefined); return; }
  const main=one(parse5.parse(bytes.toString('utf8')),'main');
  requireCard(attr(main,'id')==='main-content');
  const rows=nodes(main,'article');
  requireCard(rows.length===spec.cards.length && Array.isArray(live) && live.length===rows.length);
  let cards=spec.cards;
  if (spec.tiedPair) {
    requireCard(cards.length===2);
    const firstHref=attr(one(one(rows[0],'h3'),'a'),'href');
    if (firstHref===cards[1][1]) cards=[cards[1],cards[0]];
  }
  if (spec.byUpdated) {
    const remaining = new Map(cards.map(card => [card[1],card]));
    cards = rows.map((row,i) => {
      const href = attr(one(one(row,'h3'),'a'),'href');
      const card = remaining.get(href);
      requireCard(card && card[4]===spec.cards[i][4]);
      remaining.delete(href);
      return card;
    });
    requireCard(remaining.size===0);
  }
  rows.forEach((row,i)=>{
    const [title,href,date,image=spec.image]=cards[i];
    const heading=one(row,'h3'), a=one(heading,'a'), time=one(row,'time');
    const img=one(row,'img'), link=img.parentNode;
    requireCard(nodes(row,'a').length===2 && link.tagName==='a' && link!==a && a.parentNode===heading &&
      attr(a,'href')===href && text(a).trim()===title && attr(time,'datetime')===date &&
      text(time).trim()===date && attr(img,'src')===image && attr(img,'loading')==='lazy' &&
      attr(link,'href')===href && attr(link,'aria-label')===title);
    requireCard(JSON.stringify(live[i])===JSON.stringify([title,href,date,image]));
  });
  const url=new URL(spec.image,page.url).href;
  const ops=input.operations.filter(o=>o.url===url && o.type==='Image');
  requireCard(ops.length===1 && ops[0].method==='GET' && ops[0].mime==='image/svg+xml' && ops[0].bytes>0);
  const id=ops[0].network, receipts=input.brokerDeliveries.filter(d=>d.id===id);
  const responses=input.log.filter(e=>e.method==='Network.responseReceived' && e.params.requestId===id);
  requireCard(receipts.length===1 && ['reply','ack','response','terminal','disposed'].every(k=>receipts[0][k]===true) &&
    responses.length===1 && responses[0].params.type==='Image' && responses[0].params.response.url===url &&
    responses[0].params.response.status===200 && responses[0].params.response.mimeType==='image/svg+xml');
  return spec.label;
}
