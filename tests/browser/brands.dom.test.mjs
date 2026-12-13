// Storefront brand picker and the admin cover uploader, driven through the real
// app code in jsdom. No browser binary is needed, so this runs anywhere the
// other .dom suites do.
import { readFileSync } from 'node:fs';
import { JSDOM } from 'jsdom';

const DIST = process.env.STATIC_DIST || '/tmp/site2/AxiaPlatform/';
const read = (p) => readFileSync(DIST + p, 'utf8');
const settings = JSON.parse(read('data/settings.json'));

/* The four website builds this suite exercises ship with the demo build, in the
   generated catalog snapshot — the same file the console seeds from and the
   storefront renders. Reading it here keeps the fixture on the real shipped
   data instead of on a hand-kept copy. */
const products = (() => {
  const src = read('data/products.js');
  const at = src.indexOf('window.AXIA_STATIC.products = ');
  if (at < 0) throw new Error('data/products.js has no products snapshot');
  const from = src.indexOf('[', at);
  let depth = 0, end = -1;
  for (let i = from; i < src.length; i++) {
    if (src[i] === '[') depth++;
    else if (src[i] === ']') { depth--; if (depth === 0) { end = i; break; } }
  }
  const rows = JSON.parse(src.slice(from, end + 1));
  // Match the shape the storefront receives from /api/products.
  return rows.map((row, i) => ({
    ...row,
    id: row.id ?? i + 1,
    created_at: row.created_at || '2026-01-01 00:00:00',
  }));
})();
/* The demo catalog is twelve rows now, not four: the four brand builds (which
   carry a cover) and eight concept products (which do not). The guard below used
   to pin the number at four, which stopped matching when the catalog was filled
   in - the suite then failed before it asserted anything. What the tests below
   actually depend on is the split, so that is what is checked. */
const brandBuilds = products.filter((p) => String(p.cover || '').startsWith('brand/'));
const coverless = products.filter((p) => !String(p.cover || '').trim());
if (brandBuilds.length !== 4) {
  throw new Error('expected the four brand builds, found ' + brandBuilds.length);
}
if (brandBuilds.length + coverless.length !== products.length) {
  throw new Error('a product has a cover that is not a brand mark, so the '
    + 'cover-plate assertions below would be measuring the wrong thing');
}
const TOTAL = products.length;

let pass = 0, fail = 0;
const ck = (name, ok, detail = '') => {
  ok ? pass++ : fail++;
  console.log(`${ok ? '  ok  ' : '  FAIL'}  ${name}${!ok && detail ? '  ' + detail : ''}`);
};

// A tiny stand-in for the network: the app must not reach the real server.
function fetchStub(url) {
  const u = String(url);
  let body = {};
  if (u.includes('/api/products')) body = products;
  else if (u.includes('/api/me')) body = { user: null, csrf: null };
  else if (u.includes('/api/site') || u.includes('/api/settings')) body = settings;
  return { ok: true, status: 200, headers: { get: () => null }, json: async () => body };
}

async function boot(hash = '#/products', lang = 'fa', storedBrand = null) {
  const dom = new JSDOM(read('index.html'), {
    runScripts: 'outside-only', url: 'https://x.test/AxiaPlatform/' + hash, pretendToBeVisual: true,
  });
  const w = dom.window;
  const errors = [];
  w.addEventListener('error', (e) => errors.push(String(e.message)));
  w.localStorage.setItem('axia-lang', lang);
  if (storedBrand) w.localStorage.setItem('axia-brand', storedBrand);
  w.fetch = fetchStub;
  w.matchMedia = w.matchMedia || (() => ({
    matches: false, addEventListener() {}, removeEventListener() {},
    addListener() {}, removeListener() {},
  }));
  w.scrollTo = () => {};
  /* data/settings.js first: the brand list is a setting now, so brands.js reads
     it at load. index.html loads the same file ahead of brands.js. */
  for (const file of ['data/settings.js', 'data/products.js', 'brands.js', 'i18n.js', 'app.js']) {
    w.eval(read(file));
  }
  await new Promise((r) => setTimeout(r, 1300));
  return { w, doc: w.document, errors };
}

const click = (w, el) => el.dispatchEvent(new w.MouseEvent('click', { bubbles: true }));

