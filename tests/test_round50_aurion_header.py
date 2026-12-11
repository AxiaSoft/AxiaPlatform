"""The header names the product اوریون, in Persian, like the rest of the site.

This is a correction of round 49. That report - «اوریون توی زبان فارسی هدر به
صورت انگلیسی هست» - was read as a *font* complaint: the Latin word AURION was
being drawn in Vazirmatn's Latin glyphs and looked foreign, so round 49 shipped
a Latin face and set the word in it. The report came back word for word, which
is the useful outcome of getting a report wrong: it means the observation was
still true.

The observation was about the *word*. The site's Persian copy has said اوریون
all along - «دربارهٔ اوریون بگویید» in the assistant, «آیا اوریون معامله انجام
می‌دهد؟» in the FAQ, اوریون throughout the console. Every one of those strings
is a sentence, and in a sentence the name is written in Persian letters. The
header was the last place printing the Latin word, and in a right-to-left menu
of Persian words it read the way an untranslated line always reads: as
something that had been forgotten.

Two things this must not break, and both are tested here because both are easy
to get wrong:

  * The product's own page keeps its wordmark. `AURION.` in the hero headline
    and the mark beside it are a lockup, not a sentence. Translating that would
    be as wrong as leaving the menu in Latin.
  * English mode keeps the Latin word, because there it is the right one.

The binding is deliberately not a global dictionary entry. i18n.js applies that
dictionary to every text node in the document, so `"AURION": "اوریون"` would
have turned the hero headline Persian along with the menu - which is why the
translation lives in a navigation-scoped table in app.js instead.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'public' / 'app.js').read_text(encoding='utf-8')
I18N = (ROOT / 'public' / 'i18n.js').read_text(encoding='utf-8')
CSS = (ROOT / 'public' / 'styles.css').read_text(encoding='utf-8')
INDEX = (ROOT / 'public' / 'index.html').read_text(encoding='utf-8')


class TheMenuSpeaksThePageLanguage(unittest.TestCase):

    def test_there_is_a_persian_label_for_it(self):
        self.assertIn("const NAV_FA={aurion:'اوریون'};", APP)

    def test_every_navigation_surface_uses_it(self):
        """The header, the phone menu and the drawer each used to spell it out."""
        self.assertIn('function navLabel(key,lang)', APP)
        # The header.
        self.assertIn("navLabel(key, lang) || L(word)", APP)
        # The phone menu.
        self.assertIn('const navText=key=>navLabel(', APP)
        # The category drawer.
        self.assertRegex(APP, r"label: navLabel\('aurion'")

    def test_no_surface_still_hardcodes_the_latin_word(self):
        """A hardcoded 'AURION' at a call site is how it stayed untranslated.

        navLabel's own `'AURION'` fallback is the one legitimate occurrence: it
        is where the English answer is supposed to come from. Everything else
        is a call site that skipped the lookup, so this counts them.
        """
        self.assertNotIn("word ? L(word) : 'AURION'", APP)
        self.assertNotIn("label: 'AURION', note:", APP)
        self.assertNotIn("aurion:'AURION',catalog", APP)
        # The fallback, and only the fallback, may spell the Latin word.
        self.assertEqual(APP.count("key==='aurion'?'AURION':null"), 1)

    def test_english_mode_still_says_aurion(self):
        """navLabel falls back to the Latin word for 'en', by construction."""
        i = APP.index('function navLabel(key,lang)')
        self.assertIn("return key==='aurion'?'AURION':null;", APP[i:i + 120])

    def test_the_static_header_is_corrected_too(self):
        """The storefront ships its header in HTML; the label cannot wait for a re-render."""
        i = APP.index('function applyChrome()')
        self.assertIn("a.hasAttribute('data-aurion')", APP[i:i + 6000])
        self.assertIn("navLabel('aurion', document.documentElement.lang)", APP[i:i + 6000])

    def test_the_static_markup_no_longer_carries_it(self):
        """Round 52 removed it from the header; round 50's word stays.

        The header is built from NAV_ORDER, and AURION is not in it any more:
        the product belongs to the catalog drawer. What round 50 asked for is
        still true where the word is actually rendered - the menu and the
        drawer still say اوریون in Persian - so that is what is asserted here.
        """
        self.assertIsNone(re.search(r'<a href="#/aurion"', INDEX),
                          'AURION must not be in the static header any more')
        self.assertIn("NAV_FA={aurion:'اوریون'}", APP,
                      'the Persian word must still be there for the drawer')


class ItIsNotInTheGlobalDictionary(unittest.TestCase):
    """A bare "AURION" entry would rewrite the product's own wordmark."""

    def test_the_bare_word_has_no_dictionary_entry(self):
        self.assertNotIn('"AURION":"اوریون"', I18N)
        self.assertNotIn("'AURION':'اوریون'", I18N)

    def test_the_sentence_forms_are_still_translated(self):
        """Those are sentences, and there the name is written in Persian."""
        self.assertIn('دربارهٔ اوریون', I18N)

    def test_i18n_still_translates_the_whole_document(self):
        """The reason the entry cannot be global, stated as the mechanism."""
        i = I18N.index('function apply(root)')
        self.assertIn('createTreeWalker', I18N[i:i + 200])


class TheWordmarkIsNotASentence(unittest.TestCase):

    def test_the_hero_headline_is_untouched_source(self):
        """AURION. on its own page is a lockup, not a destination."""
        self.assertIn('>AURION<span class="gradient">.</span></h1>', APP)

    def test_no_rule_pushes_the_persian_label_at_a_latin_face(self):
        """Inter's unicode-range excludes Arabic; forcing it would pick Arial."""
        self.assertNotIn('html[lang="fa"] .nav-links a[data-aurion]', CSS)

    def test_the_marker_survives_as_an_identifier(self):
        """It still says "this entry is AURION", which the drawer keys on."""
        self.assertIn("key === 'aurion' ? ' data-aurion' : ''", APP)


if __name__ == '__main__':
    unittest.main()
