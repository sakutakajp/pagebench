// Failure evidence only. Keys are canonical URLs for fixed public files at site f58beef.
import {documentFor} from '../target.mjs';
const origin = 'https://staging.hirameki.dev';
const sources = new Map([
  ['/ひらめき開発.webp', 'HEADER_LOGO'],
  ['/profile.webp', 'PROFILE'],
  ['/icon.svg', 'FOOTER_MARK'],
  ['/illustrations/tools/percent.svg', 'CARD_PERCENT'],
  ['/illustrations/tools/radix.svg', 'CARD_RADIX'],
  ['/favicon.ico', 'FAVICON_ICO'],
  ['/favicon-16x16.png', 'FAVICON_16'],
  ['/favicon-32x32.png', 'FAVICON_32'],
  ['/favicon-48x48.png', 'FAVICON_48'],
  ['/icon_square.png', 'TOUCH_ICON'],
].map(([path,label]) => [new URL(path,origin).href,label]));
const gates = new Set(['BASE_IMAGE','BASE_SHEET','MATH_STATIC_PATH']);

export function refusedImage(owner, start, pause, error) {
  const page = owner?.campaignPage;
  if (page?.index !== 170 || error.message !== 'SCOPE' || !gates.has(error.scopeGate)) return;
  const a = start?.params, b = pause?.params;
  if (!a || !b || a.type !== 'Image' || b.resourceType !== 'Image' ||
      start.sessionId !== owner.session || pause.sessionId !== owner.session ||
      a.frameId !== owner.frame || b.frameId !== owner.frame || a.loaderId !== owner.loader ||
      a.documentURL !== documentFor(page) || a.requestId !== b.networkId ||
      a.request?.method !== 'GET' || b.request?.method !== 'GET') return;
  const raw = a.request.url;
  if (typeof raw !== 'string' || raw.length > 8192 || raw !== b.request.url || !raw.startsWith(origin+'/')) return;
  return {gate:error.scopeGate, source:sources.get(raw) ?? 'UNLISTED'};
}
