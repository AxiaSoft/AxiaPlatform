"""Round 57: the phone menu was grey in light mode.

The report: "I open the hamburger menu on mobile and in light mode its ground
is grey / muddy." It was, and the cause was a stacking bug rather than a wrong
colour - the panel's own colour was correct all along.

`.mobile-nav` is `position: fixed` with a `z-index`, so it establishes a
stacking context. Its scrim was `.mobile-nav:before` with `z-index: -1`, which
*reads* as "behind the panel" but is not: a stacking context paints its own
background and border first, then its negative-z children, then its in-flow
content. So the order was

    1. the panel's background   var(--bg2) = #eef3f9 in light mode   (correct)
    2. the scrim                rgba(4, 8, 16, .55) - a 55% black wash
    3. the text

The panel was painted correctly and then covered by a dark wash. Dark mode hid
it (dark on dark); light mode turned #eef3f9 into #6d7279 - grey mud.

Two further defects sat in the same rule: it had no `pointer-events: none`
although its own comment claimed it did, so the wash swallowed taps meant for
the page behind it; and the colour was a hardcoded near-black with no light
variant, so no light-mode rule could have fixed it without moving the element.

The fix is structural - the wash is a sibling behind the panel now, so it
cannot be ordered over it - plus a `--scrim` token that both themes set.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
APP = (PUBLIC / 'app.js').read_text(encoding='utf-8')
CSS = (PUBLIC / 'styles.css').read_text(encoding='utf-8')


def rule(selector, occurrences=1):
    """Declarations of a rule, as written.

    The phone menu lives inside `@media(max-width:820px)`, so these rules are
    legitimately nested; unlike the storefront drawer there is no top-level
    version to read. `occurrences` picks which match when a class is declared
    more than once (`.mobile-nav{display:none}` is the hide-by-default
    baseline, the live rule comes later).
    """
    start = 0
    for _ in range(occurrences):
        i = CSS.index(selector + '{', start)
        start = i + 1
    return CSS[i:CSS.index('}', i)]


def live_rule(selector):
    """The rule that actually paints.

    A selector can be declared several times - `.mobile-nav{display:none}` is
    the hide-by-default baseline, and the reduced-motion block re-states
    `.mobile-scrim` with only an animation override. The rule that lays the
    element out is the one carrying a `position`, so that is the one to read.
    """
    for m in re.finditer(re.escape(selector) + r'\{', CSS):
        body = CSS[m.end() - 1:CSS.index('}', m.end())]
        if 'position:' in body or 'background:' in body:
            return body
    raise AssertionError(f'no layout rule for {selector}')


def token(block_selector, name):
    i = CSS.index(block_selector)
    block = CSS[i:CSS.index('}', i)]
    m = re.search(re.escape(name) + r'\s*:\s*([^;}]+)', block)
    return m.group(1).strip() if m else None


def luminance(hex_value):
    m = re.match(r'^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$', hex_value, re.I)
    channels = [int(m.group(i), 16) / 255 for i in (1, 2, 3)]
    channels = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                for c in channels]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


class TheWashIsNotAChildOfThePanel(unittest.TestCase):
    """The stacking bug, stated as the property that prevents it."""

    def test_the_scrim_rule_exists(self):
        body = live_rule('.mobile-scrim')
        self.assertIn('position:fixed', body)

    def test_it_is_not_a_pseudo_element_on_the_nav(self):
        # A descendant of the panel can always be painted over it; a sibling
        # cannot. This is the whole fix.
        self.assertNotRegex(CSS, r'\.mobile-nav:before\s*\{[^}]*background')

    def test_it_sits_just_behind_the_panel(self):
        body = live_rule('.mobile-scrim')
        nav = live_rule('.mobile-nav')
        scrim_z = int(re.search(r'z-index:\s*(-?\d+)', body).group(1))
        nav_z = int(re.search(r'z-index:\s*(-?\d+)', nav).group(1))
        self.assertLess(scrim_z, nav_z)
        self.assertGreaterEqual(scrim_z, 0,
                                'a negative z-index is what started this')
        self.assertEqual(scrim_z, nav_z - 1)

    def test_the_panel_still_paints_its_own_solid_ground(self):
        self.assertIn('background:var(--bg2)', live_rule('.mobile-nav'))

    def test_the_script_inserts_the_scrim_before_the_nav(self):
        self.assertIn("scrim.className='mobile-scrim'", APP)
        self.assertIn('document.body.insertBefore(scrim,nav)', APP)

    def test_it_is_removed_with_the_panel(self):
        i = APP.index('const closeMenu=')
        body = APP[i:APP.index('};', i)]
        self.assertIn('scrim.remove()', body)

    def test_it_is_only_ever_one(self):
        self.assertIn("if(!$('.mobile-scrim'))", APP)

    def test_it_is_hidden_from_assistive_tech(self):
        self.assertIn("scrim.setAttribute('aria-hidden','true')", APP)


class TheWashCannotSwallowTaps(unittest.TestCase):
    """The old rule's comment claimed this; the declaration was never written."""

    def test_pointer_events_are_off(self):
        self.assertIn('pointer-events:none', live_rule('.mobile-scrim'))

    def test_a_press_outside_still_closes_the_menu(self):
        self.assertIn('outsidePress', APP)


