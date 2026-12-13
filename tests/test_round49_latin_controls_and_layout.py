"""Five fixes, and the two ideas behind them.

The first idea is that this site has two scripts and it has to be honest about
which is which. Persian is the default presentation, the whole document is set
in Vazirmatn, and a handful of controls are not Persian at all: the AURION
lockup, the brand names, a slug, and the language switch. Those were falling
through to whatever Latin font the visitor's operating system happened to
have, because `:root` asked for "Inter" and no @font-face for Inter had ever
been declared - a font named but never loaded. So the Latin controls were set
in Segoe UI on Windows and DejaVu everywhere else, and AURION in the Persian
header read as an English word typed into a Persian page. The fix is a real
face, restricted to the Latin codepoints so it cannot start winning Arabic
glyphs, and scoped to the controls that are Latin by nature.

The second is that the layout should not contradict itself. A tab of a
1120px-wide site was a 571px centred column with a rule across it that stopped
short of both edges; a category button placed under a centred page head hugged
the start edge; a brand row was pinned to exactly four columns whatever the
operator had defined. Each of those is a case of a fixed number standing in for
a rule, and each of them breaks the moment the content changes - a fifth brand,
a longer post, a mirrored page.

These read the sources and the stylesheets. What they cannot check is how any
of it looks; that is what the screenshots in the review are for.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'public' / 'styles.css').read_text(encoding='utf-8')
BLOG_CSS = (ROOT / 'public' / 'blog.css').read_text(encoding='utf-8')
APP = (ROOT / 'public' / 'app.js').read_text(encoding='utf-8')
I18N = (ROOT / 'public' / 'i18n.js').read_text(encoding='utf-8')
INDEX = (ROOT / 'public' / 'index.html').read_text(encoding='utf-8')
BLOG_PY = (ROOT / 'server' / 'blog.py').read_text(encoding='utf-8')


def css_rule(selector, sheet=CSS):
    """The first declaration block for an exact selector.

    Anchored to the start of a line so that `.blog-article` does not match the
    `#app .blog-article` override further down the sheet - which is the rule
    that deliberately undoes what the base rule says.
    """
    m = re.search(r'(?m)^' + re.escape(selector) + r'\s*\{([^}]*)\}', sheet)
    return m.group(1) if m else ''


class TheLatinControlsHaveAFont(unittest.TestCase):
    """`:root` asked for Inter and nothing ever loaded it."""

    def test_inter_is_declared_and_the_file_is_shipped(self):
        face = re.search(r'@font-face\s*\{[^}]*font-family:\s*"Inter"[^}]*\}', CSS, re.S)
        self.assertIsNotNone(face, 'Inter is still named but never declared')
        self.assertIn('InterVariable.woff2', face.group(0))
        shipped = ROOT / 'public' / 'fonts' / 'InterVariable.woff2'
        self.assertTrue(shipped.is_file(), 'the @font-face points at no file')
        self.assertGreater(shipped.stat().st_size, 100_000,
                           'a variable Latin face is not a few kilobytes')

    def test_the_licence_ships_with_it(self):
        # Inter is SIL OFL 1.1, the same licence Vazirmatn ships under. A font
        # in the repository without its licence is a redistribution problem.
        self.assertTrue((ROOT / 'public' / 'fonts' / 'OFL-Inter.txt').is_file())
        text = (ROOT / 'public' / 'fonts' / 'OFL-Inter.txt').read_text(encoding='utf-8')
        self.assertIn('SIL Open Font License', text)

    def test_the_face_is_restricted_to_latin(self):
        """A Latin face that also claims Arabic would take glyphs from Vazirmatn."""
        face = re.search(r'@font-face\s*\{[^}]*font-family:\s*"Inter"[^}]*\}', CSS, re.S).group(0)
        self.assertIn('unicode-range', face)
        self.assertIn('U+0000-00FF', face)
        # An Arabic range in this face would be the bug, not the fix.
        self.assertNotIn('U+0600', face)

    def test_aurion_is_not_pushed_at_the_latin_face(self):
        """Round 50: the header names it اوریون, so it is Arabic script.

        Round 49 put the Latin word in the Latin face, reading the report as a
        font complaint. It was a word complaint. The rule is gone on purpose:
        Inter's unicode-range excludes Arabic, so forcing it on a Persian
        label would hand the text to Arial rather than Vazirmatn.
        """
        self.assertNotIn('html[lang="fa"] .nav-links a[data-aurion]', CSS)
        i = CSS.index('html[lang="fa"] .language-toggle')
        self.assertIn('"Inter"', CSS[i:i + 700])

    def test_the_markup_marks_it(self):
        """Round 52: AURION left the header, so the header marker is gone.

        `data-aurion` existed so a stylesheet could target the one Latin word
        in a Persian menu. The entry now lives only in the products catalog,
        which is where the word is a product name and not a nav label.
        """
        self.assertNotIn('data-aurion', INDEX,
                         'AURION must not be in the static header any more')
        self.assertNotIn('href="#/aurion"', INDEX)
        # The product itself is still reachable, from the catalog.
        self.assertIn("'/aurion'", APP)


class TheLanguageSwitchIsAPairOfCodes(unittest.TestCase):
    """«فارسی/EN» became «fa/EN»: two codes, not one code and one word."""

    def test_persian_mode_offers_EN(self):
        self.assertIn("otherLang === 'fa' ? 'FA' : 'EN'", APP)
        self.assertIn("faMode?'EN':'FA'", I18N)

    def test_the_static_default_matches(self):
        """index.html paints before any script runs; it must not disagree."""
        i = INDEX.index('id="languageToggle"')
        self.assertIn('>EN</button>', INDEX[i:i + 200])

    def test_the_label_names_the_destination_not_the_current_language(self):
        """A toggle that said FA while the page was Persian would be a lie."""
        i = I18N.index("const btn=document.querySelector('#languageToggle')")
        # faMode true means the page is Persian, so the button offers English.
        self.assertIn("faMode?'EN':'FA'", I18N[i:i + 200])

    def test_the_button_keeps_its_width_between_labels(self):
        self.assertIn('min-width', css_rule('.language-toggle'))
        fa = CSS[CSS.index('html[lang="fa"] .language-toggle {'):]
        self.assertIn('min-width', fa[:400])

    def test_the_server_sends_no_second_label(self):
        """blog.py computed a switch_label nothing read; the header draws it."""
        self.assertNotIn('switch_label', BLOG_PY)
        # The URL is still the server's to build - that is what it is for.
        self.assertIn("'otherLangUrl': other_lang_url", BLOG_PY)


class TheArticleFillsTheFrame(unittest.TestCase):
    """A 571px column with a rule across it, inside a 1120px container."""

    def test_the_frame_is_the_container(self):
        rule = css_rule('#app .blog-article,\n#app .blog-crumbs,\n#app .blog-back', BLOG_CSS)
        self.assertIn('max-width: none', rule)
        # `margin-inline: auto` would re-centre the (now full-width) block's
        # contents' box and defeat the point on a narrower container.
        self.assertIn('margin-inline: 0', rule)

    def test_the_header_rule_reaches_both_edges(self):
        """The line that stopped short was .blog-article-head's border-bottom."""
        head = css_rule('.blog-article-head', BLOG_CSS)
        self.assertIn('border-bottom', head)
        # Nothing may cap the element that carries that border.
        for m in re.finditer(r'#app \.blog-article-head[^{]*\{([^}]*)\}', BLOG_CSS):
            self.assertNotIn('max-width', m.group(1))

    def test_the_prose_keeps_a_reading_measure(self):
        """Full width is the frame; a paragraph is still a paragraph."""
        i = BLOG_CSS.index('#app .blog-prose,')
        self.assertIn('var(--blog-measure', BLOG_CSS[i:i + 200])

    def test_the_measure_is_start_aligned_not_centred(self):
        i = BLOG_CSS.index('#app .blog-prose,')
        block = BLOG_CSS[i:i + 260]
        self.assertIn('margin-inline: 0', block)
        self.assertNotIn('margin-inline: auto', block)

    def test_the_server_pages_keep_their_own_measure(self):
        """They are standalone reading documents with their own rules.

        Round 60 changed *which* rule carries the measure, not whether one
        exists. The article used to be capped at 68ch, which inside a 1120px
        frame left half the page empty and squeezed the cover, the headline and
        every table into the reading column. Now the article is the frame and
        the prose is the only thing with a measure - the same sentence length,
        in a page that uses its width.
        """
        self.assertIn('max-width: none', css_rule('.blog-article', BLOG_CSS))
        self.assertIn('max-width: 68ch', css_rule('.blog-prose', BLOG_CSS))


