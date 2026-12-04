// Offline audit of the existing sealed capture. This profile has no score writer.
import {readExistingHeading} from '../sitemap-series/witness.mjs';
import {controlsFor, fieldPatch, readOrdinary, verifyLimit, verifyOrdinary} from './ordinary-document.mjs';
import {route} from './ordinary-profile.mjs';
import {checkPaint} from './profile.mjs';
import {verifySource} from './source.mjs';
import {matchDocument, physicalViewport} from './witness.mjs';

export const series = 'PAGEBENCH_NAVIGATION_READING_V1';
function specFor197(page) {
  if (page.index !== 197) throw Error('NAV_ROUTE');
  return route(page);
}

// An unrelated box can make the physical read inconclusive. Keep the original
// document requirements and never infer whether that particular box painted.
export function initial197(win, spec) {
  for (const selector of ['[data-nuxt-error]', '#__nuxt_error', '.nuxt-error-page', 'nuxt-error-boundary', 'img[src="/error.webp"]']) {
    if (win.document.querySelector(selector)) throw Error('NAV_DOCUMENT');
  }
  const nodes = matchDocument(win.document, spec);
  return readOrdinary(win, spec, () => nodes, physicalViewport);
}

export function expression197(page) {
  const spec = specFor197(page);
  const functions = [matchDocument, physicalViewport, controlsFor, verifyLimit, fieldPatch,
    readOrdinary, initial197, readExistingHeading];
  return '(()=>{' + functions.map(f => f.toString()).join('\n') +
    ';try{const spec=' + JSON.stringify(spec) + ';const reading=initial197(window,spec);' +
    'const h=readExistingHeading();if(h.state!=="READ"||h.text!==spec.heading||h.documentURL!==spec.url)return {state:"REJECT"};' +
    'return {...h,pilot197:reading};}catch{return {state:"REJECT"};}})()';
}

// These observations describe only the evidence available. Even a successful
// crop check cannot independently certify the whole final viewport.
export function finalEvidence(input, spec) {
  const reading = input.existingDocument?.pilot197;
  if (reading?.state !== 'READ') return 'DOM_UNCONFIRMED';
  const events = input.trace?.traceEvents;
  if (!Array.isArray(events)) return 'FRAME_UNCONFIRMED';
  const nav = events.filter(e => e.name === 'navigationStart' && e.args?.frame === input.frame &&
    e.args?.data?.navigationId === input.loader && e.args.data.documentLoaderURL === spec.url);
  if (nav.length !== 1 || !Number.isFinite(nav[0].ts) || events.some(e => e !== nav[0] &&
      e.name === 'navigationStart' && e.args?.frame === input.frame && e.ts >= nav[0].ts)) return 'FRAME_UNCONFIRMED';
  try {
    verifyOrdinary(input.trace, input.frame, input.loader, spec, reading, checkPaint);
    return 'DOM_AND_LAST_FRAME_CHECKS_PASSED';
  } catch (error) {
    if (error.message === 'NAV_CONTRAST' || error.message === 'FIELD_COVER') return 'LAST_FRAME_REJECTED';
    return 'FRAME_UNCONFIRMED';
  }
}

export async function audit197(input, page) {
  const spec = specFor197(page);
  verifySource(Buffer.from(input.originalHTML, 'base64'), spec, input.operations);
  const {audit, settingsDigest} = await import('../sitemap-series/runtime/audit.mjs');
  const result = await audit(input, page);
  const fcp = result.metrics['first-contentful-paint'];
  const lcp = result.metrics['largest-contentful-paint'];
  if (result.settingsDigest !== settingsDigest || !(fcp > 0 && lcp >= fcp)) throw Error('LH_METRIC');
  return {...result, pilot197: {series, finalEvidence: finalEvidence(input, spec),
    visual: 'UNVERIFIED', interaction: 'NOT_VERIFIED_LIVE'}};
}
