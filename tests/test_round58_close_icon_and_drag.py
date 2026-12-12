"""Round 58: the close glyph was sitting high, and the sheet could not be dragged.

Two complaints, one shared theme - a control that does not behave the way it
looks like it should.

**The x in the close buttons.** `.close-button` had a width, a height and a
border, and nothing else. With no `display`, the button stayed an inline-block
holding an *inline* `<svg>`; `.icon` gives every icon `vertical-align:-0.125em`
so it sits on the text baseline, and a baseline sits below the vertical centre
of its content box. The glyph therefore landed a few pixels above the middle of
its own button - visible, and reported. `.icon-button` had already solved this
pattern with `display:grid; place-items:center`; `.close-button` never got it.
The fix is the same three declarations, plus `padding:0` to drop the UA's
asymmetric default and `line-height:1` to stop an empty line box adding height.

**The drawer could not be dragged.** The phone panel is a sheet with a grab
handle drawn on it, and the handle was a promise nothing kept. Dragging it now
dismisses the sheet, subject to restrictions that exist to keep the list usable:

  * only below the anchor breakpoint - on a desktop there is no edge to push
    the panel off;
  * only from the handle or the header - a drag that begins in the list has to
    be a scroll, or a long category list becomes unreadable on a phone;
  * only from a press that did not begin on a control - the x lives in the
    header and must stay a tap target;
  * committed by distance *or* velocity, because a slow deliberate push and a
    quick short throw are the same intent expressed differently.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
APP = (PUBLIC / 'app.js').read_text(encoding='utf-8')
CSS = (PUBLIC / 'styles.css').read_text(encoding='utf-8')


def rule(selector):
    i = CSS.index(selector + '{')
    return CSS[i:CSS.index('}', i)]


def drag_function():
    i = APP.index('function bindDrawerDrag')
    return APP[i:APP.index('\n}\n', i)]


class TheCloseGlyphIsCentred(unittest.TestCase):
    """The reported defect."""

    def setUp(self):
        self.rule = rule('.close-button')

    def test_the_button_lays_its_content_out(self):
        self.assertIn('display:grid', self.rule,
                      'without a display the button stays an inline-block and the icon rides the baseline')

    def test_the_content_is_centred(self):
        self.assertIn('place-items:center', self.rule)

    def test_the_browser_padding_is_removed(self):
        # The UA default is 1px 6px - asymmetric, and it shifts the box.
        self.assertIn('padding:0', self.rule)

    def test_the_line_box_adds_no_height(self):
        self.assertIn('line-height:1', self.rule)

    def test_the_icon_is_taken_off_the_baseline(self):
        self.assertRegex(CSS, r'\.close-button \.icon[^{]*\{[^}]*display:\s*block')

    def test_it_keeps_its_square_shape(self):
        # The centring must not have been bought by changing the footprint the
        # header row was measured against in round 52.
        self.assertIn('width:32px', self.rule)
        self.assertIn('height:32px', self.rule)

    def test_all_four_layout_properties_are_present_together(self):
        """The defect was the absence of layout, so absence is what to assert.

        Any one of these on its own would have been a partial patch; the rule
        needs all four to reliably centre a baseline-aligned inline svg.
        """
        for prop in ('display:grid', 'place-items:center', 'padding:0', 'line-height:1'):
            self.assertIn(prop, self.rule, f'{prop} is missing from .close-button')


class TheSheetCanBeDragged(unittest.TestCase):

    def setUp(self):
        self.body = drag_function()

    def test_the_drag_exists(self):
        self.assertIn('pointerdown', self.body)
        self.assertIn('pointermove', self.body)
        self.assertIn('pointerup', self.body)

    def test_it_is_bound_to_the_open_panel(self):
        self.assertIn('bindDrawerDrag(layer, panel, close)', APP)

    def test_it_only_applies_where_the_panel_is_a_sheet(self):
        self.assertIn('window.innerWidth>=DRAWER_ANCHOR_MIN', self.body)

    def test_it_starts_on_the_handle_or_the_header_only(self):
        # `e.target===panel` is the grab handle: it is a pseudo-element, so a
        # press on it reports the panel itself as the target.
        self.assertIn('e.target===panel', self.body)
        self.assertIn('head.contains(e.target)', self.body)

    def test_a_drag_in_the_list_is_a_scroll(self):
        self.assertIn("if(!inHandle && !inHead)return;", self.body)

    def test_a_control_in_the_header_stays_a_tap_target(self):
        self.assertIn("closest('button,a,input,textarea,select')", self.body)

    def test_the_panel_follows_the_finger(self):
        self.assertIn('translateY(${offset}px)', self.body)

    def test_the_sheet_cannot_be_lifted_off_the_bottom_edge(self):
        self.assertIn('Math.max(0, e.clientY-startY)', self.body)

    def test_it_commits_on_distance(self):
        self.assertIn('DRAWER_DRAG_COMMIT', self.body)
        self.assertIn('height*DRAWER_DRAG_COMMIT', self.body)

    def test_it_commits_on_velocity_too(self):
        # A short quick throw and a long slow push are the same gesture.
        self.assertIn('DRAWER_DRAG_FLICK', self.body)
        self.assertIn('velocity > DRAWER_DRAG_FLICK', self.body)

    def test_the_two_thresholds_are_sane(self):
        commit = float(re.search(r'DRAWER_DRAG_COMMIT=([\d.]+)', APP).group(1))
        flick = float(re.search(r'DRAWER_DRAG_FLICK=([\d.]+)', APP).group(1))
        self.assertTrue(0.2 <= commit <= 0.5, f'a third-ish, not {commit}')
        self.assertTrue(0.3 <= flick <= 1.2, f'a throw, not a nudge: {flick}')

    def test_a_cancelled_drag_snaps_back(self):
        self.assertIn("panel.style.transform=''", self.body)

    def test_it_keeps_receiving_moves_when_the_finger_outruns_it(self):
        self.assertIn('setPointerCapture', self.body)

    def test_closing_cleans_up_an_in_flight_drag(self):
        self.assertIn('endDrag()', APP)
        self.assertIn("panel.classList.remove('is-dragging')", self.body)


class TheDragLooksLikeADrag(unittest.TestCase):
    """CSS half: without these the gesture never reaches the script."""

    def test_the_header_claims_the_vertical_gesture(self):
        # Without `touch-action:none` the browser takes the drag for a scroll
        # and the panel never sees it.
        self.assertRegex(CSS, r'\.drawer-head\{[^}]*touch-action:none')

    def test_the_list_keeps_normal_scrolling(self):
        """`touch-action:none` must be scoped to the header, not the panel.

        If it were on `.drawer` the entire category list would stop scrolling
        under a thumb - trading one broken gesture for another.
        """
        panel = CSS[CSS.index('@media (max-width: 820px)'):]
        panel = panel[panel.index('.drawer{'):panel.index('}', panel.index('.drawer{'))]
        self.assertNotIn('touch-action', panel,
                         'the sheet itself must not claim the gesture')

    def test_a_drag_has_no_transition_under_the_finger(self):
        self.assertRegex(CSS, r'\.drawer\.is-dragging\{[^}]*transition:none')

    def test_the_handle_says_it_is_grabbable(self):
        self.assertRegex(CSS, r'\.drawer-head\{[^}]*cursor:grab')

    def test_it_says_so_when_held(self):
        self.assertRegex(CSS, r'\.drawer\.is-dragging \.drawer-head\{[^}]*cursor:grabbing')


class NothingElseBroke(unittest.TestCase):

    def test_the_drawer_is_still_solid(self):
        body = rule('.drawer')
        self.assertIn('background:var(--surface2)', body)

    def test_it_is_still_not_modal(self):
        # Round 53's contract: no scrim, no scroll lock, no focus trap.
        self.assertNotIn('aria-modal', APP[APP.index('function catalogDrawer'):][:4000])
        self.assertNotIn('focus-trap', CSS)

    def test_outside_press_still_closes(self):
        self.assertIn('document.addEventListener(\'pointerdown\',onOutside,true)', APP)

    def test_escape_still_closes(self):
        self.assertIn("e.key==='Escape'", APP)


if __name__ == '__main__':
    unittest.main()
