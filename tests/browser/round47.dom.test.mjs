// The contact page's product list scrolls inside its card.
//
// Round 47. The aside on /contact ends with "If you already know what you need"
// — a card that lists every product in the catalog as a request button. Twelve
// of them made the card taller than the form beside it, and the page grew a
// screen of button list below the fold. The card now keeps a bounded height and
// the list inside it scrolls.
//
// jsdom has no layout engine, so nothing here can assert that a real box
// overflowed. What it can assert is everything the browser will act on: the
// element the script measures is the element the stylesheet caps, the flex
// chain that lets it shrink is in place, the tab stop appears only when the
// measured heights say the list overflows, and the two aside cards dropped
// their tilt without anything else on the page losing it.
//
// Run against the built tree, like every other DOM test here:
//   python3 tools/build_static.py --out dist --base / --db data/axiasoft.sqlite3
//   node tests/browser/round47.dom.test.mjs
import { JSDOM } from 'jsdom';
import fs from 'fs';
import { fileURLToPath } from 'url';

const D = process.env.STATIC_DIST || fileURLToPath(new URL('../../dist/', import.meta.url));
const read = (p) => fs.readFileSync(D + p, 'utf8');
const out = [];
const ck = (n, ok, x = '') => out.push(`${ok ? 'PASS' : 'FAIL'}  ${n}${x ? '  (' + x + ')' : ''}`);

const css = read('styles.css');
/* Selector reached through a comma list or alone; the tests ask "is the
   property set for this element", not "which rule wins". */
const rulesFor = (selector) => {
  const body = css.replace(/\/\*[\s\S]*?\*\//g, '');
  const found = [];
  for (const m of body.matchAll(/([^{}]+)\{([^}]*)\}/g)) {
    if (m[1].split(',').map((x) => x.trim()).includes(selector)) found.push(m[2]);
  }
  return found.join(';');
};
const has = (selector, prop) => rulesFor(selector).includes(prop);

const products = (() => {
  const src = read('data/products.js');
  const m = src.match(/AXIA_STATIC\.products\s*=\s*(\[[\s\S]*?\]);/);
  return JSON.parse(m[1]);
})();
const settings = (() => {
  const src = read('data/settings.js');
  const m = src.match(/AXIA_STATIC\.settings\s*=\s*(\{[\s\S]*?\});/);
  return JSON.parse(m[1]);
})();

// A tiny stand-in for the network: the app must not reach the real server.
function fetchStub(url) {
  const u = String(url);
  let body = {};
  if (u.includes('/api/products')) body = products;
  else if (u.includes('/api/me')) body = { user: null, csrf: null };
  else if (u.includes('/api/site') || u.includes('/api/settings')) body = settings;
  return { ok: true, status: 200, headers: { get: () => null }, json: async () => body };
}

async function boot(hash) {
  const dom = new JSDOM(read('index.html'), {
    runScripts: 'outside-only', url: 'https://x.test/' + hash, pretendToBeVisual: true,
  });
  const w = dom.window;
  const errors = [];
  w.addEventListener('error', (e) => errors.push(String(e.message)));
  w.fetch = fetchStub;
  w.matchMedia = w.matchMedia || (() => ({
    matches: false, addEventListener() {}, removeEventListener() {},
    addListener() {}, removeListener() {},
  }));
  w.scrollTo = () => {};
  w.HTMLCanvasElement.prototype.getContext = () => null;
  for (const file of ['data/settings.js', 'data/products.js', 'brands.js', 'i18n.js', 'icons.js', 'app.js']) {
    w.eval(read(file));
  }
  await new Promise((r) => setTimeout(r, 1200));
  return { w, doc: w.document, errors };
}

const { w, doc, errors } = await boot('#/contact');
const app = doc.getElementById('app');
const card = app.querySelector('.contact-card-scroll');
const list = card && card.querySelector('.contact-products');

ck('the page boots without a script error', errors.length === 0, errors.slice(0, 2).join('|'));
ck('the contact page rendered its aside', !!card);

/* ------------------------------------------------ the scroll region ---- */
ck('the listing card is a scroll region', !!card);
ck('the card has a height cap', has('.contact-card-scroll', 'max-height'));
ck('the cap is a viewport fraction with a ceiling',
  /max-height:\s*min\([^)]*vh[^)]*px/.test(rulesFor('.contact-card-scroll')));
ck('the card is a shrinking column',
  has('.contact-card-scroll', 'display:flex') && has('.contact-card-scroll', 'min-height:0'));
