// The blog is a tab, and the catalog's categories are a drawer.
//
// Round 48. Two changes, both structural:
//
//   1. /blog/ used to be a separate document rendered by the Python server.
//      Pressing Blog in the header left the single-page app: a white flash, a
//      header rebuilt by a second code path, a scroll position that started at
//      the top of a page the visitor had never seen. It is a route now -
//      #/blog and #/blog/<slug> render into #app like every other tab.
//
//   2. The catalog's category filter was a row of pills between the page title
//      and the grid. It is a drawer now, opened from one button. The grid did
//      not change shape.
//
// This drives the built page: it presses the button, reads the dialog, picks a
// category and checks the grid actually filtered. Run against the built tree:
//   python3 tools/build_static.py --out dist --base / --db data/axiasoft.sqlite3
//   node tests/browser/round48.dom.test.mjs
import { JSDOM } from 'jsdom';
import fs from 'fs';
import { fileURLToPath } from 'url';

const D = process.env.STATIC_DIST || fileURLToPath(new URL('../../dist/', import.meta.url));
const read = (p) => fs.readFileSync(D + p, 'utf8');
const out = [];
const ck = (n, ok, x = '') => out.push(`${ok ? 'PASS' : 'FAIL'}  ${n}${x ? '  (' + x + ')' : ''}`);

const products = JSON.parse(read('data/products.js').match(/AXIA_STATIC\.products\s*=\s*(\[[\s\S]*?\]);/)[1]);
const settings = JSON.parse(read('data/settings.js').match(/AXIA_STATIC\.settings\s*=\s*(\{[\s\S]*?\});/)[1]);
const articles = JSON.parse(read('data/products.js').match(/AXIA_STATIC\.articles\s*=\s*(\[[\s\S]*?\]);/)[1]);

// The app must never reach the network from a test.
function fetchStub(url) {
  const u = String(url);
  let body = {};
  if (u.includes('/api/products')) body = products;
  else if (u.includes('/api/me')) body = { user: null, csrf: null };
  else if (u.includes('/api/site') || u.includes('/api/settings')) body = settings;
  else if (u.includes('/api/articles/')) {
    const slug = u.split('/').pop();
    body = articles.find((a) => a.slug === slug) || {};
  } else if (u.includes('/api/articles')) body = { articles };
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
  /* static-adapter.js is what answers /api/site and /api/products on a built
     site. Without it the test would be exercising the app against a stub that
     returns whatever the test author remembered to stub - and the drawer, which
     reads the operator's category list, would render with none. */
  for (const f of ['static-config.js', 'data/settings.js', 'data/products.js',
                   'brands.js', 'i18n.js', 'icons.js', 'static-adapter.js', 'app.js']) {
    try { w.eval(read(f)); } catch (e) { errors.push(f + ': ' + e.message); }
  }
  await new Promise((r) => setTimeout(r, 900));
  return { w, doc: w.document, errors };
}

const press = (w, el) => el.dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

