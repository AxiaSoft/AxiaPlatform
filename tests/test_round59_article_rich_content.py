"""Round 59: the article page could not show a picture, and the card tilt was dead.

**Images were never rendered.** `_inline()` had a rule for `[label](url)` and
none for `![alt](url)`. An image therefore went through the *link* rule, which
matched the bracketed half and left the `!` behind as literal text:

    ![a diagram](/uploads/x.webp)   ->   <p>!<a href="/uploads/x.webp">a diagram</a></p>

Every screenshot in every article published as a broken link with an
exclamation mark in front of it, and an image with a title -
`![alt](url "title")` - was not matched at all and appeared as raw Markdown.
The browser renderer in app.js had the same gap.

**The card tilt was dead.** `TILT_MAX_H` was 320px, chosen when a card was a
product card *without* a cover. A blog card is taller than that the moment it
carries a cover - which the new cards all do - so `tiltTo()` returned early on
every pointer move. The card kept its `tilt-hover` class, the listeners kept
firing, and nothing rotated: the effect was wired up and switched off by a size
guard nobody had revisited.

Both are fixed here, and the article page grows the content types it needed:
figures with captions, scrollable tables with alignment, nested and task lists,
fenced code with a language, quotes, raw figures and vetted video embeds, and a
cover - the article's own, or a branded gradient generated from its slug.
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))

import blog  # noqa: E402

APP = (ROOT / 'public/app.js').read_text(encoding='utf-8')
CSS = (ROOT / 'public' / 'blog.css').read_text(encoding='utf-8')
STYLES = (ROOT / 'public' / 'styles.css').read_text(encoding='utf-8')
BLOG_PY = (ROOT / 'server' / 'blog.py').read_text(encoding='utf-8')

md = blog.render_markdown


class ImagesRender(unittest.TestCase):
    """The reported defect, case by case."""

    def test_a_standalone_image_becomes_a_figure(self):
        html = md('![a diagram](/uploads/x.webp)')
        self.assertIn('<figure class="blog-figure">', html)
        self.assertIn('src="/uploads/x.webp"', html)
        self.assertIn('alt="a diagram"', html)

    def test_the_alt_text_is_printed_as_a_caption(self):
        self.assertIn('<figcaption>a diagram</figcaption>', md('![a diagram](/u/x.webp)'))

    def test_an_image_with_a_title(self):
        html = md('![shot](https://x.test/a.png "the title")')
        self.assertIn('title="the title"', html)

    def test_no_image_ever_leaks_a_bang_into_the_text(self):
        for src in ('![a](/u/a.webp)', '![a](/u/a.webp "t")', 'x ![a](/u/a.webp) y'):
            html = md(src)
            self.assertNotIn('!<a', html, f'stray bang for {src}')
            self.assertNotIn('![', html, f'unconverted image markup for {src}')

    def test_an_image_inside_a_sentence_stays_inline(self):
        html = md('before ![i](/u/a.webp) after')
        self.assertIn('<p>before <img', html)
        self.assertIn('</p>', html)
        self.assertNotIn('<figure', html)

    def test_a_relative_and_an_absolute_source_both_work(self):
        self.assertIn('/u/a.webp', md('![a](/u/a.webp)'))
        self.assertIn('https://x.test/a.png', md('![a](https://x.test/a.png)'))

    def test_an_empty_alt_is_allowed(self):
        html = md('![](/u/a.jpg)')
        self.assertIn('alt=""', html)
        self.assertNotIn('<figcaption>', html)

    def test_images_are_lazy_and_async_decoded(self):
        html = md('![a](/u/a.webp)')
        self.assertIn('loading="lazy"', html)
        self.assertIn('decoding="async"', html)


class UnsafeTargetsAreRefused(unittest.TestCase):

    def test_a_javascript_image_is_not_an_image(self):
        html = md('![x](javascript:alert(1))')
        self.assertNotIn('<img', html)
        self.assertNotIn('javascript:', html)

    def test_a_data_uri_image_is_not_an_image(self):
        self.assertNotIn('<img', md('![x](data:text/html,<script>)'))

    def test_a_javascript_link_is_not_a_link(self):
        html = md('[x](javascript:alert(1))')
        self.assertNotIn('<a ', html)
        self.assertNotIn('javascript:', html)

    def test_an_unsafe_image_keeps_its_alt_as_words(self):
        # A picture that silently vanishes is a bug report; words in its place
        # are still a sentence.
        self.assertIn('diagram', md('see ![diagram](javascript:x) here'))

    def test_raw_html_is_escaped(self):
        html = md('<script>alert(1)</script>')
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('<script>', html)

    def test_an_onerror_attribute_cannot_survive(self):
        # The words may appear - they are escaped text, not an element. What
        # must not exist is a live tag carrying the attribute.
        html = md('<img src=x onerror=alert(1)>')
        self.assertIn('&lt;img', html, 'the tag is inert, rendered as text')
        self.assertNotIn('<img src=x', html, 'no live element was built')
        self.assertNotRegex(html, r'<[a-z]+[^>]*\bonerror=', 'no attribute on any real tag')


class TablesRender(unittest.TestCase):

    def test_a_pipe_table_becomes_a_table(self):
        html = md('| a | b |\n| --- | --- |\n| 1 | 2 |')
        self.assertIn('<table>', html)
        self.assertIn('<th>a</th>', html)
        self.assertIn('<td>1</td>', html)

    def test_a_table_without_outer_pipes(self):
        self.assertIn('<th>a</th>', md('a | b\n--- | ---\n1 | 2'))

    def test_alignment_is_honoured(self):
        html = md('| a | b | c |\n|:--|:-:|--:|\n| 1 | 2 | 3 |')
        self.assertIn('text-align:left', html)
        self.assertIn('text-align:center', html)
        self.assertIn('text-align:right', html)

    def test_it_is_wrapped_so_it_can_scroll(self):
        self.assertIn('<div class="blog-table-wrap">', md('| a |\n| --- |\n| 1 |'))

    def test_a_ragged_row_is_padded_not_shifted(self):
        html = md('| a | b | c |\n| --- | --- | --- |\n| 1 |')
        self.assertEqual(html.count('<td>'), 3)

    def test_no_literal_pipes_survive(self):
        html = md('| a | b |\n| --- | --- |\n| 1 | 2 |')
        self.assertNotIn('| a |', html)


class TheRestOfTheProse(unittest.TestCase):

    def test_nested_lists(self):
        html = md('- one\n  - two\n- three')
        self.assertIn('<ul><li>one<ul><li>two</li></ul></li>', html)

    def test_task_lists(self):
        html = md('- [x] done\n- [ ] todo')
        self.assertIn('checked', html)
        self.assertEqual(html.count('<input type="checkbox"'), 2)

    def test_fenced_code_with_a_language(self):
        html = md('```js\nconst a = 1;\n```')
        self.assertIn('<pre><code class="language-js">', html)

    def test_tilde_fences_too(self):
        self.assertIn('<pre><code>', md('~~~\nplain\n~~~'))

    def test_a_code_block_is_escaped(self):
        self.assertIn('&lt;div&gt;', md('```\n<div>\n```'))

    def test_headings_shift_below_the_page_h1(self):
        self.assertIn('<h2>', md('# One'))
        self.assertIn('<h3>', md('## Two'))

    def test_blockquotes(self):
        self.assertIn('<blockquote><p>hi</p></blockquote>', md('> hi'))

    def test_strikethrough(self):
        self.assertIn('<del>x</del>', md('~~x~~'))

    def test_bold_and_italic_still_work(self):
        self.assertIn('<strong>b</strong>', md('**b**'))
        self.assertIn('<em>i</em>', md('*i*'))

    def test_links_still_work(self):
        self.assertIn('<a href="https://x.test/a">t</a>', md('[t](https://x.test/a)'))


class EmbedsAreVetted(unittest.TestCase):

    def test_a_youtube_embed_passes(self):
        html = md('<iframe src="https://www.youtube.com/embed/abc"></iframe>')
        self.assertIn('<iframe', html)
        self.assertIn('youtube.com/embed/abc', html)

    def test_it_is_locked_down(self):
        html = md('<iframe src="https://www.youtube.com/embed/abc"></iframe>')
        self.assertIn('referrerpolicy="no-referrer"', html)
        self.assertIn('loading="lazy"', html)

    def test_an_unknown_host_is_escaped(self):
        html = md('<iframe src="https://evil.test/x"></iframe>')
        self.assertNotIn('<iframe', html)
        self.assertIn('&lt;iframe', html)

    def test_an_iframe_cannot_carry_an_event_handler(self):
        html = md('<iframe src="https://www.youtube.com/embed/a" onload="x()"></iframe>')
        self.assertNotIn('onload', html)


class TheCover(unittest.TestCase):
    """«امکان گذاشتن کاور» - and a generated one when there is none."""

    def test_the_articles_own_cover_is_used(self):
        html = blog.cover_markup({'title': 'T', 'slug': 's', 'cover': '/uploads/covers/a.webp'})
        self.assertIn('<img', html)
        self.assertIn('/uploads/covers/a.webp', html)

    def test_without_one_a_gradient_is_generated(self):
        html = blog.cover_markup({'title': 'T', 'slug': 's'})
        self.assertIn('linear-gradient', html)
        self.assertIn('role="img"', html)
        self.assertIn('aria-label="T"', html)

    def test_the_generated_cover_is_stable(self):
        a = blog.cover_art('fast-website')
        b = blog.cover_art('fast-website')
        self.assertEqual(a, b, 'the same slug must always produce the same cover')

    def test_different_articles_get_different_covers(self):
        seen = {blog.cover_art(s) for s in ('a', 'b', 'c', 'd', 'e', 'f', 'g', 'h')}
        self.assertGreater(len(seen), 1)

    def test_it_is_inline_css_so_it_cannot_404(self):
        self.assertIn('background:', blog.cover_art('x'))
        self.assertNotIn('<img', blog.cover_markup({'title': 'T', 'slug': 'x'}))

    def test_the_card_and_the_article_both_carry_it(self):
        cards = BLOG_PY[BLOG_PY.index('def render_index'):BLOG_PY.index('def render_article')]
        self.assertIn('cover_markup(a, root', cards)
        article = BLOG_PY[BLOG_PY.index('def render_article'):BLOG_PY.index('def render_rss')]
        self.assertIn('cover_markup(article, root', article)

    def test_the_article_hero_sits_above_the_title(self):
        article = BLOG_PY[BLOG_PY.index('def render_article'):BLOG_PY.index('def render_rss')]
        self.assertLess(article.index('blog-article-cover'),
                        article.index('blog-article-head'),
                        'the cover is a hero, not an illustration')


class TheTwoRenderersAgree(unittest.TestCase):
    """The static build and the hash-routed page must not diverge."""

    def test_the_browser_renderer_has_images(self):
        body = APP[APP.index('function inlineMd('):]
        body = body[:body.index('\n}')]
        self.assertIn('mdImage', body)

    def test_images_are_handled_before_links(self):
        body = APP[APP.index('function inlineMd('):]
        body = body[:body.index('\n}')]
        # Both passes are `s.replace(...)` calls. The image one starts with the
        # bang; the link one is guarded so it cannot match the bracketed half.
        image_at = body.index('s=s.replace(/!')
        guard = 's=s.replace(/(?<!!)\\['
        self.assertIn('(?<!!)', body, 'the link rule must exclude a leading bang')
        self.assertLess(image_at, body.index(guard),
                        'a link pass that runs first eats the bracketed half of an image')

    def test_the_browser_renderer_has_tables(self):
        self.assertIn('blog-table-wrap', APP[BLOG_PY and APP.index('function blogMarkdown('):])

    def test_the_browser_renderer_has_the_same_url_guard(self):
        self.assertIn('MD_SAFE_URL', APP)

    def test_it_still_escapes_before_markup(self):
        body = APP[APP.index('function inlineMd('):]
        body = body[:body.index('\n}')]
        self.assertRegex(body, r'=\s*esc\(\w+\)')


class TheTiltWorks(unittest.TestCase):
    """The second report: the cards stopped tilting."""

    def test_the_height_cap_clears_a_card_with_a_cover(self):
        value = int(re.search(r'const TILT_MAX_H=(\d+);', APP).group(1))
        self.assertGreaterEqual(value, 420,
                                'a card with a cover is taller than the old 320px cap')

    def test_the_old_cap_is_documented(self):
        # The explanation sits in the comment above the two constants.
        at = APP.index('const TILT_MAX_W')
        self.assertIn('320', APP[max(0, at - 1400):at + 200],
                      'the file should record what the old limit was and why it broke')

    def test_cards_still_get_the_classes(self):
        self.assertIn("'.blog-card'", APP)

    def test_an_oversized_panel_is_still_left_flat(self):
        value = int(re.search(r'const TILT_MAX_H=(\d+);', APP).group(1))
        self.assertLess(value, 900, 'a full-width panel must still not tilt')


class TheStylesExist(unittest.TestCase):

    def test_a_figure(self):
        self.assertIn('.blog-figure', CSS)
        self.assertIn('.blog-figure figcaption', CSS)

    def test_the_table_scrolls_in_its_own_frame(self):
        self.assertRegex(CSS, r'\.blog-table-wrap \{[^}]*overflow-x: auto')

    def test_a_task_lists_checkbox_sits_in_the_line(self):
        self.assertIn('input[type="checkbox"]', CSS)

    def test_an_embed_keeps_its_ratio(self):
        self.assertRegex(CSS, r'\.blog-prose iframe[^{]*\{[^}]*aspect-ratio')

    def test_a_card_cover(self):
        self.assertIn('.blog-card-cover', CSS)

    def test_the_article_hero(self):
        self.assertIn('.blog-article-cover', CSS)


if __name__ == '__main__':
    unittest.main()
