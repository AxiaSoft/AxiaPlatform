// The rebuilt article page.
//
// Round 60. The user's report was that the article page was "very broken and
// jumbled". It was not broken markup - the tree was always valid, which is why
// round 59's renderer tests passed while the page still looked wrong. Two CSS
// decisions fought each other, and this file drives the built page to check
// that both are settled:
//
//   1. `.blog-prose table { display:block; overflow-x:auto }` turned every table
//      into a stack of ragged blocks and wrapped a scroller inside the
//      `.blog-table-wrap` scroller that was already there.
//   2. `.blog-article { max-width: 68ch }` inside a 1120px frame squeezed the
//      cover, the headline and every table into a reading column and left half
//      the page empty.
//
// It also checks the parts the rebuild added: the contents rail, the share row,
// the reading-progress hairline, and the related cards at the foot.
//
// Run against the built tree:
//   python3 tools/build_static.py --out dist --base / --db data/axiasoft.sqlite3
//   node tests/browser/round60.dom.test.mjs
import { JSDOM } from 'jsdom';
import fs from 'fs';
import { fileURLToPath } from 'url';

const D = process.env.STATIC_DIST || fileURLToPath(new URL('../../dist/', import.meta.url));
const read = (p) => fs.readFileSync(D + p, 'utf8');
const out = [];
const ck = (n, ok, x = '') => out.push(`${ok ? 'PASS' : 'FAIL'}  ${n}${x ? '  (' + x + ')' : ''}`);
const flat = (s) => String(s).replace(/\s+/g, ' ');

const blogCss = read('blog.css');
const articleUrl = 'blog/fast-website/index.html';
const article = read(articleUrl);
const enArticle = read('en/blog/fast-website/index.html');

/* ---------------------------------------------------------------- markup */
{
  const dom = new JSDOM(article);
  const doc = dom.window.document;
  const art = doc.querySelector('.blog-article');

  ck('the article page mounts', !!art);
  ck('the hero takes the frame', !!art.querySelector('.blog-article-hero'));
  ck('the reading page has no article cover', !art.querySelector('.blog-article-hero .blog-article-cover'));
  ck('the headline is inside the hero', !!art.querySelector('.blog-article-head h1'));
  ck('there is a byline', !!art.querySelector('.blog-byline'));

  const body = art.querySelector('.blog-article-body');
  ck('the body is a reading column plus a rail', !!body);
  ck('the prose is in the reading column', !!body.querySelector('.blog-article-main .blog-prose'));
  ck('the contents rail is a sibling, not a wrapper',
    !!body.querySelector('.blog-article-aside'));

  const toc = art.querySelectorAll('.blog-toc a');
  ck('the contents list is built from the headings', toc.length >= 3, toc.length + ' entries');
  const anchors = [...toc].map((a) => a.getAttribute('href'));
  ck('every contents link is an in-page anchor', anchors.every((h) => h.startsWith('#')),
    anchors.join(' '));
  ck('every contents anchor resolves to a heading that exists',
    anchors.every((h) => !!doc.getElementById(h.slice(1))), anchors.join(' '));

  const levels = [...toc].map((a) => a.className);
  ck('the first heading is top-level, not a nested item', levels[0].includes('lvl-2'),
    levels.join(' '));
  /* Nesting depends on the article's own outline. The two seeded posts are
     flat (every heading `##`, which renders as <h3>), so there is nothing to
     nest - the rule is checked against a constructed outline in the Python
     suite, which can build one. What must hold on any real page is that no
     entry is deeper than the rail can show. */
  ck('no contents entry is deeper than the rail draws',
    levels.every((c) => /lvl-[23]/.test(c)), levels.join(' '));

  ck('the share row is at the foot', !!art.querySelector('.blog-foot .blog-share'));
  ck('the share row links to X', !!art.querySelector('.blog-share a[href*="twitter.com"]'));
  ck('the share row links to LinkedIn', !!art.querySelector('.blog-share a[href*="linkedin.com"]'));
  ck('there is a copy-link button', !!art.querySelector('.blog-copy-link'));
  ck('the copy button carries the canonical url',
    (art.querySelector('.blog-copy-link')?.dataset.copy || '').includes('/blog/fast-website/'),
    art.querySelector('.blog-copy-link')?.dataset.copy || '');
  ck('the back link is at the foot',
    !!(art.querySelector('.blog-foot .blog-back a')?.getAttribute('href') || '').match(/\/blog\/$/));
  ck('the reading-progress hairline is present', !!doc.querySelector('.blog-progress span'));

  ck('there is no stray .blog-cta inside the article', !art.querySelector('.blog-cta'));
}

