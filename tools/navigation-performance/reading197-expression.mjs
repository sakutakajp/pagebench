import {selectPage} from '../sitemap-series/target.mjs';
import {expression197} from './reading197.mjs';
const index=Number(process.argv[2]);
if(process.argv.length!==3||String(index)!==process.argv[2])throw Error('NAV_ROUTE');
if(index!==197)throw Error('NAV_ROUTE');
process.stdout.write(expression197(selectPage(index)));