/* ------------------------------------------------ the brand catalog ---- */
const { w, doc, errors } = await boot('#/products');
ck('the page boots without a script error', errors.length === 0, errors.slice(0, 2).join('|'));
/* Round 62 turned the brand row into a belt: the track holds two identical
   halves so the loop has no seam, and the second half is aria-hidden. Every
   assertion below is about the brands a visitor can pick, of which there are
   four - not about how many copies of them the animation needs, which is a
   layout decision and is checked in round62-admin.dom.test.mjs. */
const picks = (d) => [...d.querySelectorAll('[data-brand-pick]')]
  .filter((el) => !el.closest('.brand-track') || el.getAttribute('aria-hidden') !== 'true');

ck('the brand picker renders', !!doc.querySelector('.brand-picker'));
ck('four brand buttons are offered', picks(doc).length === 4, String(picks(doc).length));
ck('brand names are shown in Persian by default',
   picks(doc).map((x) => x.querySelector('strong').textContent).join('·') === 'آریا·ارشا·مینو·هما',
   picks(doc).map((x) => x.querySelector('strong').textContent).join('·'));
ck('each button names a product count', picks(doc).every((b) => !!b.querySelector('.brand-pick-count')));
// The static build rebases every root-relative URL onto the Pages sub-path, so
// the assertion is about the file being a brand logo, not about its prefix.
/* The brands no longer ship artwork. A tile shows an uploaded logo when one
   exists and a monogram otherwise, so the contract is "exactly one of the two",
   never a broken image. */
ck('every brand tile shows an image or a monogram',
   [...doc.querySelectorAll('.brand-pick-logo')].every((slot) =>
     !!slot.querySelector('img') !== !!slot.querySelector('.brand-glyph')),
   [...doc.querySelectorAll('.brand-pick-logo')].map((s) => s.innerHTML.slice(0, 40)).join(' | '));
ck('the shipped brands draw monograms',
   doc.querySelectorAll('.brand-pick-logo .brand-glyph').length === 4);
ck('no brand is active before one is chosen', !doc.documentElement.hasAttribute('data-brand'));
ck('the catalog lists every product', doc.querySelectorAll('.product-card').length === TOTAL,
   doc.querySelectorAll('.product-card').length + ' of ' + TOTAL);
/* Two kinds of card ship in the demo: the four brand builds point at their own
   logo, and the eight concepts have no cover at all. Every card still draws a
   plate - the ones without artwork get their monogram instead of an empty box. */
ck('every card draws a cover plate',
   doc.querySelectorAll('.product-cover').length === TOTAL,
   doc.querySelectorAll('.product-cover').length + ' of ' + TOTAL);
ck('every card without a cover shows a monogram',
   doc.querySelectorAll('.cover-glyph').length === coverless.length,
   doc.querySelectorAll('.cover-glyph').length + ' of ' + coverless.length);

/* ------------------------------------------------ choosing a brand ----- */
click(w, doc.querySelector('[data-brand-pick="homa"]'));
await new Promise((r) => setTimeout(r, 500));
ck('the choice is remembered', w.localStorage.getItem('axia-brand') === 'homa');
/* With no artwork to load, the header keeps the studio mark and shows the
   brand's initial beside it — the name swap below is what identifies the brand. */
ck('the header mark stays the studio emblem', doc.querySelector('#brand-mark img').getAttribute('src') === '/brand/axiasoft-original.webp');
ck('the header shows the brand name', doc.querySelector('#brand-name').textContent.trim() === 'هما',
   doc.querySelector('#brand-name').textContent);
ck('the accent colour changes',
   doc.documentElement.style.getPropertyValue('--brand-accent') === '#1e5fa6',
   doc.documentElement.style.getPropertyValue('--brand-accent'));
/* Round 52 replaced "the tab is named after the brand" with "the tab is named
   after the site": a click that renames the tab reads as a navigation that did
   not happen. The brand still owns the header lockup, the eyebrow and the
   accent; the title belongs to the site in the page's language. */
ck('the page title stays the site name in Persian', doc.title === 'آکسیاسافت', doc.title);
ck('the AXIASOFT wordmark steps aside', doc.querySelector('#brand-wordmark').hidden === true);
ck('the chosen brand is marked active', !!doc.querySelector('[data-brand-pick="homa"].is-active'));
ck('the active button reports itself pressed',
   doc.querySelector('[data-brand-pick="homa"]').getAttribute('aria-pressed') === 'true');
