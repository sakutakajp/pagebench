export const BASE='3485824cb19b9e636ec35e4184c4a0cd56896331';
export const REF='refs/heads/diag/font-ab-closed-once-20261128';
export const SUBJECT='diagnostic: closed WOFF2 pause A B comparison once (20261128-ap1)';
export const DIR='tools/font-ab-closed',WORKFLOW='.github/workflows/font-ab-closed-once-20261128.yml';
export const PUBLIC='font-ab-fixed.json',UNITS='font-ab-units.json';
export const CASES=['A_CSS','A_PRELOAD_CSS','B_CSS','B_PRELOAD_CSS'];
// Retain exact Slot44/45 transport URLs and B request guard, even though the
// fixed file is now WOFF2. Filename extension does not determine font format.
export {DOCUMENT,FONT_A as FONT,ORIGIN} from '../font-http-closed/config.mjs';
export const FONT_BYTES=258624,FONT_HASH='a75044e4dab293c1ac7f8eba9f20df03f183f41b9319054f43b955959981632a';
export function scope(e=process.env){if(e.GITHUB_ACTIONS!=='true'||e.GITHUB_REPOSITORY!=='sakutakajp/pagebench'||e.GITHUB_REF!==REF||e.GITHUB_EVENT_NAME!=='push'||e.GITHUB_RUN_ATTEMPT!=='1'||!/^[a-f0-9]{40}$/.test(e.GITHUB_SHA||'')||!/^[1-9][0-9]{0,23}$/.test(e.GITHUB_RUN_ID||'')||'GITHUB_TOKEN'in e||'GH_TOKEN'in e||Object.keys(e).some(k=>k.startsWith('PB_')))throw Error('SCOPE');return {sha:e.GITHUB_SHA,run:e.GITHUB_RUN_ID,ref:REF,attempt:1};}
