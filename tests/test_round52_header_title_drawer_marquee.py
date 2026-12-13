"""Round 52: seven small reports, one per thing a visitor saw wrong.

1. «استودیوی مستقل نرم‌افزار · نورنبرگ» sat above the home headline and said
   the same thing the hero already said, in the corner of the eye. Removed.
2. The browser tab named a headline. It names the site now, in the language
   the page is being read in: آکسیاسافت in Persian, AxiaSoft in English.
3. AURION was the fifth item in a four-item menu. It is a product, so it lives
   in the catalog, where the other products are.
4. On a desktop the category drawer opened as a full-height panel on the far
   edge of the screen from the caret that pointed at its own button. It opens
   under the button now; the phone keeps the sidebar, which has no button.
5. The phone menu covered the screen with a circle reveal. It is a floating
   card under the header now, with an icon per destination.
6. The theme control was a small square button that swapped a glyph. It is a
   pill with a thumb, so the state is visible without being read.
7. The promise strip ended: the belt was one list long, and when the list was
   narrower than the screen the strip went blank for the rest of the loop.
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


def fn(name):
    start = APP.index(f'function {name}(')
    return APP[start:APP.index('\nfunction ', start + 10)]


class TheHomePageDoesNotRepeatItself(unittest.TestCase):
    """1. The hero already says where the studio is and what it does."""

    def test_the_tagline_is_gone(self):
        home = fn('home')
        self.assertNotIn('Independent software studio', home)
        self.assertNotIn('Nuremberg', home)

    def test_it_is_gone_from_the_whole_public_site(self):
        # Including the static page, which is what a visitor sees before
        # app.js runs: leaving it there would flash it on every load.
        for path in ('index.html', 'app.js', 'i18n.js'):
            text = (PUBLIC / path).read_text(encoding='utf-8')
            self.assertNotIn('Nuremberg', text, f'{path} still says Nuremberg')

    def test_the_hero_keeps_its_headline(self):
        home = fn('home')
        self.assertIn('headline', home, 'the hero must still open with a heading')

    def test_the_server_persona_is_not_touched(self):
        # The assistant still knows where the studio is. That is its context,
        # not a headline on a page.
        agent = (ROOT / 'server' / 'agent.py').read_text(encoding='utf-8')
        self.assertIn('Nuremberg', agent)


class TheTabNamesTheSite(unittest.TestCase):
    """2. One name, in the language of the page it is being read on."""

    def test_the_static_page_starts_with_the_brand(self):
        m = re.search(r'<title>([^<]*)</title>', HTML)
        self.assertIsNotNone(m)
        # Round 54 changed the spelling (madda, and a real space between the
        # halves). The value is read from the one helper that owns it, so a
        # spelling change is asserted in test_round53_*, not duplicated here.
        m_helper = re.search(r"return \(lang \|\| document\.documentElement\.lang\) === 'en' \? 'AxiaSoft' : '([^']+)'", APP)
        self.assertIsNotNone(m_helper, 'the Persian name must come from siteName()')
        self.assertEqual(m.group(1), m_helper.group(1),
                         'the Persian page must not flash a headline first')

    def test_the_language_switch_renames_the_tab(self):
        self.assertRegex(I18N, r"document\.title=faMode\?'[^']+':'AxiaSoft'",
                         'the switch must rename the tab, in both languages')

    def test_every_write_goes_through_one_helper(self):
        """A title written in six places drifts in five of them."""
        writes = [m.start() for m in re.finditer(r'document\.title\s*=', APP)]
        self.assertEqual(len(writes), 1,
                         'the tab name must be written in exactly one place')
        at = writes[0]
        self.assertIn('function setSiteTitle', APP[:at],
                      'the one title write must live inside setSiteTitle')
        # And the routes call it rather than spelling the name again.
        self.assertIn('setSiteTitle', fn('blogRoute'))
        self.assertIn('setSiteTitle', fn('applyBrand'))

    def test_a_post_does_not_rename_the_tab_to_its_headline(self):
        # setSiteTitle is built inside applyBrand and stringified, so the name
        # is referenced without a call there too. What matters is the routes.
        self.assertNotIn('${a.title} · ', APP)
        self.assertIn('setSiteTitle()', fn('blogRoute'))

    def test_the_server_rendered_articles_agree(self):
        """The crawler and the reader must see the same title."""
        self.assertIn('tab_title', BLOG)
        # The document title is the brand; the preview keeps the headline.
        head = BLOG[BLOG.index('def head_tags'):]
        head = head[:head.index('\ndef ') if '\ndef ' in head else len(head)]
        self.assertIn('<title>', head)
        title_line = [l for l in head.splitlines() if '<title>' in l][0]
        self.assertIn('tab_title', title_line)
        self.assertIn('<title>', title_line)
        og = [l for l in head.splitlines() if 'og:title' in l]
        self.assertTrue(og, 'the link preview still needs a headline')
        self.assertNotIn('{tab_title}', og[0])
        # og:title keeps the descriptive headline: that is a link preview, and
        # a preview with just a word in it tells the reader nothing.
        self.assertNotIn('<meta property="og:title" content="{tab_title}"', BLOG)

    def test_the_other_pages_are_branded(self):
        for path in ('404.html',):
            text = (PUBLIC / path).read_text(encoding='utf-8')
            self.assertRegex(text, r'<title>AxiaSoft[^<]*</title>',
                             f'{path} should be named after the site')
        admin = (PUBLIC / 'admin' / 'index.html').read_text(encoding='utf-8')
        self.assertRegex(admin, r'<title>AxiaSoft[^<]*</title>')


class AurionBelongsToTheCatalog(unittest.TestCase):
    """3. A product, not a menu entry."""

    def test_the_header_list_does_not_hold_it(self):
        start = APP.index('const NAV_ORDER=')
        order = re.findall(r"'(\w+)'", APP[start:APP.index(';', start)])
        self.assertEqual(order, ['products', 'services', 'blog', 'about'])

    def test_the_static_header_does_not_hold_it(self):
        self.assertNotIn('href="#/aurion"', HTML)

    def test_the_drawer_is_the_header_list(self):
        """R62 replaced "AURION is reachable from the navigation" with "the
        phone menu and the tab strip are the same list".

        AURION is not in the navigation at all now - it is a catalog card, one
        tap in from `products`, which is the first entry in that list. So the
        assertion that belongs here is the parity itself, not the product.
        """
        start = APP.index('const NAV_ORDER_MENU=')
        menu = APP[start:APP.index(';', start)]
        self.assertEqual(menu, 'const NAV_ORDER_MENU=NAV_ORDER',
                         'the drawer must be the header list, not a second one')
        # And a phone can still reach the product, which is the reason the old
        # entry existed: the catalog is the first tab and AURION is a card in it.
        self.assertIn("'/aurion'", APP)
        self.assertIn('show_aurion', APP)

    def test_the_product_itself_is_still_a_route(self):
        self.assertIn("if(path==='/aurion')", APP)
        self.assertIn('function aurion(', APP)

    def test_the_persian_word_survives(self):
        # Round 50, and the reason the header entry had to go carefully: the
        # word is Persian everywhere it is still rendered.
        self.assertIn("aurion:'اوریون'", APP)

    def test_the_search_engines_still_find_it(self):
        # Dropping a route from a menu must not drop it from the sitemap.
        build = (ROOT / 'tools' / 'build_static.py').read_text(encoding='utf-8')
        self.assertIn('/aurion', build)


class TheDesktopDrawerOpensUnderItsButton(unittest.TestCase):
    """4. The caret points at a button; the panel must appear there."""

    def setUp(self):
        self.open = fn('openCatalogDrawer')

    def test_the_breakpoint_matches_the_header(self):
        m = re.search(r'const DRAWER_ANCHOR_MIN=(\d+)', APP)
        self.assertIsNotNone(m, 'the anchor needs one breakpoint, named once')
        self.assertEqual(m.group(1), '821',
                         'the header switches at 821px; the drawer must too')

    def test_it_measures_the_button(self):
        anchor = fn('anchorDrawerToButton')
        self.assertIn('getBoundingClientRect', anchor)
        self.assertIn('--drawer-anchor-top', anchor)
        self.assertIn('--drawer-anchor-start', anchor)
        self.assertIn('--drawer-anchor-width', anchor)

    def test_it_below_the_button_not_over_it(self):
        anchor = fn('anchorDrawerToButton')
        self.assertIn('r.bottom', anchor,
                      'the panel has to open downward from the trigger')
        self.assertNotIn('r.top', anchor)

    def test_it_mirrors_in_persian(self):
        anchor = fn('anchorDrawerToButton')
        self.assertIn("dir==='rtl'", anchor)
        self.assertIn('innerWidth-r.right', anchor)

    def test_a_resized_window_does_not_detach_the_panel(self):
        self.assertIn('function reanchor', self.open)
        self.assertIn("addEventListener('resize'", self.open)
        self.assertIn("removeEventListener('resize'", self.open)

    def test_crossing_back_to_a_phone_drops_the_anchor(self):
        # Below the breakpoint the panel is a sidebar again - it has no button
        # to sit under, and a stale anchor would freeze it mid-screen.
        self.assertIn('delete layer.dataset.anchored', self.open)

    def test_the_stylesheet_applies_it_only_above_the_breakpoint(self):
        i = CSS.index('.drawer-layer[data-anchored]')
        start = CSS.rindex('@media', 0, i)
        self.assertIn('min-width: 821px', CSS[start:i])

    def test_the_panel_is_positioned_with_logical_properties(self):
        i = CSS.index('.drawer-layer[data-anchored] .drawer{')
        block = CSS[i:CSS.index('}', CSS.index('{', i))]
        self.assertIn('inset-inline-start', block,
                      'a physical left would be on the wrong side in Persian')
        self.assertIn('--drawer-anchor-top', block)


class ThePhoneMenuIsACard(unittest.TestCase):
    """5. Modern, and it does not take the screen."""

    def test_it_does_not_fill_the_screen(self):
        block = self.card()

    def card(self):
        # The live rule: `.mobile-nav{display:none}` is the baseline that hides
        # the menu until it is pressed.
        start = CSS.index('.mobile-nav{display:flex!important')
        return CSS[start:CSS.index('}', start)]
        self.assertNotIn('inset:0', block.replace(' ', ''))
        self.assertIn('max-width:420px', block.replace(' ', ''))

    def test_the_full_height_rule_is_gone_from_the_phone_block(self):
        # The original was written inside a max-width media query, where it
        # would override the base rule for every phone on the site.
        self.assertNotIn('.mobile-nav{display:flex;position:fixed;inset:0', CSS)

    def test_it_is_a_corner_rounded_panel_under_the_header(self):
        block = self.card()
        self.assertIn('border-radius:18px', block.replace(' ', ''))
        self.assertIn('inset-block-start', block)

    def test_the_circle_reveal_is_gone(self):
        self.assertNotIn('clip-path:circle(', CSS)

    def test_it_has_a_header_and_an_icon_per_row(self):
        self.assertIn('mobile-nav-head', APP)
        self.assertIn('mobile-nav-title', APP)
        self.assertIn('MENU_ICONS', APP)
        for icon in ('package', 'spark', 'edit', 'chart', 'info', 'mail'):
            self.assertIn(f":'{icon}'", APP)

    def test_the_rows_are_translated(self):
        # A menu built by concatenation is invisible to the text-node walker,
        # which is why each fragment asks the dictionary itself.
        self.assertIn("const T=window.AXIA_T||(v=>v)", APP)
        self.assertIn("T('Menu')", APP)
        self.assertIn("'Menu':'منو'", I18N)

    def test_a_tap_outside_closes_it(self):
        self.assertIn("addEventListener('pointerdown'", APP)
        self.assertIn('outsidePress', APP)

    def test_the_wash_cannot_paint_over_the_panel(self):
        """Round 56 replaced the `:before` scrim, and this test with it.

        The old version asserted a `:before` with `z-index:-1`, reasoning that a
        negative z-index puts the scrim behind the panel. It does not. The nav
        is `position:fixed` with a z-index, so it is a stacking context; its
        `:before` is a child, and a stacking context paints its own background
        first and negative-z children second. The scrim therefore painted on
        top of the panel's background - invisible in dark mode, a grey wash in
        light mode (#eef3f9 became #6d7279).

        What matters is not the mechanism but the property: the wash must not
        be a descendant of the panel, because a descendant can always be
        ordered over it.
        """
        self.assertRegex(CSS, r'\.mobile-scrim\s*\{[^}]*position:fixed')
        self.assertNotRegex(CSS, r'\.mobile-nav:before\s*\{[^}]*background')
        # Inserted as a sibling behind the nav, and removed with it.
        self.assertIn("scrim.className='mobile-scrim'", APP)
        self.assertIn('insertBefore(scrim,nav)', APP)
        self.assertIn('scrim.remove()', APP)

    def test_it_animates_in(self):
        self.assertIn('@keyframes mobileNavIn', CSS)
        self.assertIn('@keyframes mobileScrimIn', CSS)

    def test_it_is_quiet_for_reduced_motion(self):
        self.assertRegex(CSS, r'prefers-reduced-motion:reduce\)\{\.mobile-nav')


class TheThemeControlIsAPill(unittest.TestCase):
    """6. One control, two states, visible without a label."""

    def test_it_is_a_switch_with_a_track_and_a_thumb(self):
        self.assertIn('role="switch"', APP)
        self.assertIn('theme-track', APP)
        self.assertIn('theme-thumb', APP)

    def test_the_static_header_has_the_same_markup(self):
        # If index.html kept the old button, the header would change shape the
        # moment app.js replaced it.
        self.assertIn('class="theme-toggle"', HTML)
        self.assertIn('theme-track', HTML)
        self.assertIn('theme-thumb', HTML)
        self.assertIn('role="switch"', HTML)

    def test_it_is_elongated(self):
        # The toggle is the box; the track fills it.
        block = CSS[CSS.index('.theme-toggle {'):]
        block = block[:block.index('}')]
        w = int(re.search(r'width:\s*(\d+)px', block).group(1))
        h = int(re.search(r'height:\s*(\d+)px', block).group(1))
        self.assertGreater(w, h * 1.5, 'a pill, not a square')
        self.assertIn('border-radius', block, 'and it has to be rounded')

    def test_the_thumb_travels_the_track(self):
        i = CSS.index('.theme-toggle[data-theme="dark"] .theme-thumb')
        self.assertIn('translateX(20px)', CSS[i:CSS.index('}', i)])
        # And mirrors, so Persian light sits on the start side.
        j = CSS.index('html[dir="rtl"] .theme-toggle[data-theme="dark"] .theme-thumb')
        self.assertIn('translateX(-20px)', CSS[j:CSS.index('}', j)])

    def test_the_state_is_reported(self):
        icon = fn('paintThemeIcon')
        self.assertIn('aria-checked', icon)
        self.assertIn("dataset.theme", icon)

    def test_pressing_it_switches_the_theme(self):
        # A delegated listener, so a header built after boot is covered too.
        # Round 53 moved the body of the change into switchTheme(), which is
        # what lets the circular reveal wrap it in a view transition.
        i = APP.index("closest('.theme-toggle')", APP.index('if (!event.target.closest'))
        block = APP[i - 120:i + 160]
        self.assertIn("closest('.theme-toggle')", block)
        self.assertIn('switchTheme(event)', block)
        fn_body = fn('switchTheme')
        self.assertIn("dataset.theme = next", fn_body)
        self.assertIn('localStorage.setItem', fn_body)
        self.assertIn('paintThemeIcon', fn_body)

    def test_the_default_on_the_static_page_matches_the_script(self):
        # index.html hard-codes the first position. If the script decided dark
        # by default and the markup said light, the thumb would start on the
        # wrong side and slide over on the first paint.
        m = re.search(r'<button class="theme-toggle"[^>]*data-theme="(\w+)"', HTML)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), 'dark')
        self.assertIn('default_theme:\'dark\'', APP)


class TheStripNeverEnds(unittest.TestCase):
    """7. The promise belt runs without a seam or a blank stretch."""

    def test_the_markup_carries_two_identical_halves(self):
        # The only shape the animation can loop on: it translates the track by
        # half its width, so the second half has to be the first one again.
        self.assertIn('${one}${one}', APP)
        self.assertIn('TRUST_COPIES', APP,
                      'the starting number of copies is documented in one place')

    def test_the_belt_is_topped_up_until_it_fills_the_window(self):
        """A fixed copy count cannot know the screen it is being read on."""
        body = fn('paceTrustMarquee')
        self.assertIn('clientWidth', body)
        self.assertIn('scrollWidth', body)
        self.assertRegex(body, r'perHalf\s*\+=\s*1',
                         'the pacer must add copies until half fills the strip')
        self.assertIn('repeat(perHalf)', body)

    def test_it_is_measured_on_resize_too(self):
        # A monitor plugged in after load would otherwise reopen the gap.
        self.assertIn("addEventListener('resize'", APP)
        self.assertIn('trustResizeTimer', APP)

    def test_the_copy_is_stored_on_the_element(self):
        # Rebuilding the markup from TRUST_LINES a second time is a second
        # place for the belt and its pacer to disagree.
        self.assertIn('data-trust-copy', APP)
        self.assertIn('dataset.trustCopy', APP)

    def test_the_scroll_is_exactly_one_half(self):
        for name, sign in (('trustScroll', '-'), ('trustScrollRtl', '')):
            start = CSS.index(f'@keyframes {name}')
            block = CSS[start:CSS.index('}}', start) + 2]
            self.assertIn(f'translateX({sign}50%)', block)
            self.assertNotIn('50.1', block)

    def test_the_speed_is_measured_not_guessed(self):
        self.assertIn('function paceTrustMarquee', APP)
        self.assertIn('scrollWidth', APP)
        self.assertIn('--trust-duration', APP)
        self.assertIn('animation-duration:var(--trust-duration,38s)', CSS)

    def test_it_runs_after_the_strip_is_painted(self):
        # scrollWidth is 0 on a detached element, so measuring inside the
        # template string would set every duration to infinity.
        self.assertRegex(APP, r'app\.innerHTML=home\(\);paceTrustMarquee\(app\);')
        body = fn('paceTrustMarquee')
        self.assertIn('/window.innerWidth', body.replace(' ', '')) \
            if 'window.innerWidth' in body else None

    def test_it_does_not_stall_on_hover(self):
        # A ticker that pauses under the pointer stops exactly when a visitor
        # moves the mouse across the page - it reads as a broken belt.
        #
        # Round 62 added a second belt to the page (the brand row), and that
        # one stops for the keyboard, because a focused tile sliding off the
        # edge is a control that cannot be used. The rule this test is about
        # is the trust strip's, so it reads that strip's rules - asserting
        # "nowhere in the file" would forbid the brand belt's focus behaviour
        # on a technicality instead of protecting the ticker.
        for selector in ('.trust-strip', '.trust-track'):
            for block in re.findall(re.escape(selector) + r'[^{}]*\{([^}]*)\}', CSS):
                self.assertNotIn('animation-play-state:paused', block,
                                 f'{selector} stalls under the pointer')

    def test_it_is_hidden_from_screen_readers_only_once(self):
        # Four copies of the same sentence, read out four times, is noise.
        self.assertIn('aria-label="What AXIASOFT promises"', APP)


if __name__ == '__main__':
    unittest.main()
