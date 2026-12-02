import {selectPage} from '../sitemap-series/target.mjs';
import {route,checkPaint} from './profile.mjs';
const parts=[];let size=0;
for await(const b of process.stdin){size+=b.length;if(size>40*1024*1024)throw Error('SIZE');parts.push(b);}
const {trace,frame,loader,view}=JSON.parse(Buffer.concat(parts));
try{checkPaint(trace,frame,loader,route(selectPage(196)),view);process.stdout.write('PAINT');}
catch(e){if(e.message!=='NAV_CONTRAST')throw e;process.stdout.write('REJECT');}