ck('the catalog narrows to that brand', doc.querySelectorAll('.product-card').length === 1);
ck('the remaining card is the chosen brand',
   doc.querySelector('.product-card h3').textContent.includes('Homa'));
ck('a "show all" escape is offered', !!doc.querySelector('[data-brand-clear]'));

/* ------------------------------------------------ clearing the brand --- */
click(w, doc.querySelector('[data-brand-pick="homa"]'));
await new Promise((r) => setTimeout(r, 500));
ck('pressing the active brand returns to the full catalog',
   doc.querySelectorAll('.product-card').length === TOTAL);
ck('the preference is cleared', w.localStorage.getItem('axia-brand') === null);
ck('the AXIASOFT mark is restored',
   doc.querySelector('#brand-mark img').getAttribute('src') === '/brand/axiasoft-original.webp');
ck('the wordmark returns', doc.querySelector('#brand-wordmark').hidden === false);
ck('the brand attribute is removed', !doc.documentElement.hasAttribute('data-brand'));

/* --------------------------------------- the header logo goes home -------
   A visitor who picks Homa and then presses the header logo expects the
   AXIASOFT mark back. The link points at '#/' and nothing ever cleared the
   brand on that route, so the hash changed, the home page rendered, and the
   Homa logo simply stayed in the header.

   Two ways in are covered because they fail for different reasons: choosing
   the brand from the catalog, and arriving with one already stored.
   ------------------------------------------------------------------------ */
const picked = await boot('#/products');
click(picked.w, picked.doc.querySelector('[data-brand-pick="homa"]'));
await new Promise((r) => setTimeout(r, 400));
/* The brand is "running" when its name and accent are applied. With no artwork
   to swap in, the header mark is no longer the signal — the name is. */
ck('the brand is running before the logo is pressed',
   picked.doc.querySelector('#brand-name').textContent.trim() === 'هما' &&
   picked.doc.querySelector('#brand-name').hidden === false,
   picked.doc.querySelector('#brand-name').textContent);
ck('its accent reaches the page',
   picked.doc.documentElement.style.getPropertyValue('--brand-accent') === '#1e5fa6',
   picked.doc.documentElement.style.getPropertyValue('--brand-accent'));

click(picked.w, picked.doc.querySelector('#brand-link'));
await new Promise((r) => setTimeout(r, 500));
ck('pressing the header logo restores the AXIASOFT mark',
   picked.doc.querySelector('#brand-mark img').getAttribute('src') === '/brand/axiasoft-original.webp',
   picked.doc.querySelector('#brand-mark img').getAttribute('src'));
ck('the brand attribute is gone', !picked.doc.documentElement.hasAttribute('data-brand'),
   picked.doc.documentElement.getAttribute('data-brand'));
ck('the stored choice is dropped, so a reload stays AXIASOFT',
   picked.w.localStorage.getItem('axia-brand') === null,
   picked.w.localStorage.getItem('axia-brand'));
ck('the AXIASOFT wordmark comes back',
   picked.doc.querySelector('#brand-wordmark').hidden === false);
ck('the title is still the site name after clearing a brand',
   picked.doc.title === 'آکسیاسافت', picked.doc.title);
ck('pressing the logo still lands on the home page',
   picked.w.location.hash === '#/' || picked.w.location.hash === '',
   picked.w.location.hash);

/* A returning visitor: the choice was stored on an earlier visit, so the very
   first render already shows that brand. */
const returning = await boot('#/products', 'fa', 'mino');
ck('a stored brand is running on arrival',
   returning.doc.querySelector('#brand-name').textContent.trim() === 'مینو',
   returning.doc.querySelector('#brand-name').textContent);
click(returning.w, returning.doc.querySelector('#brand-link'));
await new Promise((r) => setTimeout(r, 500));
ck('a returning visitor can also press the logo to get AXIASOFT back',
   returning.doc.querySelector('#brand-mark img').getAttribute('src') === '/brand/axiasoft-original.webp');

/* The home page is the AXIASOFT studio page, so arriving there drops a product
   brand. Without this the header could show Homa above AXIASOFT's own hero. */
const homeWithBrand = await boot('#/', 'fa', 'homa');
ck('the home page does not wear a product brand',
   homeWithBrand.doc.querySelector('#brand-mark img').getAttribute('src') === '/brand/axiasoft-original.webp',
   homeWithBrand.doc.querySelector('#brand-mark img').getAttribute('src'));

