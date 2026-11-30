import {FIXTURE_URL} from '../cdp-startup-diagnostic/fixture-gateway.mjs';
import {asset} from '../font-ab-closed/fixture.mjs';

export const origin=new URL(FIXTURE_URL).origin;
export const assets=Object.freeze({
  DOCUMENT: ['/fixture','Document','text/html'],
  STYLE: ['/fixture.css','Stylesheet','text/css'],
  SCRIPT: ['/fixture.js','Script','text/javascript'],
  FONT: ['/font-a.ttf','Font','font/woff2'],
  PREFETCH: ['/closed-prefetch.txt','Fetch','text/plain'],
});
for(const value of Object.values(assets)) Object.freeze(value);
export const doc=FIXTURE_URL;
export const csp="default-src 'self'; object-src 'none'; frame-src 'none'; worker-src 'none'; style-src 'self'; script-src 'self'; font-src 'self'; connect-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
export function route(url){return Object.keys(assets).find(key=>origin+assets[key][0]===url);}
export async function representations(){
  return {
    DOCUMENT: Buffer.from('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Closed mobile control</title><link rel="icon" href="data:,"><link rel="stylesheet" href="/fixture.css"><script defer src="/fixture.js"></script><link rel="prefetch" href="/closed-prefetch.txt"></head><body><main><p class="a">Font comparison ABC 123</p></main></body></html>'),
    STYLE:Buffer.from('@font-face{font-family:FixtureA;src:url("/font-a.ttf") format("woff2");font-display:block}p.a{font-family:FixtureA;font-size:24px;color:rgb(23,45,67)}'),
    SCRIPT:Buffer.from('document.querySelector("main").dataset.ready="yes";'),
    FONT:await asset(),PREFETCH:Buffer.from('fixed natural prefetch control'),
  };
}
