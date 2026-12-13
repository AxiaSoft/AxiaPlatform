"""Round 62, part 6: the icon that was 300 pixels wide.

AXIA_ICON builds an <svg> with a viewBox and deliberately no width/height: the
size belongs to the layout. That is only safe if every place an icon can land
has a size in CSS. Most did - buttons, icon buttons, nav links - and the rest
fell through to the browser default, which for a viewBox-only SVG with no CSS
size is 300x150 CSS pixels.

The shield in the Administrators notice was one of those. It sat next to a
single line of text in a panel, rendered at 300px, and looked like a bug in the
markup. It was a hole in the stylesheet: 67 ICON() calls in admin.js pass no
class at all, so 67 chances to land somewhere with no size rule.

These tests pin the default and the ordering it depends on.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'public' / 'admin' / 'admin.css').read_text(encoding='utf-8')
APP = (ROOT / 'public' / 'admin' / 'admin.js').read_text(encoding='utf-8')
ICONS = (ROOT / 'public' / 'icons.js').read_text(encoding='utf-8')


def rules(css):
    """Every selector/declaration pair, comments stripped, in source order."""
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    return [(' '.join(sel.split()), ' '.join(body.split()))
            for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css)]


class AnIconIsNeverUnsized(unittest.TestCase):

    def test_the_icon_helper_does_not_hardcode_a_size(self):
        # If this ever starts emitting width/height, the CSS default stops
        # mattering and the two could disagree. The size belongs to layout.
        start = ICONS.index('window.AXIA_ICON = function')
        body = ICONS[start:ICONS.index('};', start)]
        # Anchored on a space or the angle bracket: `stroke-width=` carries the
        # same substring and is not a size.
        self.assertNotRegex(body, r'(?<![\w-])width=',
                            'AXIA_ICON should not write a width attribute')
        self.assertNotRegex(body, r'(?<![\w-])height=',
                            'AXIA_ICON should not write a height attribute')

    def test_there_is_a_default_size_for_a_bare_icon(self):
        sizes = [body for sel, body in rules(CSS) if sel == '.icon']
        self.assertTrue(sizes, 'no base `.icon` rule - unsized icons default to 300x150')
        self.assertRegex(sizes[0], r'width:\s*\d+px')
        self.assertRegex(sizes[0], r'height:\s*\d+px')

    def test_the_default_is_small_enough_to_sit_next_to_text(self):
        body = [b for sel, b in rules(CSS) if sel == '.icon'][0]
        w = int(re.search(r'width:\s*(\d+)px', body).group(1))
        h = int(re.search(r'height:\s*(\d+)px', body).group(1))
        self.assertLessEqual(w, 24, 'a default icon must fit inline with text')
        self.assertLessEqual(h, 24, 'a default icon must fit inline with text')

    def test_more_specific_sizes_still_win(self):
        """The default must not shrink the icons that are deliberately big.

        `.btn .icon`, `.icon-btn .icon`, `.quick-card .icon` and
        `.empty-icon .icon` all rely on being larger or differently coloured
        than the base, and every one of them is a descendant selector, so all
        of them outrank a bare `.icon`.
        """
        sized = {sel for sel, body in rules(CSS) if '.icon' in sel and 'width' in body}
        for selector in ('.btn .icon', '.icon-btn .icon', '.quick-card .icon',
                         '.empty-icon .icon'):
            self.assertIn(selector, sized,
                          f'{selector} lost its explicit size')
            self.assertTrue(selector.startswith('.') and ' .icon' in selector,
                            f'{selector} must outrank the bare default')

    def test_the_editor_toolbar_glyphs_are_sized(self):
        # `.rte-icon` had no rule at all: ten 300px glyphs in a 32px toolbar.
        sized = [body for sel, body in rules(CSS)
                 if sel == '.rte-btn .rte-icon' and 'width' in body]
        self.assertTrue(sized, 'the editor toolbar glyphs have no size')

    def test_the_administrators_notice_is_the_regression_this_exists_for(self):
        start = APP.index('function adminsHTML()')
        body = APP[start:APP.index('\nfunction ', start + 10)]
        # The shield still ships, it is just sized by the default now.
        self.assertIn("ICON('shield')", body,
                      'the Administrators notice lost its shield')
        # And nothing in this view hardcodes a width on an icon.
        self.assertNotRegex(body, r'<svg[^>]*width="\d{3,}"')


class TheScaleIsSane(unittest.TestCase):
    """No icon anywhere may be written at a three-digit size inline."""

    def test_no_admin_template_paints_a_huge_icon(self):
        offenders = re.findall(r'<svg[^>]*\bwidth="(\d{3,})"', APP)
        self.assertEqual(offenders, [],
                         'an icon is being given a pixel size in the markup')

    def test_icons_are_decorative_for_screen_readers(self):
        # The default must not become the place aria-hidden is forgotten.
        self.assertIn('aria-hidden="true"', ICONS)


if __name__ == '__main__':
    unittest.main()
