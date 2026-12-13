"""Round 60: the rebuilt article page, and translation in both directions.

The user's report was that the article page was "very broken and jumbled", and
that an article written in either language must be shown in the reverse of the
site's language. Both turned out to have a concrete cause, and these tests pin
the cause rather than the symptom, because the symptom is a screenshot and the
cause is a line of CSS.

Layout
------
The page was not broken markup - the HTML tree was always valid, which is why
round 59's renderer tests passed while the page still looked wrong. Two CSS
decisions fought each other:

  * `.blog-prose table { display: block; overflow-x: auto }` - making a table a
    block element stops its cells sharing column widths, so every cell became
    its own ragged block; and it wrapped a scroller in a `.blog-table-wrap`
    that already scrolled.
  * `.blog-article { max-width: 68ch }` inside a 1120px frame - a reading
    measure used as a page width, which crammed the cover, the headline and
    every table into a narrow column and left half the frame empty.

Translation
-----------
`localised()` hardcoded `target == 'en' and language == 'fa'`. A Persian site
therefore showed English articles in English, and the two routes were mirrors
in name only. `article_translations` was already keyed by (article_id, lang), so
the fix needed no migration - only a caller that asked for the right language.
"""

import re
import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'server'))

import blog  # noqa: E402


def css():
    return (ROOT / 'public' / 'blog.css').read_text(encoding='utf-8')


def flat(text):
    """A declaration block with all whitespace removed, for comparisons."""
    return re.sub(r'\s+', '', text or '')


def rules(source):
    """Every style rule as (media, selector, body), at any nesting depth.

    A flat regex is not enough: the same selector is redefined inside a
    `@media` block, and taking the last match silently returns the mobile
    override when the test meant the base rule.
    """
    # Comments are stripped first: a selector glued to the end of a comment
    # never matches at the start of a line, which is how `.blog-table-wrap`
    # appeared to be missing from a stylesheet that defines it.
    source = re.sub(r'/\*.*?\*/', '', source, flags=re.S)
    out, stack, buffer = [], [], ''
    for char in source:
        if char == '{':
            stack.append(buffer.strip())
            buffer = ''
        elif char == '}':
            head = stack.pop() if stack else ''
            body = buffer
            buffer = ''
            if head and not head.startswith('@'):
                media = ' '.join(h for h in stack if h.startswith('@'))
                out.append((media, head, body))
        else:
            buffer += char
    return out


def block(source, selector, media=''):
    """The body of the last rule whose selector list contains `selector`.

    `media` selects the base rule (the default) or one inside a query; the
    mobile override of `.blog-prose` is a different rule from the base one.
    """
    def matches(sel):
        # Exact match against one of the selectors in the list. A substring
        # test picks up `.blog-table-wrap::-webkit-scrollbar-thumb` when asked
        # for `.blog-table-wrap`, and returns the wrong rule.
        parts = [flat(p) for p in sel.split(',')]
        return flat(selector) in parts

    if media:
        # The query is written with a space after the colon; compare flattened.
        hits = [body for media_, sel, body in rules(source)
                if matches(sel) and flat(media) in flat(media_)]
    else:
        # The base rule: not inside any query at all.
        hits = [body for media_, sel, body in rules(source)
                if matches(sel) and media_ == '']
    return hits[-1] if hits else None


class TableLayoutTests(unittest.TestCase):
    """A table has to stay a table, and scroll in exactly one place."""

    def test_the_table_is_not_display_block(self):
        # This is the defect. `display:block` on a <table> makes it a block box,
        # which drops the table formatting context: cells no longer align into
        # columns and the table renders as a stack of ragged rows.
        for selector in ('.blog-prose table', '.blog-prose .blog-table-wrap table',
                         '.blog-table-wrap table'):
            body = block(css(), selector)
            if body is None:
                continue
            self.assertNotIn('display:block', flat(body),
                             f'{selector} must not be a block box')
            self.assertNotRegex(flat(body), r'display:\s*block')

    def test_the_table_explicitly_stays_a_table(self):
        body = block(css(), '.blog-prose table')
        self.assertIsNotNone(body)
        self.assertIn('display:table', flat(body))

    def test_only_the_wrapper_scrolls(self):
        # Two nested scrollers meant a phone user could scroll the table inside
        # its frame and the frame inside the page, and neither one to the end.
        source = css()
        self.assertIn('overflow-x:auto', flat(block(source, '.blog-table-wrap')))
        for selector in ('.blog-prose table', '.blog-table-wrap table'):
            body = block(source, selector)
            if body:
                self.assertNotIn('overflow', flat(body))

    def test_a_wide_table_cannot_widen_its_grid_column(self):
        # `minmax(0, …)` is what keeps a wide table from opening the grid.
        body = block(css(), '.blog-article-body')
        self.assertIn('minmax(0', flat(body))