/* --------------------------------------------------------------- related */
{
  const dom = new JSDOM(article);
  const related = dom.window.document.querySelector('.blog-related');
  // With a single published article there is nothing to relate to, and an empty
  // section must not be drawn.
  const cards = dom.window.document.querySelectorAll('.blog-related .blog-card');
  ck('the related block is either filled or absent',
    !related || cards.length > 0, cards.length + ' cards');

  const en = new JSDOM(enArticle).window.document;
  const enLinks = [...en.querySelectorAll('.blog-related a')].map((a) => a.getAttribute('href'));
  ck('related cards on the English page stay in the English tree',
    enLinks.every((h) => h.includes('/en/blog/')), enLinks.join(' '));
}

/* ------------------------------------------------------------------ css */
{
  ck('the table is not a block box', !/\.blog-prose table \{[^}]*display: block/.test(blogCss));
  ck('the table declares itself a table',
    /\.blog-prose (\.blog-table-wrap )?table[^{]*\{[^}]*display: table/.test(flat(blogCss)));
  ck('only the wrapper scrolls',
    /\.blog-table-wrap \{[^}]*overflow-x: auto/.test(flat(blogCss)));

  ck('the article itself has no measure',
    /\.blog-article \{ max-width: none/.test(flat(blogCss)));
  ck('the prose keeps the reading measure',
    /\.blog-prose \{[^}]*max-width: 68ch/.test(flat(blogCss)));
  ck('the rail is sticky on a wide screen',
    /min-width: 1080px\) \{ \.blog-article-aside \{ display: block; position: sticky/.test(flat(blogCss)));

  ck('justified text is gone', !/text-align: ?justify/.test(blogCss.replace(/\s+/g, ' ')));
  ck('the figure does not double its border',
    !/\.blog-figure img \{[^}]*border: [^}]*\}[^}]*\.blog-prose img/.test(flat(blogCss)));
}

/* ------------------------------------------------------ no tilt on prose */
{
  const app = read('app.js');
  const selectors = app.slice(app.indexOf('const TILT_SELECTORS = ['));
  const list = selectors.slice(0, selectors.indexOf('];'));
  ck('a whole article is not a tiltable surface', !list.includes("'.blog-article'"));
  ck('the blog cards keep their tilt', list.includes("'.blog-card'"));
  ck('the extras are actually called', /^initArticleExtras\(\);/m.test(app));
}

/* ------------------------------------------------- the two language trees */
{
  const fa = new JSDOM(article).window.document;
  const en = new JSDOM(enArticle).window.document;

  const faLabels = [...fa.querySelectorAll('.blog-aside-title, .blog-share-label')]
    .map((e) => e.textContent.trim());
  ck('the Persian page labels its controls in Persian',
    faLabels.some((t) => /[\u0600-\u06FF]/.test(t)), faLabels.join('|'));

  const enLabels = [...en.querySelectorAll('.blog-aside-title, .blog-share-label')]
    .map((e) => e.textContent.trim());
  ck('the English page labels its controls in English',
    enLabels.length > 0 && enLabels.every((t) => !/[\u0600-\u06FF]/.test(t)), enLabels.join('|'));

  /* The seeded articles have stored translations, so the badge is the thing to
     check here. The *absence* of a translation - the note and the source
     direction - is exercised in the Python suite against a database with none,
     because it cannot be forced through a build that ships one. */
  const badge = (n) => n.querySelector('.blog-translated');
  ck('a translated article is labelled as translated', !!badge(fa),
    badge(fa)?.textContent.trim() || 'none');
  ck("the label is in the page's language",
    /[\u0600-\u06FF]/.test(badge(fa)?.textContent || '') &&
      !/[\u0600-\u06FF]/.test(badge(en)?.textContent || ''),
    (badge(fa)?.textContent || '') + ' | ' + (badge(en)?.textContent || ''));
  ck('the prose declares a direction',
    !!fa.querySelector('.blog-prose')?.hasAttribute('dir'),
    fa.querySelector('.blog-prose')?.getAttribute('dir') || '');
}

/* --------------------------------------------------------------- report */
console.log(out.join('\n'));
const failed = out.filter((l) => l.startsWith('FAIL')).length;
console.log(`\n${out.length - failed}/${out.length} checks passed`);
process.exit(failed ? 1 : 0);