class TheBrandRowStaysCentred(unittest.TestCase):
    """«اگر چندتا برند دیگه اضافه شد وسط چین باشن و کاشی طور باشه»"""

    def test_no_column_count_is_pinned(self):
        """`repeat(4, ...)` left a hole at three brands and orphans at five."""
        body = '\n'.join(re.findall(r'\.brand-picker-row[^{]*\{([^}]*)\}', CSS))
        self.assertNotRegex(body, r'repeat\(\s*\d+\s*,',
                            'a fixed column count cannot follow the brand list')

    def test_the_tiles_are_a_fixed_size_grid(self):
        row = css_rule('.brand-picker-row')
        self.assertIn('auto-fit', row)
        # A fixed tile width is what makes it a tile row rather than four
        # stretched columns: every tile is the same size at every count.
        self.assertRegex(row, r'minmax\(\s*210px,\s*210px\s*\)')

    def test_the_group_is_centred(self):
        self.assertIn('justify-content: center', css_rule('.brand-picker-row'))
        self.assertIn('justify-content: center', css_rule('.brand-picker-head'))

    def test_every_breakpoint_survives_a_fifth_brand(self):
        for block in re.findall(r'@media[^{]*\{[^@]*?\.brand-picker-row\s*\{([^}]*)\}', CSS, re.S):
            if 'grid-template-columns' in block:
                self.assertIn('auto-fit', block,
                              f'a breakpoint pins the columns again: {block.strip()[:60]}')

    def test_a_lone_brand_does_not_stretch_across_the_page(self):
        """`1fr` alone would make one brand a full-width bar."""
        self.assertRegex(css_rule('.brand-picker-row'), r'minmax\(\s*210px,\s*210px\s*\)')


class TheCategoryButtonSitsAboveTheBrands(unittest.TestCase):
    """«Brows by category رو ببر بالای دسته هایی که برند گذاشتیم»"""

    def test_the_drawer_trigger_is_rendered_before_the_brand_strip(self):
        i = APP.index('${drawerHtml}')
        j = APP.index('${brandStrip()}')
        self.assertLess(i, j, 'the category button is still below the brands')

    def test_it_is_centred(self):
        self.assertIn('justify-content:center', css_rule('.catalog-bar').replace(' ', ''))


if __name__ == '__main__':
    unittest.main()
