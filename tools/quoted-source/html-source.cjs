'use strict';
// No DOM execution, resource resolution or URL parser. Offsets index the same JS string.
const {parse} = require('./vendor/parse5');
const HTML = 'http://www.w3.org/1999/xhtml';
const blocked = new Set(['picture','template','noscript','iframe','object','select','textarea','title','style','script','plaintext','xmp','noembed','noframes']);
const named = new Map(Object.entries({amp:'&',apos:"'",quot:'"',lt:'<',gt:'>'}));
const labels = new Set(['DOCUMENT','SOURCE_LIMIT','HTML_PARSE','SOURCE_MISSING','AMBIGUOUS_SOURCE','SOURCE_CONTEXT','SOURCE_TOKEN','SOURCE_REFERENCE','SOURCE_SPELLING']);
function check(ok, label) { if (!ok) throw Error(label); }

// Only semicolon-terminated, single-character printable ASCII references.
// The browser-equivalent tree parser below independently supplies the semantic value.
function reference(value) {
  const name=value.slice(1,-1);
  if(named.has(name)) return named.get(name);
  const hex=/^#[xX][0-9a-fA-F]{1,6}$/.test(name);
  if(!hex && !/^#[0-9]{1,7}$/.test(name)) return null;
  const n=parseInt(name.slice(hex?2:1),hex?16:10);
  return n>=32 && n<=126 ? String.fromCharCode(n) : null;
}
// Complete ASCII named characters for the rejection-only duplicate scan.
const rejectNames=new Map(Object.entries({"AMP": "&", "DiacriticalGrave": "`", "GT": ">", "Hat": "^", "LT": "<", "NewLine": "\n", "QUOT": "\"", "Tab": "\t", "UnderBar": "_", "VerticalLine": "|", "amp": "&", "apos": "'", "ast": "*", "bsol": "\\", "colon": ":", "comma": ",", "commat": "@", "dollar": "$", "equals": "=", "excl": "!", "grave": "`", "gt": ">", "lbrace": "{", "lbrack": "[", "lcub": "{", "lowbar": "_", "lpar": "(", "lsqb": "[", "lt": "<", "midast": "*", "num": "#", "percnt": "%", "period": ".", "plus": "+", "quest": "?", "quot": "\"", "rbrace": "}", "rbrack": "]", "rcub": "}", "rpar": ")", "rsqb": "]", "semi": ";", "sol": "/", "verbar": "|", "vert": "|"}));
const refPattern=/&(?:#[xX][0-9a-fA-F]{1,6}|#[0-9]{1,7}|[a-zA-Z]{1,8});/y;
function reify(raw) {
  let out='',refs=0,last=0;
  for(let i=raw.indexOf('&');i!==-1;i=raw.indexOf('&',last)) {
    refPattern.lastIndex=i;
    const match=refPattern.exec(raw);
    check(match,'SOURCE_REFERENCE');
    const ch=reference(match[0]);
    check(ch!==null && ++refs<=2048,'SOURCE_REFERENCE');
    out+=raw.slice(last,i)+ch;last=refPattern.lastIndex;
  }
  return {value:out+raw.slice(last),refs};
}

function quotedSrc(text,node) {
  const st=node.sourceCodeLocation?.startTag;
  check(st && st.endOffset-st.startOffset<=32768,'SOURCE_TOKEN');
  const raw=text.slice(st.startOffset,st.endOffset);
  check(/^<img(?=[\t\n\f\r />])/i.test(raw),'SOURCE_TOKEN');
  const token=/[\t\n\f\r ]+([^\t\n\f\r "'<>\u0000/=\x60]+)(?:[\t\n\f\r ]*=[\t\n\f\r ]*(?:"([^"]*)"|'([^']*)'|([^\t\n\f\r "'<>=\x60]+)))?/y;
  let pos=4,src=null;
  const names=new Set();
  while(pos<raw.length) {
    if(/^[\t\n\f\r ]*\/?>$/.test(raw.slice(pos))) break;
    token.lastIndex=pos;
    const a=token.exec(raw);
    check(a,'SOURCE_TOKEN');
    const key=a[1].toLowerCase();
    check(!names.has(key) && names.size<128,'AMBIGUOUS_SOURCE');
    names.add(key);
    if(key==='src') {
      const value=a[2]??a[3];
      check(value!==undefined,'SOURCE_TOKEN');
      const loc=st.attrs?.src;
      const start=pos+a[0].search(/[^\t\n\f\r ]/);
      check(loc && loc.startOffset===st.startOffset+start && loc.endOffset===st.startOffset+token.lastIndex,'SOURCE_TOKEN');
      src={raw:value,from:loc.startOffset,to:loc.endOffset};
    }
    pos=token.lastIndex;
  }
  check(src && !names.has('srcset'),'AMBIGUOUS_SOURCE');
  return src;
}

