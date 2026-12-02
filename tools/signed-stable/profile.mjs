import {readFileSync} from 'node:fs';
export const browser = Object.freeze(JSON.parse(readFileSync(new URL('./profile.json',import.meta.url),'utf8')));
