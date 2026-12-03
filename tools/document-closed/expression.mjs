import {route,readView} from './fixture.mjs';
process.stdout.write('('+readView.toString()+')('+JSON.stringify(route(Number(process.argv[2])))+')');
