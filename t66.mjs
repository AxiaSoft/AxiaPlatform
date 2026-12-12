import { JSDOM } from 'jsdom';
import fs from 'fs';
const html = fs.readFileSync('dist/blog/index.html', 'utf8');
const dom = new JSDOM(html, { runScripts: 'outside-only', url: 'https://x.test/blog/', pretendToBeVisual: true });
const win = dom.window; const errs = [];
win.addEventListener('error', e => errs.push('ERR ' + e.message));
win.addEventListener('unhandledrejection', e => errs.push('REJ ' + e.reason));
win.matchMedia = () => ({ matches: false, addEventListener() {}, removeEventListener() {} });
win.scrollTo = () => {};
win.HTMLCanvasElement.prototype.getContext = () => null;
win.fetch = async () => ({ ok: true, status: 200, headers: { get: () => null }, json: async () => ({}) });
for (const f of ['static-config.js', 'i18n.js', 'icons.js', 'brands.js', 'effects.js', 'data/settings.js', 'data/products.js', 'static-adapter.js', 'app.js']) {
  try { win.eval(fs.readFileSync('dist/' + f, 'utf8')); } catch (e) { errs.push(f + ': ' + e.message); }
}
await new Promise(r => setTimeout(r, 900));
const doc = win.document;
console.log('errors:', errs.length ? errs.slice(0, 4) : 'none');
const cards = [...doc.querySelectorAll('.blog-card')];
console.log('blog cards found:', cards.length);
console.log('with tilt-hover :', cards.filter(c => c.classList.contains('tilt-hover')).length);
console.log('with mouse-light:', cards.filter(c => c.classList.contains('mouse-light')).length);
const art = doc.querySelector('.blog-article');
console.log('article element :', !!art, 'tilt:', art?.classList.contains('tilt-hover'));
console.log('pointerRoot found:', !!(doc.querySelector('#app') || doc.querySelector('main.blog-main')));
const main = doc.querySelector('main.blog-main');
console.log('main.blog-main   :', !!main, '| #app:', !!doc.querySelector('#app'));
if (cards[0]) console.log('card[0] classes :', cards[0].className);
const s = doc.createElement('style');
console.log('\n--- tilt CSS present in styles.css? ---');
const css = fs.readFileSync('dist/styles.css', 'utf8');
console.log('.tilt-hover:', /\.tilt-hover/.test(css), '| .is-tilting:', /is-tilting/.test(css), '| .mouse-light:', /\.mouse-light/.test(css));
win.close();