// A rejection-only comparison detects the same bytes in another data URL,
// including percent-case changes, plain bytes or base64. No spelling here can grant.
function equivalentIn(value,body) {
  const input=value.replace(/[\t\r\n]/g,'');
  const prefix=/data:image\/svg\+xml(?:;([^,\s<>"']{0,128}))?,/ig;
  let m;
  while((m=prefix.exec(input))) {
    let i=prefix.lastIndex;
    const base64=/(^|;)base64$/i.test(m[1]||'');
    const expected=base64?body.toString('base64').replace(/=+$/,''):body.toString('ascii');
    let j=0;
    for(;j<expected.length && i<input.length;i++) {
      let ch=input[i];
      if(ch==='%' && /^[0-9a-f]{2}$/i.test(input.slice(i+1,i+3))) {
        ch=String.fromCharCode(parseInt(input.slice(i+1,i+3),16));i+=2;
      }
      if(base64 && ch===' ') continue;
      if(ch!==expected[j]) break;
      j++;
    }
    if(j===expected.length) return true;
  }
  return false;
}

function prove(text,url,body) {
  check(Buffer.byteLength(text)<=262144 && !text.includes('\0') && url.length<=8192 && body.length<=4096,'SOURCE_LIMIT');
  const tree=parse(text,{scriptingEnabled:true,sourceCodeLocationInfo:true,onParseError:e=>{
    if(e.code==='duplicate-attribute') throw Error('AMBIGUOUS_SOURCE');
    if(e.code!=='missing-doctype') throw Error('HTML_PARSE');
  }});
  const stack=[[tree,false,false,0]];
  let found=null,visited=0;
  while(stack.length) {
    const [n,inert,inBody,depth]=stack.pop();
    check(++visited<=32768 && depth<=192,'SOURCE_LIMIT');
    const hidden=inert || (n.tagName && n.namespaceURI!==HTML) || blocked.has(n.tagName) || (n.attrs||[]).some(a=>a.name==='inert'||a.name==='hidden');
    const bodyContext=inBody || n.tagName==='body';
    for(const a of n.attrs||[]) {
      const match=n.tagName==='img' && a.name==='src' && a.value===url;
      if(!match) {
        check(!equivalentIn(a.value,body),'AMBIGUOUS_SOURCE');
        continue;
      }
      check(!hidden && bodyContext && n.namespaceURI===HTML,'SOURCE_CONTEXT');
      check(found===null,'AMBIGUOUS_SOURCE');
      const src=quotedSrc(text,n);
      const decoded=reify(src.raw);
      check(decoded.value===a.value && a.value===url,'SOURCE_SPELLING');
      found={...src,form:decoded.refs?'QUOTED_HTML_REF':'QUOTED_LITERAL'};
    }
    if(n.content) stack.push([n.content,true,false,depth+1]);
    for(const c of n.childNodes||[]) stack.push([c,hidden,bodyContext,depth+1]);
  }
  check(found,'SOURCE_MISSING');
  // Exclude only the token actually proved. This conservative second scan can
  // refuse ignored markup/comments. It can never nominate a parser-invisible img.
  const rest=text.slice(0,found.from)+' '+text.slice(found.to);
  const projected=rest.replace(/&(?:#[xX][0-9a-fA-F]{1,6}|#[0-9]{1,7}|[a-zA-Z]{1,16});/g,v=>reference(v)??rejectNames.get(v.slice(1,-1))??v);
  check(!equivalentIn(projected,body),'AMBIGUOUS_SOURCE');
  return found.form;
}
module.exports={prove,reify};
if(require.main===module) {
  try {
    const raw=require('node:fs').readFileSync(0);
    check(raw.length<=524288,'SOURCE_LIMIT');
    const p=JSON.parse(raw);
    const data=Buffer.from(p.document,'base64');
    check(data.length<=262144 && data.toString('base64')===p.document,'DOCUMENT');
    const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(data);
    check(Array.isArray(p.images) && p.images.length>0 && p.images.length<=16,'SOURCE_LIMIT');
    const forms=p.images.map(({url,bytes})=>prove(text,url,Buffer.from(bytes,'base64')));
    process.stdout.write(JSON.stringify({forms}));
  } catch(e) {
    process.stdout.write(JSON.stringify({error:labels.has(e.message)?e.message:'DOCUMENT'}));
    process.exitCode=1;
  }
}
