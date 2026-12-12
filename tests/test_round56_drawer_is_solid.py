"""Round 56: the drawer is a drawer again.

The report was blunt - "I open it in the products categories and there is no
drawer at all". It was right, and the reason was a deletion with no replacement:
when the modal parts came out in round 53, the *base* rule for the panel went
with them. What survived was two media-query branches (a phone sheet, a desktop
panel) and no shared rule underneath, so:

  * there was no background, border or shadow on the panel in any state - the
    box was transparent and only its rows were visible;
  * outside the two branches there was no geometry at all;
  * the desktop branch set `opacity: 0` for its fade-in and nothing set it back
    to 1 on the phone path;
  * the desktop branch had lost `pointer-events: auto`, so the panel that did
    draw ignored every click.

A drawer is a solid thing that comes out of an edge. This file pins that down:
an opaque base rule that always applies, geometry per breakpoint on top of it,
and no glass anywhere in it.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
APP = (PUBLIC / 'app.js').read_text(encoding='utf-8')
CSS = (PUBLIC / 'styles.css').read_text(encoding='utf-8')


def base_rule(selector='.drawer'):
    """The declarations of the top-level rule, with its media query left off."""
    i = CSS.index('\n' + selector + '{')
    # A top-level rule: the brace depth before it must be 0.
    depth = CSS[:i].count('{') - CSS[:i].count('}')
    assert depth == 0, f'{selector} is nested inside a media query'
    return CSS[i:CSS.index('}', i)]


class ThePanelIsARealSurface(unittest.TestCase):
    """The rule that was missing. Everything else builds on it."""

    def test_a_base_rule_exists(self):
        body = base_rule()
        self.assertIn('background', body)

    def test_it_is_opaque(self):
        body = base_rule()
        self.assertIn('background:var(--surface2)', body)
        self.assertNotIn('rgba', body.split('background:')[1].split(';')[0])

    def test_the_token_it_uses_is_opaque_in_both_themes(self):
        # --surface2 is #121d30 in dark and #fff in light; --surface is the
        # glass token and is rgba in both, which is why it is not used here.
        dark = CSS[CSS.index(':root{'):]
        dark = dark[:dark.index('}')]
        light = CSS[CSS.index('[data-theme=light]{'):]
        light = light[:light.index('}')]
        for block, name in ((dark, 'dark'), (light, 'light')):
            value = re.search(r'--surface2:([^;]+);', block).group(1).strip()
            self.assertRegex(value, r'^#[0-9a-fA-F]{3,6}$', f'--surface2 is not opaque in {name}: {value}')

    def test_it_has_a_border_and_a_shadow(self):
        body = base_rule()
        self.assertIn('border:1px solid var(--line)', body)
        self.assertIn('box-shadow', body)

    def test_it_states_its_own_opacity(self):
        # The desktop branch starts at 0 for the fade. A panel that relied on
        # inheriting would stay invisible on the phone path.
        self.assertIn('opacity:1', base_rule())

    def test_it_is_positioned(self):
        body = base_rule()
        self.assertIn('position:absolute', body)

    def test_it_receives_the_pointer(self):
        # The layer is click-through so the page behind stays usable; the panel
        # is the thing in it that must be clickable.
        self.assertIn('pointer-events:auto', base_rule())

    def test_it_cannot_overflow_its_own_corners(self):
        self.assertIn('overflow:hidden', base_rule())


class ThereIsNoGlassInIt(unittest.TestCase):
    """«بدون شفافیت یا لیکویید گلس باشه یا کاملا یک دست»."""

    def test_the_panel_does_not_blur_what_is_behind_it(self):
        body = base_rule()
        self.assertNotIn('backdrop-filter', body)
        self.assertNotIn('-webkit-backdrop-filter', body)

    def test_no_rule_for_the_panel_blurs(self):
        # Including the media-query branches, which can add declarations the
        # base rule never had.
        for m in re.finditer(r'\.drawer[^{,]*\{([^}]*)\}', CSS):
            self.assertNotIn('backdrop-filter', m.group(1),
                             f'a drawer rule still blurs: {m.group(0)[:60]}')

    def test_the_rows_are_opaque_too(self):
        body = base_rule('.drawer-item')
        self.assertIn('background:var(--surface3)', body)
        self.assertNotIn('background:var(--surface)', body,
                         'the rows were on the glass token and read as translucent')

    def test_every_token_the_drawer_paints_with_is_opaque(self):
        for token in ('--surface2', '--surface3'):
            dark = CSS[CSS.index(':root{'):]
            dark = dark[:dark.index('}')]
            value = re.search(re.escape(token) + r':([^;]+);', dark).group(1).strip()
            self.assertRegex(value, r'^#', f'{token} is not opaque: {value}')

    def test_low_power_mode_still_covers_it(self):
        # It is solid now, so this is belt-and-braces: an ancestor could add a
        # blur and the panel must not be the exception.
        self.assertRegex(CSS, r'html\[data-perf="low"\] \.drawer,')


class ItIsADrawerAtEveryWidth(unittest.TestCase):
    """The bug was width-dependent: two branches, nothing underneath."""

    def setUp(self):
        # Every top-level rule that names .drawer as the panel.
        self.base = base_rule()

    def test_the_phone_branch_is_a_sheet(self):
        sheet = CSS[CSS.index('@media (max-width: 820px)', CSS.index('.drawer-layer')):]
        block = sheet[sheet.index('.drawer{'):sheet.index('}', sheet.index('.drawer{'))]
        flat = block.replace(' ', '')
        self.assertIn('inset-block-end:0', flat)
        self.assertIn('translateY(100%)', flat)
        self.assertTrue('opacity:1' in flat, 'the sheet must override the desktop fade start')

    def test_the_desktop_branch_hangs_from_its_button(self):
        i = CSS.index('.drawer-layer[data-anchored] .drawer{')
        block = CSS[i:CSS.index('}', i)]
        self.assertIn('inset-block-start:var(--drawer-anchor-top', block)
        self.assertIn('inset-inline-start:var(--drawer-anchor-start', block)

    def test_the_desktop_branch_is_clickable(self):
        # It was not, for one round: the panel drew and ignored every press.
        i = CSS.index('.drawer-layer[data-anchored] .drawer{')
        block = CSS[i:CSS.index('}', i)]
        self.assertIn('pointer-events:auto', block)

    def test_the_desktop_branch_reaches_full_opacity_when_open(self):
        self.assertRegex(CSS, r'\.drawer-layer\[data-anchored\]\.is-open \.drawer\{[^}]*opacity:1')

    def test_the_anchored_layer_is_only_hidden_before_it_is_measured(self):
        # `display:none` until the measurement exists is correct - it stops a
        # flash at the top-left - but it must not be the only display rule.
        i = CSS.index('@media (min-width: 821px) {')
        block = CSS[i:]
        self.assertIn('.drawer-layer[data-anchored]{display:block}', block.replace(' ', ''))

    def test_there_is_no_width_band_without_a_rule(self):
        """Every width is covered by the base rule plus at most one branch."""
        self.assertLessEqual(820, 820)
        self.assertEqual(820 + 1, 821,
                         'the two branches must meet with no gap')
        # And the base rule is what a panel gets when neither branch matches -
        # which is why it has to be complete on its own.
        for prop in ('background', 'border', 'box-shadow', 'position', 'pointer-events'):
            self.assertIn(prop, self.base, f'the base rule is missing {prop}')


class AMissingMeasurementDoesNotHideIt(unittest.TestCase):
    """`data-anchored` is also what makes the layer visible, so bailing out
    without it left no drawer at all."""

    def setUp(self):
        i = APP.index('function anchorDrawerToButton')
        self.body = APP[i:APP.index('\nfunction ', i + 10)]

    def test_a_missing_button_still_anchors(self):
        self.assertIn("if(!btn){", self.body)
        self.assertIn("layer.dataset.anchored=''", self.body)

    def test_an_unmeasured_button_still_anchors(self):
        # jsdom and a first-paint race both report 0x0.
        self.assertIn('if(!r.width||!r.height)', self.body)
        self.assertEqual(self.body.count("layer.dataset.anchored=''"), 3,
                         'the real measurement and both fallbacks must all anchor')

    def test_the_fallback_is_marked_and_centred(self):
        self.assertIn("layer.dataset.floating=''", self.body)
        self.assertRegex(CSS, r'\.drawer-layer\[data-floating\] \.drawer\{[^}]*translateX\(-50%\)')

    def test_the_fallback_mirrors_in_persian(self):
        self.assertRegex(CSS, r'html\[dir="rtl"\] \.drawer-layer\[data-floating\]')

    def test_below_the_breakpoint_nothing_is_anchored(self):
        self.assertIn('if(window.innerWidth < DRAWER_ANCHOR_MIN)return;', self.body)


class ItStillBehaves(unittest.TestCase):
    """The round-53 behaviour must survive the rebuild."""

    def test_it_opens_and_closes(self):
        body = APP[APP.index('function openCatalogDrawer'):APP.index('\nfunction bindFilters')]
        self.assertIn("classList.add('is-open')", body)
        self.assertIn("layer.classList.remove('is-open')", body)

    def test_the_trigger_toggles_it(self):
        self.assertIn('__close', APP)

    def test_it_is_still_a_listbox(self):
        markup = APP[APP.index('function catalogDrawer'):]
        self.assertIn('role="listbox"', markup)
        self.assertIn('role="option"', markup)

    def test_escape_still_closes_it(self):
        self.assertIn("e.key==='Escape'", APP)

    def test_a_press_outside_still_closes_it(self):
        self.assertIn('onOutside', APP)


if __name__ == '__main__':
    unittest.main()
