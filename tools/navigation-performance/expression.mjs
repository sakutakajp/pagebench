import {selectPage} from '../sitemap-series/target.mjs';
import {expression} from './ordinary-profile.mjs';
const index=Number(process.argv[2]);
if(process.argv.length!==3||String(index)!==process.argv[2])throw Error('NAV_ROUTE');
process.stdout.write(expression(selectPage(index)));
