"""Round 62, part 10: the console is a viewport, not a document.

The complaint was that crowding the console made the whole page scroll - the
top bar drifted away, the sidebar went with it, and reaching the save button
meant scrolling past the thing you were editing.

The fix is a layout, not a rule per page: html/body are exactly one viewport
tall, the shell is a flex row that cannot overflow, and the ONLY scroll
container is `.content`. A page that is too long now scrolls inside its own
column while the sidebar and the top bar stay where they are.

These tests pin the parts of that chain that are easy to break silently.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / 'public' / 'admin' / 'admin.css').read_text(encoding='utf-8')


def rules(css):
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    return [(' '.join(sel.split()), ' '.join(body.split()))
            for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css)]


def base_rule(selector):
    """The FIRST declaration block for an exact selector.

    The first one matters: a media query later in the file may adjust the same
    selector (the phone top bar is 62px, the desktop one is 71px), and this
    module is about the base layout those overrides sit on.
    """
    found = [body for sel, body in rules(CSS) if sel == selector]
    return found[0] if found else ''


def rule(selector):
    """Every declaration block for an exact selector, joined.

    A base rule can be split across two blocks (the dynamic-height pair is),
    so the assertions read all of them in source order.
    """
    found = [body for sel, body in rules(CSS) if sel == selector]
    return ' '.join(found)


class ThePageItselfCannotScroll(unittest.TestCase):

    def test_the_document_is_one_viewport_tall(self):
        both = [b for sel, b in rules(CSS) if sel in ('html,body', 'html, body')]
        self.assertTrue(both, 'html and body are not pinned to the viewport')
        self.assertIn('height:100%', both[0])

    def test_the_shell_does_not_grow_past_the_viewport(self):
        shell = rule('.admin-shell')
        self.assertIn('height:100vh', shell)
        self.assertIn('overflow:hidden', shell,
                      'the shell must clip, or tall content scrolls the page')
        self.assertIn('display:flex', shell)

    def test_the_shell_prefers_the_dynamic_viewport_height(self):
        # 100vh on a phone is the height with the address bar retracted, so a
        # 100vh shell hides its last 60px behind the browser toolbar.
        shell = rule('.admin-shell')
        self.assertIn('100dvh', shell,
                      'a phone needs dvh, not vh')

    def test_the_dynamic_height_comes_after_the_fallback(self):
        # Order matters: a browser that understands dvh must see it last.
        shell = rule('.admin-shell')
        self.assertLess(shell.index('100vh'), shell.index('100dvh'),
                        'the vh fallback must be declared first')

    def test_the_workspace_is_a_flex_column_that_can_shrink(self):
        ws = rule('.workspace')
        self.assertIn('display:flex', ws)
        self.assertIn('flex-direction:column', ws)
        self.assertIn('min-height:0', ws,
                      'without min-height:0 a flex child refuses to shrink '
                      'and pushes the page instead of scrolling')

    def test_the_workspace_no_longer_sets_its_own_height(self):
        ws = rule('.workspace')
        self.assertNotIn('min-height:100vh', ws,
                         'a 100vh min-height inside a 100vh shell is a 2-screen page')

    def test_the_content_column_is_the_scroll_container(self):
        content = rule('.content')
        self.assertIn('overflow-y:auto', content,
                      'the content column must be the thing that scrolls')
        self.assertIn('min-height:0', content)
        self.assertIn('flex:1 1 auto', content)

    def test_scrolling_the_content_does_not_scroll_the_page_behind_it(self):
        self.assertIn('overscroll-behavior:contain', rule('.content'))

    def test_the_topbar_never_shrinks(self):
        bar = rule('.topbar')
        self.assertIn('flex:0 0 auto', bar,
                      'the top bar must keep its height in a flex column')

    def test_the_scrollbar_does_not_shift_the_layout(self):
        # Every page gain and loss of a scrollbar would otherwise shift the
        # whole console 15px sideways when moving between a short and a long page.
        self.assertIn('scrollbar-gutter:stable', rule('.content'))


class OnlyTheCrowdedRegionScrolls(unittest.TestCase):
    """Where a region has its own content, the region scrolls - not the page."""

    def test_the_table_wrapper_scrolls_in_both_directions(self):
        body = rule('.table-wrap')
        self.assertIn('overflow:auto', body)

    def test_the_editor_surface_scrolls_within_a_bounded_height(self):
        body = rule('.rte-surface')
        self.assertIn('overflow:auto', body)
        self.assertRegex(body, r'max-height:\s*\d+vh',
                         'an unbounded editor grows the content column forever')

    def test_the_modal_cannot_be_taller_than_the_screen(self):
        body = rule('.modal')
        self.assertRegex(body, r'max-height:min\(90vh',
                         'a modal taller than the screen hides its own actions')

    def test_the_support_thread_has_its_own_scroller(self):
        body = rule('.thread')
        self.assertIn('overflow:auto', body)
        self.assertIn('max-height', body)

    def test_the_sidebar_stays_pinned_to_the_viewport_on_a_phone(self):
        # Inside a flex column a `fixed` child positions against the viewport
        # only if it says where its edges are; the drawer needs top AND bottom.
        m = re.search(r'@media\(max-width:760px\)\{(.*?)\n\}?\s*$', CSS, re.S)
        block = m.group(1) if m else CSS
        idx = block.find('.sidebar{')
        self.assertGreater(idx, -1, 'no mobile sidebar rule')
        body = block[idx:block.find('}', idx)]
        self.assertIn('top:0', body)
        self.assertIn('bottom:0', body)


class TheLoginPageStillWorks(unittest.TestCase):
    """The login and denied views are not inside the shell and must not be
    squashed to a viewport height with no way to scroll."""

    def test_the_login_wrap_can_be_taller_than_the_screen(self):
        body = rule('.login-wrap')
        self.assertIn('min-height:100vh', body)
        # A fixed height here would clip the setup instructions on a short
        # screen with no way to scroll to them. Anchored on the declaration
        # boundary, because `min-height:100vh` contains the same substring.
        self.assertIsNone(re.search(r'(?<!min-)height:100vh', body),
                          'the login page must not be a fixed viewport height')


if __name__ == '__main__':
    unittest.main()
