"""Round 53: six follow-ups from reading the round-52 build.

1. The tab said اکسی‌اسافت. The name is «آکسیاسافت»: with the madda, and as one
   unbroken run of letters - no ZWNJ, no space. It is written that way
   everywhere now.
2. The category drawer opened like a modal: measured from its button, but with
   a dimmed backdrop, a dialog role, `aria-modal`, a scroll lock and a Tab
   trap. It is a menu over a page that is still live, so all of that is gone.
3. The theme changed in one frame. It now changes under a circle that grows
   from the switch that was pressed, via the browser's own view transition.
4. Picking a brand in the products page put the brand's name in the header
   with no font: the Persian rule pushed Inter on it, and Inter has no Arabic
   glyphs, so the text fell through to Arial. The name is set in the page face.
5. Nothing separated the brand chooser from the products under it. A hairline
   does, and it is emitted only when there is a chooser above it.
6. Liquid glass was supposed to switch itself off on weak devices and did not:
   the thresholds were set so low that a 4-core 2GB phone kept it, and the CSS
   missed four of the surfaces that blur. Both are fixed, and a frame-rate
   watch catches the devices the numbers cannot describe.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
APP = (PUBLIC / 'app.js').read_text(encoding='utf-8')
CSS = (PUBLIC / 'styles.css').read_text(encoding='utf-8')
HTML = (PUBLIC / 'index.html').read_text(encoding='utf-8')
I18N = (PUBLIC / 'i18n.js').read_text(encoding='utf-8')
BLOG = (ROOT / 'server' / 'blog.py').read_text(encoding='utf-8')

# The spelling, written by codepoint so the difference is visible in a test that
# is about the difference. U+0622 is آ (alef with madda), U+0627 is ا, and both
# U+0020 (a space) and U+200C (a ZWNJ) are separators this name must NOT use.
SPELLED_RIGHT = '\u0622\u06a9\u0633\u06cc\u0627\u0633\u0627\u0641\u062a'
SPELLED_WRONG = '\u0627\u06a9\u0633\u06cc\u200c\u0627\u0633\u0627\u0641\u062a'      # plain alef, ZWNJ
SPACED_WRONG = '\u0622\u06a9\u0633\u06cc\u0020\u0627\u0633\u0627\u0641\u062a'      # a space
JOINED_WRONG = '\u0622\u06a9\u0633\u06cc\u200c\u0627\u0633\u0627\u0641\u062a'      # a ZWNJ


def fn(name):
    start = APP.index(f'function {name}(')
    return APP[start:APP.index('\nfunction ', start + 10)]


class TheTabSpellsTheNameTheWayTheSiteDoes(unittest.TestCase):
    """1."""

    def test_the_static_page_uses_the_madda(self):
        m = re.search(r'<title>([^<]*)</title>', HTML)
        self.assertEqual(m.group(1), SPELLED_RIGHT)

    def test_the_language_switch_uses_it_too(self):
        self.assertIn(f"faMode?'{SPELLED_RIGHT}'", I18N)

    def test_the_helper_uses_it(self):
        self.assertIn(f"'{SPELLED_RIGHT}'", fn('siteName'))

    def test_the_articles_use_it(self):
        self.assertIn(SPELLED_RIGHT, BLOG)

    def test_the_old_spelling_is_nowhere_in_the_public_tree(self):
        for path in ('index.html', 'app.js', 'i18n.js', '404.html'):
            text = (PUBLIC / path).read_text(encoding='utf-8')
            self.assertNotIn(SPELLED_WRONG, text, f'{path} still has the old spelling')

    def test_there_is_no_separator_between_the_halves(self):
        """Round 55: not a ZWNJ, not a space - nothing.

        The name is one unbroken run of letters. Both separators were tried
        first, in that order; neither is what the name is.
        """
        self.assertNotIn('\u0020', SPELLED_RIGHT)
        self.assertNotIn('\u200c', SPELLED_RIGHT)
        self.assertNotIn('\u00a0', SPELLED_RIGHT)

    def test_no_file_carries_a_separator_version(self):
        for path in ('index.html', 'app.js', 'i18n.js'):
            text = (PUBLIC / path).read_text(encoding='utf-8')
            self.assertNotIn(JOINED_WRONG, text, f'{path} still joins the halves with a ZWNJ')
            self.assertNotIn(SPACED_WRONG, text, f'{path} still separates the halves with a space')

    def test_the_title_is_nine_letters_and_nothing_else(self):
        # The check that catches any separator at all, whatever it is: the
        # name is nine letters with nothing between them.
        m = re.search(r'<title>([^<]*)</title>', HTML)
        self.assertEqual(len(m.group(1)), 9, repr(m.group(1)))
        self.assertEqual(m.group(1), SPELLED_RIGHT)


class TheDrawerIsAMenuNotAModal(unittest.TestCase):
    """2."""

    def setUp(self):
        self.markup = fn('catalogDrawer')
        self.open = fn('openCatalogDrawer')

    def test_it_is_a_listbox_of_options(self):
        self.assertIn('role="listbox"', self.markup)
        self.assertIn('role="option"', self.markup)
        self.assertIn('aria-selected', self.markup)

    def test_it_does_not_claim_to_be_a_dialog(self):
        self.assertNotIn('role="dialog"', self.markup)
        self.assertNotIn('aria-modal', self.markup)

    def test_there_is_no_scrim(self):
        self.assertNotIn('drawer-backdrop', self.markup)
        self.assertNotIn('.drawer-backdrop', CSS)

    def test_the_page_behind_stays_scrollable(self):
        self.assertNotIn('drawer-open', APP)
        self.assertNotIn('body.drawer-open', CSS)

    def test_the_keyboard_is_not_trapped(self):
        self.assertNotIn("e.key!=='Tab'", self.open)
        self.assertIn("e.key==='Escape'", self.open)

    def test_a_press_outside_closes_it(self):
        self.assertIn('onOutside', self.open)
        self.assertIn("addEventListener('pointerdown'", self.open)
        self.assertIn("removeEventListener('pointerdown'", self.open)

    def test_the_trigger_toggles(self):
        self.assertIn('__close', self.open,
                      'the close routine must be reachable from the trigger')
        self.assertIn('__close', fn('bindFilters'))

    def test_the_layer_is_click_through_so_the_page_works(self):
        layer = CSS[CSS.index('.drawer-layer{'):]
        layer = layer[:layer.index('}')]
        self.assertIn('pointer-events:none', layer.replace(' ', ''))
        # and the panel opts back in.
        self.assertRegex(CSS, r'\.drawer-layer\[data-anchored\] \.drawer \{[^}]*pointer-events:\s*auto')

    def test_a_phone_gets_a_sheet_not_a_sidebar(self):
        sheet = CSS[CSS.index('@media (max-width: 820px)', CSS.index('.drawer-layer')):]
        sheet = sheet[:sheet.index('\n}\n')]
        self.assertIn('inset-block-end:0', sheet.replace(' ', ''))
        self.assertIn('translateY(100%)', sheet.replace(' ', ''))
        self.assertIn('border-top-left-radius:20px', sheet.replace(' ', ''))


class TheThemeChangesUnderACircle(unittest.TestCase):
    """3."""

    def setUp(self):
        self.body = fn('switchTheme')

    def test_it_uses_a_view_transition(self):
        self.assertIn('startViewTransition', self.body)

    def test_the_circle_starts_at_the_button(self):
        self.assertIn('--theme-x', self.body)
        self.assertIn('--theme-y', self.body)
        self.assertIn('getBoundingClientRect', self.body)

    def test_the_radius_reaches_the_far_corner(self):
        self.assertIn('Math.hypot', self.body)
        self.assertIn('--theme-r', self.body)

    def test_the_stylesheet_animates_the_clip(self):
        self.assertIn('@keyframes themeCircleIn', CSS)
        self.assertRegex(CSS, r'::view-transition-new\(root\)\s*\{[^}]*clip-path: circle')

    def test_the_old_theme_does_not_fade_out_from_under_it(self):
        block = CSS[CSS.index('html[data-theme-wipe]::view-transition-old(root) {'):]
        self.assertIn('animation: none', block[:block.index('}')])

    def test_it_falls_back_without_the_api(self):
        self.assertIn("typeof document.startViewTransition !== 'function'", self.body)

    def test_it_falls_back_for_reduced_motion(self):
        self.assertIn('prefers-reduced-motion: reduce', self.body)

    def test_the_flag_is_cleared_afterwards(self):
        self.assertIn('theme-wipe', self.body)
        self.assertIn('removeAttribute', self.body)

    def test_the_change_still_happens(self):
        # The animation is the wrapper; the state change inside it is the
        # thing that must not be lost.
        self.assertIn('dataset.theme = next', self.body)
        self.assertIn('localStorage.setItem', self.body)
        self.assertIn('paintThemeIcon', self.body)


class TheBrandNameHasAFont(unittest.TestCase):
    """4."""

    def test_it_is_not_pushed_at_the_latin_only_face(self):
        """The bug: `html[lang="fa"] .brand-name` forced Inter.

        Inter is declared with a unicode-range that stops at Latin, so those
        selectors did not set a Persian name in Inter - they asked for a face
        that cannot draw it, and the browser fell through to Arial.
        """
        block = CSS[CSS.index('html[lang="fa"] .language-toggle,'):]
        block = block[:block.index('{')]
        self.assertNotIn('.brand-name', block)

    def test_it_inherits_the_page_face(self):
        rule = CSS[CSS.index('.brand-name {'):]
        rule = rule[:rule.index('}')]
        self.assertIn('font-family: inherit', rule)

    def test_the_header_name_is_the_operators_name(self):
        body = fn('applyBrand')
        self.assertIn('brandName(brand)', body)
        self.assertIn('#brand-name', body)

    def test_the_persian_name_is_what_gets_written(self):
        self.assertIn('brand.nameFa || brand.name', fn('brandName'))

    def test_nothing_else_forces_a_latin_face_on_a_translatable_name(self):
        # The other selectors in that list are whole-Latin labels: a language
        # code, a slug, code. None of them is operator-typed prose.
        block = CSS[CSS.index('html[lang="fa"] .language-toggle,'):]
        block = block[:block.index('{')]
        for allowed in ('.language-toggle', '.language-btn', '.preview-bar-slug', '.mono', 'code'):
            self.assertIn(allowed, block)
        self.assertNotIn('.brand-pick-copy strong', block)


class TheChooserIsSeparatedFromItsResults(unittest.TestCase):
    """5."""

    def test_a_rule_sits_between_them(self):
        grid = APP[APP.index('function catalog('):]
        grid = grid[:grid.index('\nfunction ')]
        ret = grid[grid.index('return `<div class="container">'):]
        self.assertIn('${brandStrip()}<hrclass="catalog-rule"', ret.replace(' ', ''),
                      'the rule must be emitted between the chooser and the grid')
        self.assertLess(ret.index('brandStrip()'), ret.index('catalog-rule'))
        self.assertLess(ret.index('catalog-rule'), ret.index('product-grid'))

    def test_it_is_styled_as_a_hairline(self):
        rule = CSS[CSS.index('.catalog-rule {'):]
        rule = rule[:rule.index('}')]
        self.assertIn('height: 1px', rule)
        self.assertIn('border: 0', rule)

    def test_it_fades_at_the_ends(self):
        rule = CSS[CSS.index('.catalog-rule {'):]
        rule = rule[:rule.index('}')]
        self.assertIn('linear-gradient', rule)
        self.assertIn('transparent', rule)

    def test_it_is_decorative(self):
        self.assertIn('aria-hidden="true"', APP[APP.index('catalog-rule') - 120:APP.index('catalog-rule') + 60])


class LiquidGlassTurnsItselfOff(unittest.TestCase):
    """6."""

    def setUp(self):
        self.body = APP[APP.index('function detectLowPower'):APP.index('function applyPerformanceMode')]

    def test_a_4_core_2gb_phone_is_weak(self):
        # It used to score 1 and keep the glass, which is the report.
        self.assertRegex(self.body, r'if\(cores<=4\)weak\+=1;')
        self.assertRegex(self.body, r'if\(memory<=2\)weak\+=2;')

    def test_an_unreported_value_is_unknown_not_zero(self):
        self.assertIn('if(!known)return false;', self.body)

    def test_two_cores_alone_still_scores_two(self):
        self.assertRegex(self.body, r'if\(cores<=2\)weak\+=2;')

    def test_the_threshold_needs_more_than_one_signal(self):
        self.assertRegex(self.body, r'return weak>=3;')

    def test_a_slow_connection_is_trusted(self):
        self.assertIn('effectiveType', self.body)
        self.assertIn("3g", self.body)

    def test_save_data_is_still_trusted_alone(self):
        self.assertIn('if(saveData)return true;', self.body)

    def test_someone_who_asked_for_the_glass_keeps_it(self):
        watch = APP[APP.index('function watchFrameRate'):]
        watch = watch[:watch.index('\nfunction ') if '\nfunction ' in watch else len(watch)]
        flat = watch.replace(' ', '')
        self.assertIn("getItem(PERF_KEY)==='high'", flat)
        self.assertIn("get('perf')==='high'", flat)

    def test_the_css_covers_every_blurred_surface(self):
        start = CSS.index('html[data-perf="low"] .topbar')
        block = CSS[start:CSS.index('{', start)]
        for sel in ('.topbar', '.card', '.button-quiet', '.orbit-tag', '.modal',
                    '.modal-overlay', '.chat-panel', '.mobile-nav', '.preview-bar',
                    '.catalog-drawer-btn', '.drawer', '.footer', 'body'):
            self.assertIn(f'html[data-perf="low"] {sel}', block, f'the low-power rule misses {sel}')

    def test_the_rule_still_wins(self):
        start = CSS.index('html[data-perf="low"] .topbar')
        block = CSS[start:CSS.index('backdrop-filter: none', start)]
        self.assertIn('!important', CSS[start:CSS.index('}', start)])

    def test_a_struggling_device_is_caught_at_runtime(self):
        """The numbers a browser reports cannot describe every slow device."""
        watch = APP[APP.index('function watchFrameRate'):]
        self.assertIn('requestAnimationFrame', watch)
        self.assertIn("dataset.perf='low'", watch)
        self.assertIn('median', watch)

    def test_the_runtime_watch_only_downgrades(self):
        watch = APP[APP.index('function watchFrameRate'):]
        self.assertNotIn("dataset.perf='high'", watch)


if __name__ == '__main__':
    unittest.main()
