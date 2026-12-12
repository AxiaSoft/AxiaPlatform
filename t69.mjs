import { JSDOM } from 'jsdom';
import fs from 'fs';
const html = fs.readFileSync('dist/blog/index.html', 'utf8');
const dom = new JSDOM(html, { runScripts: 'outside-only', url: 'https://x.test/blog/', pretendToBeVisual: true });
const win = dom.window; const errs = [];
win.addEventListener('error', e => errs.push(e.message));
win.matchMedia = q => ({ matches: q.includes('hover') || q.includes('pointer:fine'), addEventListener(){}, removeEventListener(){} });
win.scrollTo = () => {}; win.HTMLCanvasElement.prototype.getContext = () => null;
win.fetch = async () => ({ ok: true, json: async () => ({}) });
for (const f of ['static-config.js','i18n.js','icons.js','brands.js','data/settings.js','data/products.js','static-adapter.js','app.js'])
  try { win.eval(fs.readFileSync('dist/' + f, 'utf8')); } catch (e) { errs.push(f + ': ' + e.message); }
await new Promise(r => setTimeout(r, 600));
const doc = win.document;
const out = []; const ck = (n, ok, x='') => out.push(`${ok?'PASS':'FAIL'}  ${n}${x?'  ('+x+')':''}`);

const cards = [...doc.querySelectorAll('.blog-card')];
ck('cards exist', cards.length > 0, `${cards.length}`);
ck('cards carry tilt-hover', cards.every(c => c.classList.contains('tilt-hover')));
ck('cards carry mouse-light', cards.every(c => c.classList.contains('mouse-light')));
ck('cards have a cover', cards.every(c => c.querySelector('.blog-card-cover')));

// simulate a card with a cover: 380 wide, 420 tall (over the old 320 limit)
const card = cards[0];
card.getBoundingClientRect = () => ({ width: 380, height: 420, left: 100, top: 200, right: 480, bottom: 620 });
// fire the pointerover the tilt watcher listens for, then a move
card.dispatchEvent(new win.PointerEvent('pointerover', { bubbles: true, pointerType: 'mouse' }));
card.dispatchEvent(new win.PointerEvent('pointermove', { bubbles: true, pointerType: 'mouse', clientX: 450, clientY: 250 }));
await new Promise(r => setTimeout(r, 120));

ck('a 420px-tall card now tilts (was blocked by the 320px cap)',
   card.classList.contains('is-tilting'), `classes: ${card.className}`);
ck('it gets a rotation', card.style.getPropertyValue('--tilt-x') !== '', card.style.getPropertyValue('--tilt-x'));
ck('and the light follows the pointer', card.classList.contains('is-lit'));

// leaving releases it
card.dispatchEvent(new win.PointerEvent('pointerleave', { bubbles: true, pointerType: 'mouse' }));
await new Promise(r => setTimeout(r, 60));
ck('leaving resets the tilt', !card.classList.contains('is-tilting'));

// a genuinely enormous panel still stays flat
const big = cards[1];
big.getBoundingClientRect = () => ({ width: 900, height: 700, left: 0, top: 0, right: 900, bottom: 700 });
big.dispatchEvent(new win.PointerEvent('pointerover', { bubbles: true, pointerType: 'mouse' }));
big.dispatchEvent(new win.PointerEvent('pointermove', { bubbles: true, pointerType: 'mouse', clientX: 100, clientY: 100 }));
await new Promise(r => setTimeout(r, 120));
ck('an oversized panel still stays flat', !big.classList.contains('is-tilting'));

console.log(out.join('\n'));
console.log(`errors: ${errs.length ? errs.slice(0,2).join(' | ') : 'none'}`);
const f = out.filter(x => x.startsWith('FAIL')).length;
console.log(`\n${out.length-f} passed, ${f} failed`);