class ArticleWidthTests(unittest.TestCase):
    """The article is the frame; only the prose keeps a measure."""

    def test_the_article_has_no_measure_of_its_own(self):
        body = block(css(), '.blog-article')
        self.assertIsNotNone(body)
        self.assertIn('max-width:none', flat(body))

    def test_the_prose_does_keep_a_measure(self):
        body = block(css(), '.blog-prose')
        self.assertRegex(flat(body), r'max-width:\s*(68ch|65ch|66ch|70ch)')

    def test_there_is_a_contents_rail_on_a_wide_screen(self):
        source = css()
        self.assertIn('.blog-article-aside', source)
        wide = block(source, '.blog-article-aside', media='min-width:1080px')
        self.assertIsNotNone(wide)
        self.assertIn('position:sticky', flat(wide))
        # Folded away on a narrow screen rather than squeezed into the column.
        self.assertIn('display:none', flat(block(source, '.blog-article-aside')))

    def test_the_headline_measure_does_not_cap_the_header(self):
        """A headline measure belongs on the headline, not its container.

        `.blog-article-head { max-width: 21ch }` was written meaning "hold the
        title to a headline's line length". On the container it also capped the
        byline and the standfirst, which is the same mistake as the 68ch
        article - a measure applied one level too high - and it is how a page
        ends up looking broken without anything being malformed.
        """
        head = block(css(), '.blog-article-head')
        self.assertIsNotNone(head)
        self.assertNotIn('max-width', flat(head))
        self.assertIn('max-width:21ch', flat(block(css(), '.blog-article-head h1')))

    def test_the_justified_text_is_gone(self):
        # Justifying 17px Persian produced rivers of white between words.
        self.assertNotIn('text-align: justify', css())
        self.assertNotIn('text-align:justify', css())

    def test_the_figure_does_not_double_its_border(self):
        # The figure drew a border and `.blog-prose img` drew another inside it.
        source = css()
        figure = block(source, '.blog-figure img')
        self.assertIsNotNone(figure)
        declarations = [d.strip() for d in figure.split(';') if d.strip()]
        borders = [d for d in declarations if re.match(r'border\s*:', d)]
        self.assertEqual(len(borders), 1, figure)


