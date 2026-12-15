// Round 62, the console: the parts a screenshot would not catch.
//
// The nine things asked for in this round split into two kinds. Some are
// visible - a menu that matches the tabs, an icon that is not 300px wide - and
// some are only visible when you use them: a page that does not scroll, a list
// that collapses, a theme that repaints. This file drives the real console code
// in jsdom for the second kind.
//
//   node tests/browser/round62-admin.dom.test.mjs
//
import { JSDOM } from 'jsdom';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const PUB = path.join(ROOT, 'public');
const read = (p) => fs.readFileSync(path.join(PUB, p), 'utf8');

let pass = 0, fail = 0;
const ck = (name, ok, detail = '') => {
  ok ? pass++ : fail++;
  console.log(`${ok ? '  ok  ' : '  FAIL'}  ${name}${!ok && detail ? '  (' + detail + ')' : ''}`);
};

const OWNER = { id: 1, name: 'Owner', email: 'o@x.test', role: 'admin', admin_role: 'owner',
  permissions: ['database', 'activity', 'content', 'catalog', 'sales', 'customers', 'support', 'admins'] };

/* The settings document the Website tabs edit. Two brands and two questions is
   enough to prove the lists render and collapse; the real fixture lives in the
   server's defaults and is exercised by the Python suite. */
const SETTINGS = {
  default_theme: 'dark', occasion: 'none', occasion_strength: 'subtle',
  hero_title: 'T', hero_accent: 'A', hero_subtitle: 'S',
  brands: [
    { id: 'arya', name: 'Arya', nameFa: 'آریا', tagline: 't', taglineFa: 'ب',
      accent: '#1f5fa8', accentSoft: '#3f8ad8', mark: '', logo: '' },
    { id: 'homa', name: 'Homa', nameFa: 'هما', tagline: 't', taglineFa: 'ب',
      accent: '#1e5fa6', accentSoft: '#4d92d6', mark: '', logo: '' },
  ],
  faq: [
    { q: 'Does it trade?', qFa: 'آیا معامله می‌کند؟', a: 'No.', aFa: 'نه.' },
    { q: 'Is it live?', qFa: 'آیا فعال است؟', a: 'Soon.', aFa: 'به‌زودی.' },
  ],
  categories: [{ id: 'websites', name: 'Websites', nameFa: 'وب‌سایت' }],
};

const DB_PANEL = {
  engine: 'sqlite', engine_label: 'SQLite', dialect: 'sqlite', url: '', file_based: true,
  path: '/srv/axia/data/axiasoft.sqlite3', ok: true, version: 'SQLite 3.40.1',
  tables: ['users', 'products', 'orders', 'site_settings'],
  counts: { users: 12, products: 8, orders: 31, site_settings: 1 },
  missing: [], size_bytes: 126976, error: '',
  engines: [
    { id: 'sqlite', label: 'SQLite', ready: true, current: true, note: 'A file on this server.', install: null },
    { id: 'postgresql', label: 'PostgreSQL', ready: false, current: false, note: 'A server.', install: 'pip install psycopg' },
  ],
  switch: { already: false, engine: 'postgresql', steps: ['pip install psycopg', 'copy'], ready: false },
};

// A console page, booted the way the other .dom suites boot the storefront:
// outside-only scripts, a stubbed network, then the files in page order.
async function bootConsole(hash = '#dashboard', overrides = {}) {
  const dom = new JSDOM(read('admin/index.html'), {
    runScripts: 'outside-only',
    url: 'https://x.test/admin/' + hash,
    pretendToBeVisual: true,
  });
  const w = dom.window;
  const errors = [];
  w.addEventListener('error', (e) => errors.push(String(e.message)));

  w.fetch = (url) => {
    const u = String(url);
    let body = {};
    if (u.includes('/api/me')) body = { user: overrides.user || OWNER, csrf: 'c' };
    else if (u.includes('/api/admin/database')) body = overrides.db || DB_PANEL;
    else if (u.includes('/api/admin/overview')) {
      body = { counts: {}, orders: overrides.orders || [], products: [], tickets: [], settings: SETTINGS, demo: false };
    } else if (u.includes('/api/admin/settings')) {
      body = { settings: SETTINGS };
    }
    return Promise.resolve({
      ok: true, status: 200, headers: { get: () => null }, json: async () => body,
    });
  };
  w.matchMedia = w.matchMedia || (() => ({
    matches: false, addEventListener() {}, removeEventListener() {},
    addListener() {}, removeListener() {},
  }));
  w.scrollTo = () => {};

  for (const file of ['i18n.js', 'icons.js', 'brands.js', 'admin/admin.js']) {
    try { w.eval(read(file)); } catch (e) { errors.push('eval ' + file + ': ' + e.message); }
  }
  await new Promise((r) => setTimeout(r, 1400));
  return { w, doc: w.document, errors };
}