/* With no brand running the link must keep doing its ordinary job. */
const plain = await boot('#/products');
click(plain.w, plain.doc.querySelector('#brand-link'));
await new Promise((r) => setTimeout(r, 400));
ck('with no brand active the header logo still navigates home',
   plain.w.location.hash === '#/', plain.w.location.hash);

/* ------------------------------------------------ a second language ----- */
const english = await boot('#/products', 'en');
ck('the english page still offers four brands',
   picks(english.doc).length === 4, String(picks(english.doc).length));
ck('brand names switch to English',
   picks(english.doc).map((x) => x.querySelector('strong').textContent).join('·') === 'Arya·Ersha·Mino·Homa',
   picks(english.doc).map((x) => x.querySelector('strong').textContent).join('·'));
click(english.w, english.doc.querySelector('[data-brand-pick="mino"]'));
await new Promise((r) => setTimeout(r, 400));
/* Round 52: the English site names itself 'AxiaSoft' and does not take the
   brand's name into the tab. The wordmark and the eyebrow still switch. */
ck('an English visitor gets the English site name in the title',
   english.doc.title === 'AxiaSoft', english.doc.title);

/* ------------------------------------------------ the admin uploader --- */
const adminHtml = read('admin/index.html');
const adminDom = new JSDOM(adminHtml, {
  runScripts: 'outside-only', url: 'https://x.test/AxiaPlatform/admin/', pretendToBeVisual: true,
});
const aw = adminDom.window;
const adminErrors = [];
aw.addEventListener('error', (e) => adminErrors.push(String(e.message)));
aw.localStorage.setItem('axia-lang', 'en');
aw.fetch = async (url) => {
  const u = String(url);
  let body = {};
  if (u.includes('/api/me')) body = { user: { id: 1, name: 'Admin', email: 'a@b.test', role: 'admin', admin_role: 'owner', permissions: ['support','customers','sales','catalog','content','activity','admins'] }, csrf: 'tok' };
  else if (u.includes('/api/admin/overview')) body = { orders: [], products: [], tickets: [], refunds: [], users: [] };
  else if (u.includes('/api/admin/products')) body = { products: [] };
  /* The product form files a product under one of the operator's categories, so
     it needs the settings document. Without it the console correctly refuses to
     open the form and says why, which is what this stub used to trigger. */
  else if (u.includes('/api/admin/settings')) body = { settings: { categories: [
    { id: 'websites', name: 'Websites', nameFa: 'وب‌سایت‌ها' },
    { id: 'applications', name: 'Applications', nameFa: 'اپلیکیشن‌ها' },
  ] } };
  else if (u.includes('/api/admin/articles')) body = { articles: [] };
  return { ok: true, status: 200, headers: { get: () => null }, json: async () => body };
};
aw.matchMedia = aw.matchMedia || (() => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
aw.eval(read('admin/admin.js'));
await new Promise((r) => setTimeout(r, 900));
ck('the admin console boots', adminErrors.length === 0, adminErrors.slice(0, 2).join('|'));
const addBtn = adminDom.window.document.querySelector('[data-act="new-product"]');
ck('the add-product action is available', !!addBtn);
click(aw, addBtn);
await new Promise((r) => setTimeout(r, 400));
const adoc = aw.document;
const uploader = adoc.querySelector('[data-cover-uploader]');
ck('the product form has a cover uploader', !!uploader);
ck('the file picker accepts image types only',
   (uploader?.querySelector('[data-cover-file]')?.getAttribute('accept') || '').includes('image/png'),
   uploader?.querySelector('[data-cover-file]')?.getAttribute('accept'));
ck('the uploader keeps a hidden field the form can read',
   !!uploader?.querySelector('input[name="cover_image"]'));
// The note that camera metadata is stripped sits under the field, which is a
// sibling of the uploader rather than part of it.
ck('it explains that metadata is stripped',
   /metadata/i.test(adoc.querySelector('[data-form="product"]')?.textContent || ''));
ck('no cover is shown before one is chosen',
   /No cover image/i.test(uploader?.querySelector('.cover-empty')?.textContent || ''));
ck('the remove action starts hidden',
   uploader?.querySelector('[data-cover-clear]')?.hasAttribute('hidden') === true);

console.log(`\n== ${pass}/${pass + fail} brand and upload checks passed ==`);
process.exit(fail ? 1 : 0);
