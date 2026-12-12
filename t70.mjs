// Reproduce the old behaviour: with TILT_MAX_H=320 a 420px card never tilted.
import fs from 'fs';
const src = fs.readFileSync('dist/app.js', 'utf8');
const old = src.replace('const TILT_MAX_H=460;', 'const TILT_MAX_H=320;');
const maxH = n => +(new RegExp('const TILT_MAX_H=(\\d+)').exec(n)[1]);
console.log('shipped cap :', maxH(src), 'px');
console.log('old cap     :', maxH(old), 'px');
const cardH = 420;
console.log(`\na 420px blog card under the old cap: ${cardH > maxH(old) ? 'FLAT (bug reproduced)' : 'tilts'}`);
console.log(`a 420px blog card under the new cap: ${cardH > maxH(src) ? 'FLAT' : 'TILTS (fixed)'}`);
if (!(cardH > maxH(old)) || cardH > maxH(src)) process.exit(1);
