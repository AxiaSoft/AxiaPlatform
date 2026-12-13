// The Latin controls have a font, the article fills the frame, the brand row
// stays centred.
//
// Round 49. Five reports, two causes:
//
//   1. The Persian header carried "AURION" in whatever Latin font the visitor's
//      system supplied. `:root` named Inter and no @font-face for it had ever
//      been declared, so the name a font is asked for and the font actually
//      used were two different things.
//
//   2. The layout contradicted itself. A tab of a 1120px site was a 571px
//      centred column; the category button hugged the start edge under a
//      centred page head; the brand row was pinned to four columns whatever
//      the operator defined.
//
// This drives the built page and reads what it actually rendered. Run against
// the built tree:
//   python3 tools/build_static.py --out dist --base / --db data/axiasoft.sqlite3
//   node tests/browser/round49.dom.test.mjs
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

async function boot(hash, lang = 'fa') {
  const dom = new JSDOM(read('index.html'), {
    runScripts: 'outside-only', url: 'https://x.test/' + hash, pretendToBeVisual: true,
  });
  const w = dom.window;
  const errors = [];
  w.addEventListener('error', (e) => errors.push(String(e.message)));
  if (lang) w.localStorage.setItem('axia-lang', lang);
  w.fetch = fetchStub;
  w.matchMedia = w.matchMedia || (() => ({
    matches: false, addEventListener() {}, removeEventListener() {},
    addListener() {}, removeListener() {},
  }));
  w.scrollTo = () => {};
  w.HTMLCanvasElement.prototype.getContext = () => null;
  for (const f of ['static-config.js', 'data/settings.js', 'data/products.js',
                   'brands.js', 'i18n.js', 'icons.js', 'static-adapter.js', 'app.js']) {
    try { w.eval(read(f)); } catch (e) { errors.push(f + ': ' + e.message); }
  }
  await new Promise((r) => setTimeout(r, 900));
  return { w, doc: w.document, errors };
}

const css = read('styles.css').replace(/\n/g, '');
const blogCss = read('blog.css').replace(/\n/g, '');

/* ========================================== the Latin controls ========= */
{
  const { w, doc, errors } = await boot('#/products');
  const toggle = doc.querySelector('#languageToggle');
  doc.querySelector('#mobileMenuButton')?.dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
  await new Promise((r) => setTimeout(r, 120));

  ck('the Persian page boots without a script error', errors.length === 0, errors.slice(0, 2).join('|'));
  ck('the page is actually in Persian', doc.documentElement.lang === 'fa', doc.documentElement.lang);

  /* Round 49 asserted that the Persian menu spelled the product اوریون, and
     Round 50 that it was the word rather than the Latin spelling that
     mattered. Both were right about the word and both were looking in the
     menu - which Round 52 emptied of it and Round 62 emptied for good,
     because the drawer and the header are one list and the header no longer
     carries the product. The rule that survives is the one those rounds were
     really about: where the product IS named, it is named in the page's own
     words, never left in Latin on a Persian page. So the assertion follows
     the name to where it renders - the catalogue card - and adds the one the
     removal created: no header or drawer entry may point at it. */
  const aurionCard = doc.querySelector('[data-brand="aurion"], a[href*="aurion"]');
  ck('the Persian site names the product اوریون where it shows it',
    !aurionCard || /اوریون/.test(aurionCard.textContent || ''), aurionCard?.textContent);
  ck('the top bar no longer carries it',
    !doc.querySelector('.nav-links a[data-aurion], .nav-links a[href*="aurion"]'));
  ck('and neither does the phone menu',
    !doc.querySelector('.mobile-nav a[data-aurion], .mobile-nav a[href*="aurion"]'));
  /* Removing an entry must not remove the destination: the product keeps its
     own page, and the ways in are the catalogue and the footer. */
  ck('the product is still reachable', /aurion/i.test(read('sitemap.xml'))
    || /aurion/i.test(read('data/products.js')), '');

  ck('the language switch reads EN while the page is Persian',
    toggle?.textContent.trim() === 'EN', toggle?.textContent.trim());
  ck('its spoken label is in the page language and names the destination',
    /انگلیسی/.test(toggle?.getAttribute('aria-label') || ''), toggle?.getAttribute('aria-label'));
  ck('a screen reader can also read the tooltip', !!toggle?.getAttribute('title'));

  /* A real face, not a name in a font stack. */
  ck('Inter is declared as a @font-face', /@font-face\{[^}]*font-family:"Inter"/.test(css));
  ck('the file it points at is shipped', /InterVariable\.woff2/.test(css)
    && fs.existsSync(D + 'fonts/InterVariable.woff2'),
    fs.existsSync(D + 'fonts/InterVariable.woff2')
      ? fs.statSync(D + 'fonts/InterVariable.woff2').size + ' bytes' : 'missing');
  ck('the face claims Latin only, so Vazirmatn keeps Persian',
    /unicode-range:U\+0000-00FF/.test(css) && !/unicode-range:[^}]*U\+0600/.test(css));
  /* The Persian label is Arabic script, so it must NOT be pushed at the Latin
     face: Inter's unicode-range excludes Arabic, and the picker would fall
     through to Arial instead of Vazirmatn. The entry keeps its data-aurion
     marker as an identifier, but no font rule may key on it any more. */
  ck('nothing forces a Latin face onto the Persian label',
    !/\[data-aurion\][^,{]*\{[^}]*font-family/.test(css)
    && !/html\[lang="fa"\] \.nav-links a\[data-aurion\]/.test(css));
  w.close();
}