const settle = (ms = 350) => new Promise((r) => setTimeout(r, ms));

/* ------------------------------------------------------- the giant icon ---
   The report was "an extremely large icon" on the Administrators page. The
   cause was a missing default size: AXIA_ICON emits a viewBox with no width,
   and a viewBox-only SVG with no CSS size is 300x150. Every icon that sat
   somewhere without a size rule was gigantic, and 67 ICON() calls pass no
   class. jsdom has no layout engine, so what is checked here is the rule that
   gives them a size - the value itself is asserted in the Python suite. */
{
  const css = read('admin/admin.css').replace(/\/\*[\s\S]*?\*\//g, '');
  const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map((m) => ({
    sel: m[1].trim(), body: m[2],
  }));
  const base = rules.find((r) => r.sel === '.icon');
  ck('there is a default size for an icon', !!base,
     'no `.icon` rule: unsized icons default to 300x150');
  ck('the default is small enough to sit inline with text',
     !!base && /width:\s*(1[0-9]|2[0-4])px/.test(base.body), base && base.body);
  ck('the editor toolbar glyphs are sized too',
     rules.some((r) => r.sel === '.rte-btn .rte-icon' && /width:/.test(r.body)));
}

/* ------------------------------------------------ the page does not scroll
   The layout half is in the Python suite (it reads the CSS). This is the part
   that needs the DOM: the console still builds a working shell around it. */
{
  const { doc, errors } = await bootConsole('#dashboard');
  ck('the console boots', !!doc.querySelector('.admin-shell'), errors.join(' | '));
  ck('the content column exists', !!doc.querySelector('.content#pageContent'));
  ck('the sidebar is outside the scrolling column',
     !doc.querySelector('.content').contains(doc.querySelector('.sidebar')));
  ck('the top bar is outside the scrolling column',
     !doc.querySelector('.content').contains(doc.querySelector('.topbar')));
}

/* ---------------------------------------------------------- hamburger parity
   The header and the phone drawer must be the same list. It is asserted in the
   source in the Python suite; here the drawer is actually built and counted. */
{
  const dom = new JSDOM(read('index.html'), {
    runScripts: 'outside-only', url: 'https://x.test/', pretendToBeVisual: true,
  });
  const w = dom.window;
  w.fetch = () => Promise.resolve({
    ok: true, status: 200, headers: { get: () => null },
    json: async () => ({ products: [], settings: {} }),
  });
  w.matchMedia = w.matchMedia || (() => ({
    matches: false, addEventListener() {}, removeEventListener() {},
    addListener() {}, removeListener() {},
  }));
  w.scrollTo = () => {};
  for (const f of ['brands.js', 'i18n.js', 'app.js']) {
    try { w.eval(read(f)); } catch (e) { /* a missing snapshot is fine here */ }
  }
  await new Promise((r) => setTimeout(r, 1300));
  const doc = w.document;
  const tabs = doc.querySelectorAll('.nav-links a');
  const button = doc.querySelector('#mobileMenuButton');
  let drawerRows = 0;
  if (button) {
    button.dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
    await new Promise((r) => setTimeout(r, 200));
    drawerRows = doc.querySelectorAll('.mobile-nav a').length;
  }
  ck('the header has its tabs', tabs.length > 0, String(tabs.length));
  ck('the phone menu opens', drawerRows > 0, String(drawerRows));
  ck('the phone menu has exactly as many entries as the tabs',
     drawerRows === tabs.length, `drawer ${drawerRows}, tabs ${tabs.length}`);
}

/* ------------------------------------------------------ the database panel -- */
{
  const { doc, errors } = await bootConsole('#database');
  await settle();
  const c = doc.querySelector('#pageContent');
  ck('the database page renders', (c.querySelector('h1') || {}).textContent === 'Database',
     errors.join(' | '));
  ck('it lists a row per table', c.querySelectorAll('.data-table tbody tr').length === 4);
  ck('it shows one card per engine', c.querySelectorAll('.engine-card').length === 2);
  ck('the engine in use is marked',
     (c.querySelector('.engine-card.is-current .engine-head strong') || {}).textContent === 'SQLite');
  ck('the engine that needs installing is marked as such',
     c.querySelectorAll('.engine-card.is-missing').length === 1);
  ck('its content scrolls inside the panel, not the page',
     c.querySelectorAll('.scroll-region').length >= 2);
  /* Persian is this site's default language, so the panel is painted in
     Persian unless the visitor chose otherwise. The assertion is on the state
     the pill represents, not on the English word for it. */
  ck('the health of the database is stated',
     /Healthy|Needs attention|سالم|نیاز به بررسی/.test(
       (c.querySelector('.db-stat .pill') || {}).textContent || ''));
  ck('the file size is printed in units, not bytes',
     /KB|MB|B/.test([...c.querySelectorAll('.db-stat strong')].map((x) => x.textContent).join(' ')));
  ck('no undefined leaked into the panel', !/undefined|NaN/.test(c.innerHTML));
}

/* ------------------------------------------- an engine it cannot reach ----
   The panel must not hide an engine it cannot install; it must say so. */
{
  const { doc } = await bootConsole('#database', {
    db: { ...DB_PANEL, missing: ['articles'], ok: false },
  });
  await settle();
  const c = doc.querySelector('#pageContent');
  ck('a missing table is called out', /articles/.test(c.textContent),
     c.textContent.slice(0, 120));
  ck('the page does not claim to be healthy when a table is missing',
     !/Healthy|سالم/.test((c.querySelector('.db-stat .pill') || {}).textContent || ''));
}

/* -------------------------------------- the occasion picker actually picks -- */
async function sitePage(tab) {
  const { w, doc } = await bootConsole('#site');
  await settle();
  const btn = [...doc.querySelectorAll('[data-site-tab]')].find((b) => b.dataset.siteTab === tab);
  if (!btn) return { w, doc, panel: null };
  btn.dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
  await settle();
  return { w, doc, panel: doc.querySelector('.site-tab-body') };
}
{
  const { w, doc, panel } = await sitePage('appearance');
  ck('the Appearance tab exists', !!panel);
  const chips = panel ? panel.querySelectorAll('.occasion-chip') : [];
  ck('every occasion is offered', chips.length >= 16, String(chips.length));
  ck('one of them is the current choice',
     panel && panel.querySelectorAll('.occasion-chip.active').length === 1);
  const persian = [...chips].filter((c) => /Nowruz|Yalda|Ramadan|Christmas|Halloween/.test(c.textContent));
  ck('the Iranian and global occasions are both present', persian.length >= 5,
     String(persian.length));
  // Picking one must move the tick, without saving anything yet.
  const target = [...chips].find((c) => c.dataset.id === 'yalda');
  if (target) {
    target.dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
    await settle();
    const after = [...doc.querySelectorAll('.occasion-chip')].find((c) => c.dataset.id === 'yalda');
    ck('picking an occasion marks it', !!after && after.classList.contains('active'),
       after ? after.className : 'gone');
  } else {
    ck('the Yalda chip is there', false);
  }
}

/* ----------------------------------------------------------- brand rows ---- */
{
  const { w, doc, panel } = await sitePage('brands');
  const rows = panel ? panel.querySelectorAll('[data-brand-row]') : [];
  ck('the brands tab renders rows', rows.length > 0, String(rows.length));
  if (rows.length) {
    const first = rows[0];
    ck('a row starts collapsed or open, but with a toggle either way',
       !!first.querySelector('.row-toggle'));
    ck('the toggle says whether it is open',
       ['true', 'false'].includes(first.querySelector('.row-toggle').getAttribute('aria-expanded')));
    /* Opening a row re-renders the tab, so a node captured before the click
       is detached afterwards. The click is dispatched on the live node and
       the result is read back from the document. */
    const firstToggle = doc.querySelector('[data-brand-row] .row-toggle');
    const wasOpen = firstToggle.getAttribute('aria-expanded') === 'true';
    firstToggle.dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
    await settle();
    const afterToggle = doc.querySelector('[data-brand-row] .row-toggle');
    ck('the toggle flips its own state',
       afterToggle.getAttribute('aria-expanded') === String(!wasOpen),
       `was ${wasOpen}, now ${afterToggle.getAttribute('aria-expanded')}`);
    const visibleBodies = [...doc.querySelectorAll('[data-brand-row] .row-body')]
      .filter((b) => !b.hidden);
    ck('the body of an open row is visible', visibleBodies.length >= 1,
       String(visibleBodies.length));
    ck('one row opens at a time',
       doc.querySelectorAll('[data-brand-row].is-open').length <= 1,
       String(doc.querySelectorAll('[data-brand-row].is-open').length));
  }
}

/* --------------------------------------------------------------- the FAQ ---- */
{
  const { panel } = await sitePage('faq');
  ck('the questions tab renders', !!panel && !!panel.querySelector('[data-faq-row]'));
  if (panel) {
    const rows = panel.querySelectorAll('[data-faq-row]');
    const bodies = panel.querySelectorAll('[data-faq-row] .row-body');
    ck('each question row can collapse', bodies.length === rows.length,
       `${bodies.length} of ${rows.length}`);
  }
}

/* ------------------------------------------------- what the user is told ---- */
{
  const { doc } = await bootConsole('#database');
  await settle();
  const text = doc.querySelector('#pageContent').textContent;
  ck('the panel says switching engines is a restart',
     /restart|راه‌اندازی دوباره/.test(text), text.slice(0, 100));
  ck('the panel does not pretend to switch the engine itself',
     /never rewrites the live connection|خودبه‌خود بازنویسی نمی‌کند/.test(text), '');
}

/* Dashboard controls work on desktop and the chart exposes its values. */
{
 const { w, doc } = await bootConsole('#dashboard');
 const toggle=doc.querySelector('[data-act="toggle-nav"]');
 toggle.click();
 ck('desktop navigation closes',doc.querySelector('.admin-shell').classList.contains('nav-closed'));
 toggle.click();
 ck('desktop navigation opens',!doc.querySelector('.admin-shell').classList.contains('nav-closed'));
 const point=doc.querySelector('.chart-point');
 ck('chart has focusable points',!!point && point.getAttribute('tabindex')==='0');
 if(point){point.dispatchEvent(new w.MouseEvent('click',{bubbles:true}));
   ck('chart announces selected value',doc.querySelector('.chart-readout').textContent===point.dataset.chartLabel)}
}
{
 const {w,doc}=await bootConsole('#articles');
 const add=doc.querySelector('[data-act="new-article"]');
 ck('new article control is available',!!add);
 if(add){add.click();const form=doc.querySelector('[data-form="article"]');
   ck('document workspace renders before metadata',!!form && form.querySelector('.rte-page') && form.querySelector('.editor-metadata') && !!(form.querySelector('.rte-page').compareDocumentPosition(form.querySelector('.editor-metadata')) & w.Node.DOCUMENT_POSITION_FOLLOWING));
   ck('article surface is editable',form.querySelector('#articleBody')?.getAttribute('contenteditable')==='true');
 }
}

/* Editor header moves into and out of the persistent top bar. */
{
 const {w,doc}=await bootConsole('#articles');
 doc.querySelector('[data-act="new-article"]').click();
 await settle(30);
 ck('editor actions appear in main header',!!doc.querySelector('.topbar .editor-bar'));
 ck('editor actions are not in article body',!doc.querySelector('#pageContent .editor-bar'));
 ck('formatting ribbon is outside the scroll container',!!doc.querySelector('.workspace > .rte-toolbar')&&!doc.querySelector('#pageContent .rte-toolbar'));
 const surface=doc.querySelector('#articleBody');surface.innerHTML='<p>Editable content</p>';
 const p=surface.querySelector('p');p.dispatchEvent(new w.MouseEvent('mousedown',{bubbles:true}));
 doc.querySelector('[data-layout="right"]').click();
 ck('alignment applies to the selected block',surface.querySelector('.axia-layout')?.dataset.align==='right');
 const width=doc.querySelector('[data-layout-value="width"]');width.value='65';width.dispatchEvent(new w.Event('change',{bubbles:true}));
 ck('width applies to the selected block',surface.querySelector('.axia-layout')?.dataset.width==='65');

 doc.querySelector('[data-act="close-article"]').click();
 await settle(30);
 ck('main header is restored on editor exit',!doc.querySelector('.topbar .editor-bar')&&!doc.querySelector('.topbar.is-editing-article'));
}
{
 const order={id:51,number:'REQ-51',name:'Customer',email:'test@example.test',phone:'+123456789',product_title:'Site',description:'Full project details',requirements:'Another detail',status:'Submitted',created_at:'2026-01-01'};
 const {w,doc}=await bootConsole('#orders',{orders:[order]});
 doc.querySelector('[data-act="view-order"]').click();await settle(20);
 ck('order details open on page not modal',!!doc.querySelector('.order-detail-page')&&!doc.querySelector('.modal-backdrop'));
 ck('order page includes phone and project details',doc.querySelector('.order-detail-page').textContent.includes('+123456789')&&doc.querySelector('.order-detail-page').textContent.includes('Full project details'));
 doc.querySelector('[data-act="orders-back"]').click();
 ck('back returns to requests',!!doc.querySelector('[data-act="view-order"]'));
}

console.log(`\n== ${pass}/${pass + fail} round 62 console checks passed ==`);
process.exit(fail ? 1 : 0);
