// Additional evidence for the two calculator leases only, after the existing request policy.
import {readFileSync} from 'node:fs';
import parse5 from '../../quoted-source/vendor/parse5/lib/index.js';
import {isBeaconURL} from '../../staging-beacon-policy-v2/beacon-read.mjs';
import {documentFor} from '../target.mjs';

const catalog = JSON.parse(readFileSync(new URL('../../natural-reads/public-routes.json',import.meta.url)));
const files = new Set(catalog.public_static_paths);
const headerLogoURL = 'https://staging.hirameki.dev/%E3%81%B2%E3%82%89%E3%82%81%E3%81%8D%E9%96%8B%E7%99%BA.webp';
function headerLogo(op) {
  return op.kind === 'STATIC' && op.method === 'GET' && op.type === 'Image' && op.url === headerLogoURL;
}
export function checkMathLogoMime(page, op, mime) {
  if (isMath(page) && headerLogo(op) && mime !== 'image/webp') throw Error('MIME');
}
const imageHost = 'https://image.hirameki.dev';
const image = /\.(?:avif|gif|ico|jpe?g|png|svg|webp)$/i;
const builtFile = /^\/_nuxt\/(?:[\w.-]+\/)*[\w.-]+\.(?:m?js|css|woff2?|ttf|otf|avif|gif|ico|jpe?g|png|svg|webp)$/i;
const buildMetadata = /^\/_nuxt\/builds\/(?:latest|meta\/[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})\.json$/;
const need = ok => {if (!ok) throw Error('SCOPE')};
export const isMath = page => page?.index === 166 || page?.index === 170;

// Only literal image sources in the genuine first document. No JS, metadata, links or templates.
function declaredImages(bytes) {
  need(Buffer.isBuffer(bytes) && bytes.length > 0 && bytes.length <= 262144);
  const html = parse5.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
  const images = new Set();
  let visited = 0;
  function visit(node,depth) {
    need(++visited <= 32768 && depth <= 128);
    if (['template','script','style','noscript'].includes(node.tagName)) return;
    if (node.tagName === 'img' || (node.tagName === 'source' && node.parentNode?.tagName === 'picture')) {
      for (const {name,value} of node.attrs) {
        if (name === 'src' && node.tagName === 'img' && value.startsWith(imageHost+'/')) images.add(value);
        if (name === 'srcset') {
          const items = value.trim().split(/,\s+(?=https:\/\/)/);
          const urls = items.map(item => /^([^\s]+?)(?:\s+(?:[1-9]\d*w|\d+(?:\.\d+)?x))?$/.exec(item.trim())?.[1]);
          if (urls.length <= 400 && urls.every(url => url?.startsWith(imageHost+'/') && !url.slice(imageHost.length).includes('://'))) {
            for (const url of urls) images.add(url);
          }
        }
        need(images.size <= 400);
      }
    }
    for (const child of node.childNodes ?? []) visit(child,depth+1);
  }
  visit(html,0);
  return images;
}

export function checkMathResource(page,op,documentImages) {
  if (!isMath(page)) return;
  const url = new URL(op.url);
  if (url.origin === imageHost) {
    need(['Image','Other','Fetch','Prefetch'].includes(op.type) && image.test(url.pathname) && documentImages().has(op.url));
    return;
  }
  if (isBeaconURL(op.url)) {need(op.type === 'Script');return}
  need(url.origin === new URL(documentFor(page)).origin);
  if (['STATIC','FONT','PUBLIC_STATIC','NUXT_STATIC'].includes(op.kind)) {
    if (!(headerLogo(op) || files.has(url.pathname) || builtFile.test(url.pathname) || buildMetadata.test(url.pathname)))
      throw Object.assign(Error('SCOPE'), {scopeGate:'MATH_STATIC_PATH'});
    return;
  }
  need(['MAIN_HTML','HOME_METADATA','PUBLIC_ROUTE_METADATA','HOME_DIRECTORY','PUBLIC_HTML',
        'NUXT_PAYLOAD_JSON','NUXT_PAYLOAD_JS'].includes(op.kind));
}

export function mathResourceCheck(page,original) {
  let images;
  return op => checkMathResource(page,op,()=>images ??= declaredImages(original()));
}