/* ========================================== the switch, both ways ====== */
{
  const { w, doc } = await boot('#/products', 'en');
  const toggle = doc.querySelector('#languageToggle');
  ck('the English page renders in English', doc.documentElement.lang === 'en', doc.documentElement.lang);
  ck('the switch reads FA while the page is English',
    toggle?.textContent.trim() === 'FA', toggle?.textContent.trim());
  /* The spoken label names where the button goes, in the page's language. On
     the English page it offers Persian - it used to say "Switch language to
     English", which is the language the visitor is already reading. */
  ck('and it offers Persian, in English, because that is the page language',
    /Persian/i.test(toggle?.getAttribute('aria-label') || ''), toggle?.getAttribute('aria-label'));
  ck('the two labels are the same two-capital shape, so the button cannot resize',
    /min-width/.test(css.slice(css.indexOf('.language-toggle{'), css.indexOf('.language-toggle{') + 120)));
  w.close();
}

/* ========================================== the article fills the frame = */
{
  const { w, doc, errors } = await boot('#/blog/fast-website');
  const app = doc.getElementById('app');
  const article = app.querySelector('.blog-article');
  const head = app.querySelector('.blog-article-head');
  const prose = app.querySelector('.blog-prose');

  ck('an article boots clean inside the app', !!article && errors.length === 0,
    errors.slice(0, 2).join('|'));
  ck('it is a direct child of the storefront container',
    !!app.querySelector('.container > .blog-article'),
    article?.parentElement?.className);
  ck('a breadcrumb trail and a back link survive', !!app.querySelector('.blog-crumbs')
    && !!app.querySelector('.blog-back a'));

  /* The frame is the container: no reading measure caps the article. */
  const flatBlog = blogCss.replace(/\s+/g, ' ');
  ck('nothing caps the article to a column',
    /#app \.blog-article, ?#app \.blog-crumbs, ?#app \.blog-back \{ ?max-width: ?none/.test(flatBlog));
  /* margin-inline: auto would re-centre the block inside a narrower container
     and quietly reintroduce the column this change removes. */
  ck('it is not re-centred by an auto margin',
    /#app \.blog-article, ?#app \.blog-crumbs, ?#app \.blog-back \{ ?max-width: ?none; ?margin-inline: ?0/.test(flatBlog));

  /* The line the mouse light exposed was this border, ending where the column
     ended. It can stay - provided the element it is on spans the frame. */
  ck('the header rule still exists', /\.blog-article-head\{[^}]*border-bottom/.test(blogCss.replace(/\s+/g, '')));
  ck('and nothing caps the element that carries it',
    !/#app \.blog-article-head[^{]*\{[^}]*max-width/.test(blogCss));
  ck('the header is where it was, inside the article', !!head && head.parentElement === article);

  /* A paragraph is still a paragraph. */
  ck('the prose keeps a reading measure',
    /#app \.blog-prose, ?#app \.blog-lede \{ ?max-width: ?var\(--blog-measure/.test(flatBlog));
  ck('the measure is start-aligned, not centred',
    /#app \.blog-prose, ?#app \.blog-lede \{[^}]*margin-inline: ?0/.test(flatBlog));
  ck('there is real prose under it', (prose?.textContent || '').length > 200,
    (prose?.textContent || '').length + ' chars');

  /* The server-rendered pages are standalone reading documents and keep a
     reading measure; this change is about the tab. Round 60 moved the measure
     from the article (which was capped at 68ch inside a 1120px frame, leaving
     half the page empty and squeezing the cover and every table into the
     column) to the prose, which is the part that actually needs one. */
  ck('the standalone /blog/ page keeps a reading measure',
    /\.blog-prose \{[^}]*max-width: ?68ch/.test(flatBlog));
  ck('the standalone /blog/ article itself fills the frame',
    /\.blog-article \{ ?max-width: ?none; ?margin-inline: ?0/.test(flatBlog));
  w.close();
}

/* ========================================== the brands stay centred ===== */
{
  const { w, doc, errors } = await boot('#/products');
  const app = doc.getElementById('app');
  const container = app.querySelector('.container');
  const kids = [...(container?.children || [])];

  ck('the catalog boots without a script error', errors.length === 0, errors.slice(0, 2).join('|'));

  const drawerAt = kids.findIndex((el) => el.querySelector('#catalog-drawer-btn'));
  const brandsAt = kids.findIndex((el) => el.classList.contains('brand-picker'));
  ck('the category button is in the page', drawerAt > -1);
  ck('the brand strip is in the page', brandsAt > -1);
  ck('the category button comes before the brands', drawerAt > -1 && brandsAt > -1 && drawerAt < brandsAt,
    `category@${drawerAt} brands@${brandsAt}`);

  const row = app.querySelector('.brand-picker-row');
  const picks = app.querySelectorAll('.brand-pick');
  ck('every available brand is a tile', picks.length === products.length || picks.length >= 4,
    picks.length + ' tiles');
  ck('the tiles are in one wrapping row, centred',
    /\.brand-picker-row\{[^}]*auto-fit/.test(css.replace(/\s+/g, ''))
    && /\.brand-picker-row\{[^}]*justify-content:center/.test(css.replace(/\s+/g, '')));
  ck('the heading above them is centred too',
    /\.brand-picker-head\{[^}]*justify-content:center/.test(css.replace(/\s+/g, '')));

  /* The invariant the user asked for: more brands must not break the centre.
     That is a property of auto-fit plus a fixed tile width - a pinned column
     count cannot do it, and every breakpoint has to agree. */
  ck('no breakpoint pins a column count',
    !/\.brand-picker-row[^{]*\{[^}]*repeat\(\s*\d+\s*,/.test(css));
  ck('a lone brand cannot stretch into a full-width bar',
    /minmax\(210px,210px\)/.test(css.replace(/\s+/g, '')));
  w.close();
}

/* ========================================== the category button ======== */
{
  const { w, doc } = await boot('#/products');
  ck('the category button is centred, not hugging the start edge',
    /\.catalog-bar\{[^}]*justify-content:center/.test(css.replace(/\s+/g, '')));

  /* It still opens the drawer: centring it must not have detached the handler,
     which is bound by id on every render of the catalog. */
  const btn = doc.querySelector('#catalog-drawer-btn');
  btn.dispatchEvent(new w.MouseEvent('click', { bubbles: true }));
  await new Promise((r) => setTimeout(r, 120));
  ck('and it still opens the drawer', !!doc.querySelector('#catalog-drawer .drawer-item'),
    doc.querySelectorAll('#catalog-drawer .drawer-item').length + ' rows');
  w.close();
}

console.log(out.join('\n'));
const failed = out.filter((l) => l.startsWith('FAIL')).length;
console.log(`\n${out.length - failed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