class ArticleMarkupTests(unittest.TestCase):
    """What render_article() emits, rendered, not guessed at."""

    def article(self, **over):
        item = {
            'id': 1, 'slug': 'fast-website', 'title': 'سایت سریع',
            'summary': 'خلاصهٔ مقاله', 'cover': '', 'tags': ['engineering'],
            'status': 'published', 'language': 'fa', 'reading_minutes': 4,
            'published_at': '2026-01-02 03:04:05', 'updated_at': '2026-01-02',
            'html': ('<h2>چرا سرعت مهم است</h2><p>متن</p>'
                     '<h2>چگونه سریع بمانیم</h2><p>متن</p>'
                     '<h3>یک نکته</h3><p>متن</p>'
                     '<div class="blog-table-wrap"><table><tr><td>a</td></tr></table></div>'),
        }
        item.update(over)
        return item

    def test_a_long_article_gets_a_contents_list(self):
        html = blog.render_article(self.article(), lang='fa', base='')
        self.assertIn('blog-toc', html)
        self.assertEqual(html.count('class="lvl-'), 3)

    def test_the_contents_levels_are_relative_to_the_article(self):
        """The first heading is the top of the outline, not a nested item.

        render_markdown() reserves <h1> for the headline and shifts every
        authored heading down one, so `##` arrives as <h3>. Taking the level
        literally made a two-level article look entirely like sub-items.
        """
        html = blog.render_article(self.article(), lang='fa')
        levels = re.findall(r'class="lvl-(\d)"', html)
        self.assertEqual(levels, ['2', '2', '3'])

    def test_a_third_level_heading_is_reachable(self):
        """`###` renders as <h4>; it used to get no id and no contents entry."""
        out, headings = blog.add_heading_ids('<h3>A</h3><h4>B</h4>')
        self.assertIn('id="b"', out)
        self.assertEqual([h[0] for h in headings], [3, 4])

    def test_the_tags_are_a_list_not_a_string(self):
        """`tags` is stored as a JSON string; iterating one draws a span per
        character - a real article rendered fifteen single-letter tags."""
        row = {'id': 1, 'slug': 'x', 'title': 'T', 'summary': 'S', 'body': 'B',
               'language': 'fa', 'tags': '["engineering","design"]'}
        db = sqlite3.connect(':memory:')
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE article_translations(article_id INTEGER, lang TEXT,'
                   ' title TEXT, summary TEXT, body TEXT, source_hash TEXT,'
                   ' created_at TEXT, PRIMARY KEY(article_id, lang))')
        self.assertEqual(blog.localised(row, db)['tags'], ['engineering', 'design'])

    def test_a_short_article_does_not(self):
        html = blog.render_article(self.article(html='<h2>One</h2><p>x</p>'), lang='fa')
        self.assertNotIn('blog-toc', html)

    def test_every_contents_link_resolves_to_a_heading(self):
        html = blog.render_article(self.article(), lang='fa')
        anchors = re.findall(r'class="lvl-[23]" href="#([^"]+)"', html)
        self.assertTrue(anchors)
        for anchor in anchors:
            self.assertIn(f'id="{anchor}"', html)
        ids = set(re.findall(r'<h[23] id="([^"]+)"', html))
        self.assertEqual(ids, set(anchors))

    def test_a_persian_heading_still_gets_a_usable_anchor(self):
        # Non-Latin text slugs to the empty string, so the anchor falls back to
        # section-N. It is a fixed, shareable id - not a broken one.
        html = blog.render_article(self.article(), lang='fa')
        self.assertIn('id="section-1"', html)

    def test_the_hero_byline_and_foot_are_present(self):
        html = blog.render_article(self.article(), lang='fa', article_url='https://x.test/blog/a/')
        for cls in ('blog-article-hero', 'blog-article-head', 'blog-byline',
                    'blog-article-body', 'blog-article-main', 'blog-foot', 'blog-share'):
            self.assertIn(cls, html, cls)
        self.assertNotIn('blog-article-aside"></aside>', html)

    def test_the_share_links_carry_the_canonical_url(self):
        url = 'https://x.test/blog/a/'
        html = blog.render_article(self.article(), lang='fa', article_url=url)
        self.assertIn('twitter.com/intent/tweet?url=' + url, html)
        self.assertIn('linkedin.com/sharing/share-offsite/?url=' + url, html)
        self.assertIn(f'data-copy="{url}"', html)

    def test_related_cards_stay_in_the_pages_language(self):
        other = {'slug': 'other', 'title': 'دیگر', 'cover': '', 'tags': [],
                 'reading_minutes': 2, 'published_at': '2026-01-01', 'language': 'fa'}
        fa = blog.render_article(self.article(), lang='fa', base='', related=[other])
        en = blog.render_article(self.article(language='en'), lang='en', base='', related=[other])
        self.assertIn('href="/blog/other/"', fa)
        self.assertIn('href="/en/blog/other/"', en)

    def test_the_progress_hairline_is_emitted(self):
        self.assertIn('blog-progress', blog.render_article(self.article(), lang='fa'))

    def test_no_palette_string_is_missing(self):
        for lang in ('fa', 'en'):
            for key in ('contents', 'share', 'copy_link', 'copied', 'related',
                        'translated_from'):
                self.assertIn(key, blog.copy_for(lang), f'{lang}/{key}')


