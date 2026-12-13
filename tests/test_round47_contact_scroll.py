"""The contact page stops being as tall as the catalog.

The aside on /contact ends with a card — "If you already know what you need" —
that lists every product in the catalog as a request button. With twelve
products that card alone is taller than the form beside it, so the page grew a
screen of button list at the bottom and the footer moved behind it.

The fix is internal scrolling: the card keeps a bounded height and the list
inside it scrolls. The card immediately above it loses its 3D tilt, because a
panel that tips under the pointer while its contents are being scrolled reads
as the page moving, not the card.

What these tests can check without a layout engine (jsdom has none) is that the
ingredients for internal scrolling are all present and consistent: a cap on the
card, overflow on the list, a flex chain that lets the list shrink, a tab stop
that appears only when the list overflows, and a fallback message for the
people who never see a scrollbar. The things that need real layout — the list
actually intersecting the cap at a given viewport — are pinned as CSS
relationships (a max-height that is a viewport fraction, a min-height of zero
at every level of the chain) so a restyle that breaks the mechanism fails here.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
APP = (PUBLIC / 'app.js').read_text(encoding='utf-8')
CSS = (PUBLIC / 'styles.css').read_text(encoding='utf-8')


def rule(selector, css=None):
    """Every declaration block whose selector list contains this selector.

    Matched as a whole selector in a comma list, so `.contact-scroll-hint`
    does not pick up the `.contact-card-scroll>h3,.contact-scroll-hint{flex:none}`
    rule that happens to name it second. All the blocks are concatenated: the
    question these tests ask is "is this property set anywhere for this
    element", not "which rule wins".
    """
    text = re.sub(r'/\*.*?\*/', '', css if css is not None else CSS, flags=re.S)
    out = []
    for m in re.finditer(r'([^{}]+)\{([^}]*)\}', text):
        selectors = [x.strip() for x in m.group(1).split(',')]
        if selector in selectors:
            out.append(m.group(2))
    return ';'.join(out)


def contact_template():
    return APP[APP.index('function contact()'):APP.index('function render(')]


class TheCardScrolls(unittest.TestCase):

    def test_the_listing_card_is_marked_as_a_scroll_region(self):
        self.assertIn('class="card contact-card contact-card-scroll"', contact_template())

    def test_the_card_has_a_height_cap(self):
        block = rule('.contact-card-scroll')
        self.assertIn('max-height', block,
                      'without a cap the card grows with the catalog again')

    def test_the_cap_is_a_viewport_fraction(self):
        # A fixed pixel cap is wrong at both ends: too tall on a laptop, half a
        # phone screen on a phone. A vh value with a px ceiling scales.
        block = rule('.contact-card-scroll')
        self.assertRegex(block, r'max-height:\s*min\([^)]*vh[^)]*px')

    def test_the_card_is_a_column_that_can_shrink(self):
        block = rule('.contact-card-scroll')
        self.assertIn('display:flex', block)
        self.assertIn('flex-direction:column', block)
        self.assertIn('min-height:0', block,
                      'a flex child defaults to min-height:auto, which refuses '
                      'to shrink below its content and defeats the cap')

    def test_the_card_clips_so_only_the_list_scrolls(self):
        self.assertIn('overflow:hidden', rule('.contact-card-scroll').replace(' ', ''))

    def test_the_list_is_the_scrolling_element(self):
        block = rule('.contact-card-scroll .contact-products')
        self.assertIn('overflow-y:auto', block)

    def test_the_list_can_shrink_inside_the_card(self):
        block = rule('.contact-card-scroll .contact-products')
        self.assertIn('min-height:0', block)
        self.assertRegex(block, r'flex:\s*1 1 auto')

    def test_the_items_do_not_shrink(self):
        # If the eleven buttons compressed to fit, there would be nothing to
        # scroll and the list would look like a squeezed stack.
        self.assertIn('flex:none', rule('.contact-card-scroll .contact-product'))
        for tag in ('h3', 'p'):
            self.assertIn('flex:none', rule('.contact-card-scroll>' + tag),
                          f'the {tag} above the list must not shrink either')

    def test_the_heading_and_the_copy_stay_outside_the_scroll(self):
        # They are siblings of the list, not part of it: the title is what
        # explains the list, and it must not scroll away with it.
        tpl = contact_template()
        i = tpl.index('contact-card-scroll')
        chunk = tpl[i:i + 700]
        self.assertIn('<h3', chunk)
        self.assertLess(chunk.index('<h3'), chunk.index('contact-products'))

    def test_scrolling_past_the_end_does_not_move_the_page(self):
        # overscroll-behavior stops the scroll chaining to the document, which
        # on a trackpad otherwise fires the browser's back gesture on the way
        # up and drags the whole page on the way past the end.
        self.assertIn('overscroll-behavior:contain',
                      rule('.contact-card-scroll .contact-products'))

    def test_a_small_screen_gets_a_shorter_cap(self):
        media = CSS[CSS.index('@media(max-width:900px){.contact-grid'):]
        media = media[:media.index('}\n')]
        self.assertRegex(media, r'\.contact-card-scroll\{max-height:[^}]*vh')


class TheScrollRegionIsReachable(unittest.TestCase):

    def test_the_tab_stop_is_added_by_script_not_markup(self):
        # A focusable box that does not move is a dead stop in the tab order,
        # so it is only a tab stop when it overflows. That is only knowable
        # after layout, which is why it is set from measured heights.
        self.assertNotIn('contact-products" tabindex', contact_template())
        body = APP[APP.index('function bindContactScroll()'):APP.index('function bindContactForm()')]
        self.assertIn("list.setAttribute('tabindex','0')", body)
        self.assertIn("list.removeAttribute('tabindex')", body)

    def test_it_measures_the_overflow(self):
        body = APP[APP.index('function bindContactScroll()'):APP.index('function bindContactForm()')]
        self.assertIn('list.scrollHeight-list.clientHeight', body)

    def test_it_remembers_the_answer_on_the_element(self):
        # The CSS shows the hint off this attribute, so it is the one name
        # both languages agree on: the script writes it, the stylesheet reads
        # it, and a rename in either would leave the hint permanently hidden.
        self.assertEqual(rule('.contact-card-scroll[data-scrollable="true"] .contact-scroll-hint'),
                         'display:block')
        body = APP[APP.index('function bindContactScroll()'):APP.index('function bindContactForm()')]
        self.assertIn("card.setAttribute('data-scrollable'", body)

    def test_the_arrow_keys_move_the_list(self):
        # Arrow keys on a focused overflow div move the page, not the box.
        # A scroll region that takes a tab stop has to take the keys too.
        body = APP[APP.index('function bindContactScroll()'):APP.index('function bindContactForm()')]
        for key in ('ArrowDown', 'ArrowUp', 'PageDown', 'PageUp', 'Home', 'End'):
            self.assertIn(key, body, f'{key} should scroll the list')
        self.assertIn('e.preventDefault()', body)

    def test_the_scroll_respects_reduced_motion(self):
        body = APP[APP.index('function bindContactScroll()'):APP.index('function bindContactForm()')]
        self.assertIn('prefers-reduced-motion: reduce', body)
        self.assertIn("calm?'auto':'smooth'", body)

    def test_it_is_rebound_on_every_visit(self):
        # #app is replaced on each render; a ResizeObserver left on the old
        # node would keep measuring an element that is no longer on the page.
        body = APP[APP.index('function bindContactScroll()'):APP.index('function bindContactForm()')]
        self.assertIn('bindContactScroll.ro.disconnect()', body)

    def test_the_route_calls_it(self):
        # Anchored on the route that starts with app.innerHTML: the two words
        # "path==='/contact'" also appear inside the form's own error handler
        # and in the maintenance exemption, and the first match is not the
        # route. Route 62 added the maintenance branch above it, which is what
        # moved the old anchor.
        route = APP[APP.index("if(path==='/contact'){app.innerHTML"):]
        route = route[:route.index('return}')]
        self.assertIn('bindContactScroll()', route)
        self.assertIn('bindContactForm()', route)

    def test_the_catalog_growing_is_what_triggers_a_recount(self):
        # The list changes height when a product is republished, which does not
        # fire a window resize.
        body = APP[APP.index('function bindContactScroll()'):APP.index('function bindContactForm()')]
        self.assertIn('ResizeObserver', body)
        self.assertIn('bindContactScroll.ro.observe(card)', body)


class TheHintIsHonest(unittest.TestCase):

    def test_there_is_a_hint(self):
        self.assertIn('Scroll this list for the other products.', APP)

    def test_it_is_hidden_until_there_is_something_to_scroll(self):
        # Yes, written as `.contact-card .contact-scroll-hint`: the card's own
        # `.contact-card p{...}` is a specificity step higher and would win on
        # margin and font size if this were a bare class.
        self.assertIn('display:none', rule('.contact-card .contact-scroll-hint'))

    def test_it_appears_only_when_marked_scrollable(self):
        self.assertIn('.contact-card-scroll[data-scrollable="true"] .contact-scroll-hint',
                      CSS)

    def test_it_is_not_announced_twice(self):
        # The list's own focusability and scrollability already tell a screen
        # reader there is more; a second announcement is noise.
        tpl = contact_template()
        self.assertIn('contact-scroll-hint" id="contact-known-hint" aria-hidden="true"',
                      tpl)

    def test_it_is_readable(self):
        # --faint is for de-emphasised metadata; a line that is the only
        # affordance for the list has to be readable.
        self.assertIn('color:var(--muted)', rule('.contact-card .contact-scroll-hint'))

    def test_the_list_is_named(self):
        tpl = contact_template()
        self.assertIn('aria-labelledby="contact-known-title"', tpl)
        self.assertIn('id="contact-known-title"', tpl)


class TheCardAboveIsFlat(unittest.TestCase):

    def aside_cards(self):
        tpl = contact_template()
        return re.findall(r'<div class="card contact-card"[^>]*>', tpl) + \
            re.findall(r'<section class="card contact-card contact-card-scroll"[^>]*>', tpl)

    def test_the_card_above_the_list_does_not_tilt(self):
        above = [c for c in re.findall(r'<div class="card contact-card([^"]*)"([^>]*)>',
                                       contact_template())
                 if 'contact-card-scroll' not in c[0]]
        self.assertTrue(above, 'the "What happens next" card should still be there')
        for _classes, attrs in above:
            self.assertIn('data-no-tilt', attrs,
                          'the card above the scroll region keeps its tilt')

    def test_the_scrolling_card_itself_does_not_tilt(self):
        # A panel that tips while the list inside it scrolls reads as the page
        # moving under the pointer.
        self.assertRegex(contact_template(),
                         r'contact-card-scroll"[^>]*data-no-tilt')

    def test_it_is_an_opt_out_not_a_rule_change(self):
        # The global behaviour is untouched: every other card still tilts.
        self.assertIn("if(el.hasAttribute('data-no-tilt'))return;", APP)
        self.assertIn("'.contact-card'", APP)

    def test_nothing_else_on_the_page_lost_its_tilt(self):
        # The product tiles at the bottom of /contact are cards like any other;
        # the opt-out was applied to two aside panels, not to the page.
        self.assertIn('class="card category-card tilt-hover mouse-light"',
                      contact_template())


if __name__ == '__main__':
    unittest.main()
