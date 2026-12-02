import {selectPage} from '../sitemap-series/target.mjs';
import {expression} from './profile.mjs';
process.stdout.write(expression(selectPage(196),process.argv[2]==='--explain'));