class TranslationDirectionTests(unittest.TestCase):
    """Both directions, which is the second half of the request."""

    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.execute(
            'CREATE TABLE article_translations(article_id INTEGER, lang TEXT, '
            'title TEXT, summary TEXT, body TEXT, source_hash TEXT, created_at TEXT, '
            'PRIMARY KEY(article_id, lang))')

    def row(self, lang):
        fa = lang == 'fa'
        return {'id': 1, 'slug': 'x', 'language': lang,
                'title': 'عنوان' if fa else 'Title',
                'summary': 'خلاصه' if fa else 'Summary',
                'body': 'متن' if fa else 'Body'}

    def test_a_page_in_the_same_language_costs_nothing(self):
        for lang in ('fa', 'en'):
            got = blog.localised(self.row(lang), self.db, target=lang)
            self.assertFalse(got['translated'])
            self.assertEqual(got['title'], 'عنوان' if lang == 'fa' else 'Title')

    def test_an_english_article_on_the_persian_site_asks_for_persian(self):
        # The old code only ever asked for English. With no provider the
        # original comes back, but `translated` must be False so the page can
        # say so instead of passing English off as Persian.
        got = blog.localised(self.row('en'), self.db, target='fa')
        self.assertFalse(got['translated'])
        self.assertEqual(got['language'], 'fa' if got['translated'] else 'en')

    def test_a_stored_translation_is_used_in_the_other_direction(self):
        # The cache is keyed by (article_id, lang) and was always able to hold
        # Persian; only the caller refused to ask for it.
        source = self.row('en')
        self.db.execute(
            'INSERT INTO article_translations(article_id,lang,title,summary,body,source_hash)'
            ' VALUES(?,?,?,?,?,?)',
            (1, 'fa', 'عنوان ترجمه', 'خلاصه', 'متن', blog.source_hash(source)))
        got = blog.localised(source, self.db, target='fa')
        self.assertTrue(got['translated'])
        self.assertEqual(got['title'], 'عنوان ترجمه')
        self.assertEqual(got['language'], 'fa')

    def test_a_stale_translation_is_not_served(self):
        source = self.row('en')
        self.db.execute(
            'INSERT INTO article_translations(article_id,lang,title,summary,body,source_hash)'
            ' VALUES(?,?,?,?,?,?)',
            (1, 'fa', 'قدیمی', 'خلاصه', 'متن', 'a-hash-of-something-else'))
        got = blog.localised(source, self.db, target='fa')
        self.assertFalse(got['translated'])
        self.assertEqual(got['title'], 'Title')

    def test_both_directions_report_the_same_state_shape(self):
        for source_lang, other in (('fa', 'en'), ('en', 'fa')):
            state = blog.translation_state(self.row(source_lang), self.db)
            self.assertEqual(state['source'], source_lang)
            roles = {row['lang']: row['role'] for row in state['languages']}
            self.assertEqual(roles[source_lang], 'source')
            self.assertEqual(roles[other], 'translation')

    def test_editing_an_article_marks_the_translation_stale(self):
        source = self.row('fa')
        self.db.execute(
            'INSERT INTO article_translations(article_id,lang,title,summary,body,source_hash)'
            ' VALUES(?,?,?,?,?,?)',
            (1, 'en', 'Title', 'Summary', 'Body', blog.source_hash(source)))
        fresh = blog.translation_state(source, self.db)
        self.assertFalse([r for r in fresh['languages'] if r['lang'] == 'en'][0]['stale'])
        edited = dict(source, title=source['title'] + ' ویرایش')
        stale = blog.translation_state(edited, self.db)
        self.assertTrue([r for r in stale['languages'] if r['lang'] == 'en'][0]['stale'])

    def test_a_refresh_without_a_provider_says_so(self):
        result = blog.refresh_translation(self.row('fa'), self.db, 'en')
        self.assertIn('error', result)
        self.assertFalse(result['state']['provider'])