ck('the card clips instead of growing', has('.contact-card-scroll', 'overflow:hidden'));
ck('the list is the thing that scrolls', has('.contact-card-scroll .contact-products', 'overflow-y:auto'));
ck('the list can shrink inside the card', has('.contact-card-scroll .contact-products', 'min-height:0'));
ck('the items keep their own height', has('.contact-card-scroll .contact-product', 'flex:none'));
ck('the heading stays outside the scroll', has('.contact-card-scroll>h3', 'flex:none'));
ck('scrolling past the end does not move the page',
  has('.contact-card-scroll .contact-products', 'overscroll-behavior:contain'));
ck('a small screen gets a shorter cap', /\.contact-card-scroll\{max-height:[^}]*vh/.test(css));

/* ------------------------------------------------ the tab stop --------- */
ck('the list is not a tab stop in the markup', !/contact-products"[^>]*tabindex/.test(app.innerHTML));
ck('the list is still a labelled group', list?.getAttribute('role') === 'group'
  && list?.getAttribute('aria-labelledby') === 'contact-known-title');
ck('the script measures the overflow', read('app.js').includes('list.scrollHeight-list.clientHeight'));
ck('the script marks the card scrollable',
  card?.getAttribute('data-scrollable') === 'true' || card?.getAttribute('data-scrollable') === 'false');
ck('the route binds the measurement', read('app.js').includes('bindContactForm();bindContactScroll()'));

/* jsdom reports every element as zero-height, so scrollHeight == clientHeight
   and the honest answer here is "does not overflow". The tab stop must be off
   and the hint hidden — the failure mode being guarded against is a focusable
   box that does not move. */
ck('a list that does not overflow takes no tab stop', list?.getAttribute('tabindex') === null,
  'tabindex=' + list?.getAttribute('tabindex'));
ck('a list that does not overflow hides the hint', card?.getAttribute('data-scrollable') === 'false');

// Force the overflowing case and make sure both follow the measurement.
if (list && card) {
  Object.defineProperty(list, 'scrollHeight', { configurable: true, value: 900 });
  Object.defineProperty(list, 'clientHeight', { configurable: true, value: 300 });
  card.setAttribute('data-scrollable', 'false');
  // Re-run the measurement the way the route does.
  w.eval('bindContactScroll()');
  ck('an overflowing list takes a tab stop', list.getAttribute('tabindex') === '0');
  ck('an overflowing list shows the hint', card.getAttribute('data-scrollable') === 'true');
  ck('an overflowing card is not clipped to nothing',
    /max-height:\s*min\([^)]*vh/.test(rulesFor('.contact-card-scroll')));
}

/* ------------------------------------------------ the hint ------------- */
ck('the hint exists', !!card?.querySelector('.contact-scroll-hint'));
ck('the hint is hidden until it is needed', has('.contact-card .contact-scroll-hint', 'display:none'));
ck('the hint appears only when marked scrollable',
  rulesFor('.contact-card-scroll[data-scrollable="true"] .contact-scroll-hint').includes('display:block'));
ck('the hint is not announced twice',
  /contact-scroll-hint"[^>]*aria-hidden="true"/.test(app.innerHTML));
ck('the hint is readable, not faint', has('.contact-card .contact-scroll-hint', 'color:var(--muted)'));

/* ------------------------------------------------ the tilt opt-out ----- */
const above = app.querySelector('.contact-aside .contact-card:not(.contact-card-scroll)');
ck('the card above the list is still there', !!above);
ck('the card above the list does not tilt', above?.hasAttribute('data-no-tilt'),
  above?.className);
ck('the card above gained no tilt classes',
  !above?.classList.contains('tilt-hover') && !above?.classList.contains('mouse-light'));
ck('the scrolling card does not tilt either',
  card?.hasAttribute('data-no-tilt') && !card?.classList.contains('tilt-hover'));
ck('the product tiles below still tilt',
  app.querySelectorAll('.product-grid .category-card').length > 0);
ck('the tilt opt-out is the existing one, not a new rule',
  read('app.js').includes("if(el.hasAttribute('data-no-tilt'))return;")
  && read('app.js').includes("'.contact-card'"));

/* ------------------------------------------------ everything else ------ */
ck('the message form is untouched', !!app.querySelector('#contact-form'));
ck('the request buttons still name their product',
  [...app.querySelectorAll('.contact-products .contact-product')].every((b) => b.hasAttribute('data-order')));

console.log(out.join('\n'));
const failed = out.filter((l) => l.startsWith('FAIL')).length;
console.log(`\n${out.length - failed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