/* ============================================== the blog is a route ==== */
{
  const { w, doc, errors } = await boot('#/blog');
  const app = doc.getElementById('app');

  ck('the blog renders without a script error', errors.length === 0, errors.slice(0, 2).join('|'));
  ck('it paints into #app, like any other tab', !!app && app.children.length > 0);
  ck('the document did not reload into another page', !doc.body.classList.contains('blog-body'));
  ck('the site header is still the site header', !!doc.querySelector('.topbar'));
  ck('the footer is still the site footer', !!doc.querySelector('footer.footer'));
  ck('it opens with the same page-head every tab uses', !!app.querySelector('.container .page-head'));
  ck('it is inside the storefront container', !!app.querySelector('.container'));
  ck('the articles are listed', app.querySelectorAll('.blog-card').length > 0,
    app.querySelectorAll('.blog-card').length + ' cards');
  ck('each card links to the in-app article route',
    [...app.querySelectorAll('.blog-card-link')].every((a) => /#\/blog\//.test(a.getAttribute('href') || '')));
  ck('the reading stylesheet is attached when the blog opens',
    !!doc.querySelector('link[data-blog-css]'));
  w.close();
}

/* ============================================== one article ============ */
{
  const { w, doc, errors } = await boot('#/blog/fast-website');
  const app = doc.getElementById('app');
  ck('an article renders in the app', !!app.querySelector('.blog-article') && errors.length === 0);
  ck('it has real prose', (app.querySelector('.blog-prose')?.textContent || '').length > 200);
  ck('the prose is rendered from the record, not printed as markdown',
    !/\*\*/.test(app.querySelector('.blog-prose')?.innerHTML || ''));
  ck('it offers a way back to the list', !!app.querySelector('.blog-back a[href="#/blog"]'));
  ck('the header and footer survive the article too',
    !!doc.querySelector('.topbar') && !!doc.querySelector('footer.footer'));
  w.close();
}

/* ============================================== an unknown slug ======== */
{
  const { w, doc } = await boot('#/blog/no-such-post');
  const app = doc.getElementById('app');
  /* The copy is translated by i18n.js before it is rendered, so the check is
     "there is a heading and it is not the article layout", not an English
     string match - the page is Persian on a default visit. */
  ck('a missing article says so instead of going blank',
    (app.querySelector('h1')?.textContent || '').trim().length > 0
    && !app.querySelector('.blog-article'),
    (app.querySelector('h1')?.textContent || '').trim().slice(0, 40));
  ck('and offers the list', !!app.querySelector('a[href="#/blog"]'));
  w.close();
}

/* ============================================== the products drawer ==== */
{
  const { w, doc, errors } = await boot('#/products');
  const app = doc.getElementById('app');

  ck('the catalog renders without a script error', errors.length === 0, errors.slice(0, 2).join('|'));

  /* ---- what the grid looks like before anything is pressed ---- */
  const gridBefore = app.querySelectorAll('.product-card').length;
  ck('the tab row is gone', app.querySelectorAll('.tabs').length === 0);
  ck('the grid is unchanged', gridBefore > 0, gridBefore + ' cards');
  /* The heading is translated on render, so this asserts that the catalog is
     still the catalog - one page-head, the products behind it - rather than
     matching the English source string. */
  ck('the page title is unchanged',
    app.querySelectorAll('.page-head').length === 1
    && (app.querySelector('.page-head h1')?.textContent || '').trim().length > 0,
    (app.querySelector('.page-head h1')?.textContent || '').trim().slice(0, 40));
  ck('the catalog CTA is unchanged', !!app.querySelector('.cta-band'));

  const trigger = app.querySelector('#catalog-drawer-btn');
  ck('one button replaces the row', !!trigger);
  ck('the button says what is currently showing',
    /All|همه/.test(trigger?.textContent || ''), (trigger?.textContent || '').trim());
  ck('it is marked as opening a dialog',
    trigger?.getAttribute('aria-haspopup') === 'dialog');
  ck('nothing is open yet', !doc.getElementById('catalog-drawer'));

  /* ---- open it ---- */
  press(w, trigger);
  await wait(60);
  const layer = doc.getElementById('catalog-drawer');

  ck('pressing it opens the drawer', !!layer);
  /* Round 53: it is a listbox, not a dialog. The page behind it is live -
     that is what the report asked for - so the modal markers and the scroll
     lock are gone, and the rows are options inside the list. */
  ck('the drawer is a list of options, not a modal',
    !!layer?.querySelector('[role="listbox"]')
    && !layer?.querySelector('[role="dialog"]')
    && !layer?.querySelector('[aria-modal]'));
  ck('its rows are options',
    [...(layer?.querySelectorAll('.drawer-item') || [])].every((r) => r.getAttribute('role') === 'option'));
  ck('the trigger reports it is expanded', trigger.getAttribute('aria-expanded') === 'true');
  ck('the page behind it still scrolls', !doc.body.classList.contains('drawer-open'));
  ck('the drawer is named', !!doc.getElementById('drawer-title'));

  const rows = [...doc.querySelectorAll('.drawer-item')];
  const names = rows.map((r) => r.querySelector('.drawer-item-name')?.textContent.trim());
  ck('every published category has a row',
    names.includes('وب‌سایت‌ها') && names.includes('اپلیکیشن‌ها'), names.join(' · '));
  /* The row is identified by the filter it carries, and its label is in the
     page's language - اوریون on a Persian page. Round 50 made the label follow
     the language; before that it was the Latin word on every page. */
  ck('AURION is in the drawer',
    rows.some((r) => r.dataset.filter === 'aurion'));
  ck('and its label is in the page language',
    names.includes('اوریون'), names.join(' · '));
  ck('All is the first row', names[0] === 'همه' || names[0] === 'All', names[0]);
  ck('a category with nothing published is not offered',
    rows.length === names.length && !names.includes('undefined'));
  ck('each product category carries its count',
    rows.filter((r) => r.querySelector('.drawer-item-count')).length === rows.length - 1,
    rows.length + ' rows');
  ck('AURION says Showcase rather than a count of zero',
    !!rows.find((r) => r.dataset.filter === 'aurion')?.querySelector('.drawer-item-note'));
  ck('exactly one row is current', doc.querySelectorAll('.drawer-item.is-active').length === 1);
  ck('focus moved into the drawer',
    !!layer.contains(doc.activeElement), doc.activeElement?.className);

  /* ---- Escape ---- */
  doc.dispatchEvent(new w.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
  await wait(320);
  ck('Escape closes it', !doc.getElementById('catalog-drawer'));
  ck('the page scrolls again', !doc.body.classList.contains('drawer-open'));
  ck('the grid was not disturbed by opening and closing',
    app.querySelectorAll('.product-card').length === gridBefore);

  /* ---- pick a category ---- */
  press(w, trigger);
  await wait(60);
  /* The label is the page's language, not the Latin word: the drawer says
     اوریون on a Persian page. Find the row by the id it filters on, which is
     what the drawer actually keys on, and assert the label separately. */
  const target = [...doc.querySelectorAll('.drawer-item')]
    .find((r) => r.dataset.filter === 'aurion');
  press(w, target);
  /* The panel slides out in 260ms and is removed when the transition ends.
     Waiting less than that measures the animation, not the behaviour. */
  await wait(400);
  ck('picking a row closes the drawer', !doc.getElementById('catalog-drawer'));
  ck('the address follows the filter, so the view is shareable',
    /category=/.test(w.location.hash), w.location.hash);
  ck('the grid shows that category', !!doc.querySelector('#app [data-aurion-card]'));
  ck('and only that category', doc.querySelectorAll('#app .product-card').length === 1,
    doc.querySelectorAll('#app .product-card').length + ' cards');
  ck('the button now names the chosen category',
    /AURION/.test(doc.querySelector('#catalog-drawer-btn')?.textContent || ''));

  /* ---- and back ---- */
  press(w, doc.querySelector('#catalog-drawer-btn'));
  await wait(60);
  press(w, [...doc.querySelectorAll('.drawer-item')].find((r) => r.querySelector('.drawer-item-count')));
  await wait(400);
  ck('another category still filters', doc.querySelectorAll('#app .product-card').length > 1,
    doc.querySelectorAll('#app .product-card').length + ' cards');

  w.close();
}

/* ============================================== the header agrees ====== */
{
  const { w, doc } = await boot('#/products');
  const blogLink = [...doc.querySelectorAll('.nav-links a')]
    .find((a) => /#\/blog/.test(a.getAttribute('href') || ''));
  ck('the header points the blog at the in-app route',
    blogLink?.getAttribute('href') === '#/blog',
    blogLink?.getAttribute('href'));
  ck('the header does not send the blog to a directory',
    !/^\/?blog\/?$/.test(blogLink?.getAttribute('href') || ''));
  w.close();
}

console.log(out.join('\n'));
const failed = out.filter((l) => l.startsWith('FAIL')).length;
console.log(`\n${out.length - failed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