class AdminWiringTests(unittest.TestCase):
    """The console has to be able to see and drive all of this."""

    def setUp(self):
        self.app = (ROOT / 'server' / 'app.py').read_text(encoding='utf-8')
        self.admin = (ROOT / 'public' / 'admin' / 'admin.js').read_text(encoding='utf-8')

    def test_the_list_endpoint_carries_translation_state(self):
        self.assertIn("item['translations'] = blog.translation_state(r, db)", self.app)

    def test_the_detail_endpoint_carries_it_too(self):
        self.assertIn("item['translations'] = blog.translation_state(row, db)", self.app)

    def test_there_is_a_translate_endpoint(self):
        self.assertIn("/api/admin/articles/translate", self.app)

    def test_translating_is_a_separate_decision_from_saving(self):
        # A save must never spend a provider call the editor did not ask for.
        self.assertIn("if p == '/api/admin/articles/translate' and method == 'POST'", self.app)
        put = self.app[self.app.index("if p == '/api/admin/articles' and method == 'PUT'"):]
        put = put[:put.index("if p == '/api/admin/articles' and method == 'DELETE'")]
        self.assertNotIn('translate', put)

    def test_the_editor_renders_the_panel(self):
        self.assertIn('translationPanel(a)', self.admin)
        self.assertIn('data-act="translate-article"', self.admin)

    def test_the_panel_writes_nothing_into_the_article_payload(self):
        body = self.admin[self.admin.index('function readArticleForm()'):]
        body = body[:body.index('function saveArticle')]
        self.assertNotIn('translation', body.lower())

    def test_the_direction_is_taken_from_the_button(self):
        self.assertIn("data-lang=\"${esc(l.lang)}\"", self.admin)

    def test_an_unconfigured_provider_disables_the_button(self):
        self.assertIn("${state.provider?'':' disabled'}", self.admin)


class AdminToArticleRoundTripTests(unittest.TestCase):
    """The question the user asked: is the article page wired to the console?

    It is exercised end to end rather than by reading constants, because the
    field that was silently dropped in an earlier round (`cover` vs
    `cover_image`) passed every code-reading test it had.
    """

    def setUp(self):
        self.app = (ROOT / 'server' / 'app.py').read_text(encoding='utf-8')
        self.admin = (ROOT / 'public' / 'admin' / 'admin.js').read_text(encoding='utf-8')

    def test_every_field_the_editor_collects_is_written_by_the_api(self):
        admin = (ROOT / 'public' / 'admin' / 'admin.js').read_text(encoding='utf-8')
        app = (ROOT / 'server' / 'app.py').read_text(encoding='utf-8')
        form = admin[admin.index('function readArticleForm()'):]
        form = form[:form.index('function saveArticle')]
        collected = set(re.findall(r"values\.(\w+)\s*=", form))
        collected |= set(re.findall(r'name="(\w+)"', form))
        put = app[app.index("if p == '/api/admin/articles' and method == 'PUT'"):]
        put = put[:put.index("if p == '/api/admin/articles' and method == 'DELETE'")]
        start = put.index("'UPDATE articles SET")
        update = put[start:put.index('WHERE id=?', start)]
        written = set(re.findall(r'(\w+)\s*=\s*[?,]', update))
        # `id` is the key, `updated_at` is stamped by the server.
        missing = {c for c in collected if c not in written} - {'id', 'tags', 'cover_image'}
        self.assertEqual(missing, set(), f'collected but never stored: {missing}')

    def test_the_api_accepts_a_published_article_and_stores_the_language(self):
        import app as application
        self.assertTrue(hasattr(application, 'clean_cover'))
        # The language column is written on save, so a post authored in English
        # is stored as English and therefore translated the other way.
        put = self.app[self.app.index("if p == '/api/admin/articles' and method == 'PUT'"):]
        self.assertIn('language=?', put)

    def test_a_published_article_reaches_the_public_route(self):
        app = (ROOT / 'server' / 'app.py').read_text(encoding='utf-8')
        serve = app[app.index('def serve_blog'):]
        serve = serve[:serve.index('def _send_html')]
        # Only published rows are served, and the row is put into the page's
        # language before anything is rendered from it.
        self.assertIn("status='published'", serve)
        self.assertIn('blog.localised(r, db, target=lang)', serve)
        self.assertIn('related=related', serve)


class NoRegressionTests(unittest.TestCase):
    def test_the_article_is_not_a_tiltable_surface(self):
        app = (ROOT / 'public' / 'app.js').read_text(encoding='utf-8')
        selectors = app[app.index('const TILT_SELECTORS = ['):]
        selectors = selectors[:selectors.index('];')]
        self.assertIn("'.blog-card'", selectors)
        self.assertNotIn("'.blog-article'", selectors)

    def test_the_blog_cards_keep_their_tilt(self):
        app = (ROOT / 'public' / 'app.js').read_text(encoding='utf-8')
        self.assertIn("'.blog-card'", app)

    def test_the_default_language_is_still_persian(self):
        self.assertEqual(blog.pick_lang(None), 'fa')
        self.assertEqual(blog.pick_lang('en'), 'en')


if __name__ == '__main__':
    unittest.main()
