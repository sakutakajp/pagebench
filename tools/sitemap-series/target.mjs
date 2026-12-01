// A page capability is minted from the pinned, path-preserving campaign map.
// The raw CDP channel never constructs this object or chooses the index.
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';

const origin = 'https://staging.hirameki.dev';
export const planDigest = '5df89e043b1a6dc5d3014dcfff5c72fd1d4932953c280c9ee90855dd2d0b6600';
const issued = new WeakSet();
let targets;
function verifiedJson(name, expected) {
  const bytes = readFileSync(new URL(name,import.meta.url));
  if (createHash('sha256').update(bytes).digest('hex') !== expected) throw Error('CAMPAIGN_PIN');
  return JSON.parse(bytes);
}
function rows() {
  if (targets) return targets;
  const manifest = verifiedJson('manifest.json','68952dc981110ac65ed4e1820d39fa8c5fa8ccd4a095467756f0c7bb15ba1ab9');
  const plan = verifiedJson('plans/proposed.json',planDigest);
  const xml = readFileSync(new URL('evidence/sitemap.xml',import.meta.url));
  if (createHash('sha256').update(xml).digest('hex') !== '5bd7c94068273cd94c0a0ebc0ade31394a253034ca322c258a0a8f2816b4bc51' ||
    plan.records.length !== 213 || manifest.eligible.length || manifest.excluded_production.length !== 213) throw Error('CAMPAIGN_PIN');
  targets = plan.records.map((r,index) => {
    const u = new URL(r.target);
    if (r.index !== index || u.origin !== origin || u.href !== origin+u.pathname || u.href !== r.target ||
      r.advertised !== 'https://hirameki.dev'+u.pathname || r.advertised !== manifest.excluded_production[index]) throw Error('CAMPAIGN_ROW');
    return r.target;
  });
  if (new Set(targets).size !== targets.length) throw Error('CAMPAIGN_DUPLICATE');
  return targets;
}
export function selectPage(index) {
  if (!Number.isInteger(index) || index<0 || index>=213) throw Error('CAMPAIGN_INDEX');
  const page=Object.freeze({index,url:rows()[index]});
  issued.add(page);
  return page;
}
export function documentFor(page) {
  if (page === undefined) return origin+'/ja/'; // historical closed controls
  if (!issued.has(page)) throw Error('CAMPAIGN_BINDING');
  return page.url;
}
// An absolute canonical location or origin-relative absolute path may name a
// frozen member. Never emit arbitrary Location and never follow a redirect.
export function redirectInfo(page,status,headers) {
  const source=documentFor(page), loc=headers?.location;
  const result={source:page.index,status,destination:null,relation:'UNPROVEN',measured:false};
  if (![301,302,303,307,308].includes(status) || !Array.isArray(loc) || loc.length!==1 ||
      typeof loc[0]!=='string' || loc[0].length>2048) return result;
  const raw=loc[0];
  if (!raw.startsWith(origin+'/') && !/^\/(?!\/)/.test(raw)) {
    try {
      const u=new URL(raw);
      if (u.origin!==origin) result.relation='OFF_ORIGIN';
    } catch {}
    return result;
  }
  const candidate=raw.startsWith('/')?origin+raw:raw;
  const i=rows().indexOf(candidate);
  if (i<0) return {...result,relation:'OUTSIDE_EXACT_PLAN'};
  return {...result,destination:i,relation:candidate===source?'SELF':'SAME_ORIGIN_MEMBER'};
}