class BothThemesAreGivenAColour(unittest.TestCase):
    """The colour was hardcoded near-black, so light mode had no way to differ."""

    def test_dark_and_light_each_set_a_scrim(self):
        self.assertIsNotNone(token(':root{', '--scrim'))
        self.assertIsNotNone(token('[data-theme=light]{', '--scrim'))

    def test_the_rule_reads_the_token_not_a_literal(self):
        body = live_rule('.mobile-scrim')
        self.assertIn('background:var(--scrim)', body)
        self.assertNotRegex(body, r'background:\s*rgba')

    def test_light_mode_is_a_light_wash(self):
        # A 55% near-black wash over a light panel is the reported bug.
        value = token('[data-theme=light]{', '--scrim')
        alpha = float(re.search(r',\s*([\d.]+)\)', value).group(1))
        self.assertLessEqual(alpha, 0.3, 'still a heavy black wash in light mode')

    def test_dark_mode_keeps_its_depth(self):
        value = token(':root{', '--scrim')
        alpha = float(re.search(r',\s*([\d.]+)\)', value).group(1))
        self.assertGreaterEqual(alpha, 0.3)

    def test_the_panel_token_is_a_solid_colour_in_both_themes(self):
        for block, name in ((':root{', 'dark'), ('[data-theme=light]{', 'light')):
            value = token(block, '--bg2')
            self.assertRegex(value, r'^#[0-9a-fA-F]{6}$',
                             f'--bg2 is not a solid colour in {name}: {value}')


class ThePanelIsReadableInLightMode(unittest.TestCase):
    """What the visitor actually sees, computed rather than eyeballed."""

    def test_the_light_panel_is_light(self):
        self.assertGreater(luminance(token('[data-theme=light]{', '--bg2')), 0.7)

    def test_the_dark_panel_is_dark(self):
        self.assertLess(luminance(token(':root{', '--bg2')), 0.05)

    def test_text_contrast_holds_on_the_panel(self):
        for block in (':root{', '[data-theme=light]{'):
            bg = luminance(token(block, '--bg2'))
            fg = luminance(token(block, '--text'))
            ratio = (max(bg, fg) + 0.05) / (min(bg, fg) + 0.05)
            self.assertGreaterEqual(ratio, 4.5, f'contrast {ratio:.1f}:1 in {block}')

    def test_the_reported_colour_is_gone(self):
        """The exact mud the bug produced must not be the panel's colour."""
        bg2 = token('[data-theme=light]{', '--bg2').lower()

        def mix(base, wash, alpha):
            b = [int(base[i:i + 2], 16) for i in (1, 3, 5)]
            w = [int(wash[i:i + 2], 16) for i in (1, 3, 5)]
            return '#' + ''.join(f'{round((1 - alpha) * x + alpha * y):02x}'
                                 for x, y in zip(b, w))

        # The old stack: the panel colour (#eef3f9) under a 55% near-black wash.
        old = mix('#eef3f9', '#040810', 0.55)
        self.assertEqual(old, '#6d7279', 'the bug, reproduced')
        self.assertNotEqual(bg2, old)


class NothingElseReferencesTheOldScrim(unittest.TestCase):

    def test_low_power_mode_targets_the_new_element(self):
        self.assertIn('.mobile-scrim,', CSS)
        self.assertIn('html[data-perf="low"] .mobile-scrim', CSS)
        self.assertNotIn('html[data-perf="low"] .mobile-nav:before', CSS)

    def test_reduced_motion_targets_the_new_element(self):
        self.assertIn('.mobile-nav,.mobile-scrim{animation:none', CSS)

    def test_the_comment_no_longer_claims_a_pseudo_element(self):
        self.assertNotIn('The scrim is the nav\'s own pseudo-element', APP)


if __name__ == '__main__':
    unittest.main()
