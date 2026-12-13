# Round 62, part 8: the brand row and the crowded lists.
#
# Two complaints in one part. The brands section was, in the words of the
# report, "too much scrolling and its marquee does not run" - it was a wrapping
# grid with no marquee at all. And the FAQ and the brand list in the console
# were a wall of open forms; that half is covered by the console's own jsdom
# suite, and what is checked here is the rule it rests on.
#
# This suite is about source and markup: the belt is built by app.js and paced
# after layout, and layout is the one thing jsdom does not have. The rendered
# shape is checked in tests/browser/round62-admin.dom.test.mjs.
import os
import re
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as fh:
        return fh.read()


class TheBrandRowIsABelt(unittest.TestCase):
    """It travels, it loops without a seam, and it is still a row of buttons."""

    def setUp(self):
        self.js = read('public/app.js')
        self.css = read('public/styles.css')

    def test_the_strip_renders_a_belt_not_a_wrapping_grid(self):
        self.assertIn('brandBelt(cards, fa)', self.js,
                      'the brand row no longer goes through the belt')
        self.assertIn('class="brand-belt"', self.js)
        self.assertIn('class="brand-track"', self.js)

    def test_the_old_wrapping_row_is_gone_from_the_render(self):
        """`.brand-picker-row` may stay in the stylesheet (reduced motion puts a
        wrapping row back), but the template must not emit that grid again - a
        grid cannot loop and that is the shape that grew the page."""
        strip = self.js[self.js.index('function brandStrip()'):]
        strip = strip[:strip.index('\n}\n')]
        self.assertNotIn('brand-picker-row', strip)

    def test_the_belt_is_two_identical_halves(self):
        """The whole seamlessness argument rests on this: translating by half
        the track only lands on a matching frame if both halves are equal."""
        self.assertIn('one.repeat(perHalf) + one.repeat(perHalf)', self.js)

    def test_the_animation_translates_by_exactly_half(self):
        self.assertRegex(self.css, r'@keyframes brandScroll\{[\s\S]*?translateX\(-50%\)\}')
        self.assertIn('animation:brandScroll', self.css)

    def test_the_direction_is_mirrored_for_persian(self):
        self.assertIn('@keyframes brandScrollRtl', self.css)
        self.assertRegex(self.css, r'html\[dir="rtl"\] \.brand-track\{animation-name:brandScrollRtl\}')

    def test_it_stops_for_the_keyboard(self):
        """A focused tile that slides out from under the focus ring and off the
        edge is a control a keyboard user cannot use."""
        self.assertIn('.brand-belt:focus-within .brand-track{animation-play-state:paused}',
                      self.css)

    def test_it_does_not_stop_under_the_pointer(self):
        """Round 52's rule, which this belt follows: a ticker that pauses under
        the pointer stops exactly when a visitor moves the mouse across the
        page, which reads as broken. The tiles move slowly enough to click."""
        self.assertNotIn('.brand-belt:hover', self.css)

    def test_it_does_not_take_pointer_events_away(self):
        """The trust strip does, and copying that here would make the tiles
        unclickable - the opposite of a brand picker."""
        block = re.search(r'\.brand-belt\{([^}]*)\}', self.css).group(1)
        self.assertNotIn('pointer-events', block)

    def test_the_speed_is_measured_not_guessed(self):
        """A fixed duration over a track whose length depends on the window is
        a different speed on every screen. The house rule is pixels per second."""
        self.assertIn('BRAND_SPEED_PX_PER_S', self.js)
        self.assertIn('/ BRAND_SPEED_PX_PER_S', self.js)

    def test_the_duplicate_half_is_hidden_from_assistive_tech_and_tab(self):
        self.assertIn("el.setAttribute('aria-hidden', 'true')", self.js)
        self.assertIn("el.setAttribute('tabindex', '-1')", self.js)

    def test_reduced_motion_gets_a_wrapping_row(self):
        block = self.css[self.css.index('@media (prefers-reduced-motion: reduce)'):]
        block = block[:block.index('\n}')]
        self.assertIn('.brand-track{animation:none!important}', block)
        self.assertIn('flex-wrap:wrap', block)
        self.assertIn('[aria-hidden="true"]{display:none}', block,
                      'the duplicate copy would show up as a repeated row')

    def test_one_brand_does_not_travel(self):
        self.assertIn("belt.classList.toggle('is-static', perCopy < 2)", self.js)
        self.assertIn('.brand-belt.is-static .brand-track{animation:none', self.css)

    def test_a_wider_window_re_paces_the_belt(self):
        self.assertIn('paceBrandMarquee(document)', self.js,
                      'resize only re-paces the trust strip')

    def test_the_catalog_paces_the_belt_when_it_paints(self):
        self.assertIn('paceBrandMarquee(app)', self.js)


class TheBrandCopyAttributeIsSafe(unittest.TestCase):
    """The tile markup is smuggled through a data attribute so the pacer can
    repeat exactly what the template drew. That attribute is written into HTML,
    and the brand names in it are operator-editable."""

    def setUp(self):
        self.js = read('public/app.js')

    def test_the_copy_is_escaped_for_an_attribute(self):
        belt = self.js[self.js.index('function brandBelt('):]
        belt = belt[:belt.index('\n}\n')]
        self.assertIn("&quot;", belt, 'a quote in a tagline would end the attribute')
        self.assertIn("&lt;", belt)

    def test_the_tiles_are_escaped_before_they_are_joined(self):
        """Every operator-supplied field in the card goes through esc()."""
        strip = self.js[self.js.index('function brandStrip()'):]
        strip = strip[:strip.index('\n}\n')]
        for pair in ('b.taglineFa : b.tagline', 'b.nameFa : b.name'):
            self.assertIn(f'esc(fa ? {pair})', strip,
                          f'{pair} reaches the page unescaped')
        self.assertIn('esc(b.id)', strip)


class TheCatalogStillKnowsWhatABrandIs(unittest.TestCase):
    """The belt changed how the row is drawn, not what it does."""

    def setUp(self):
        self.js = read('public/app.js')

    def test_the_strip_is_still_websites_only(self):
        strip = self.js[self.js.index('function brandStrip()'):]
        strip = strip[:strip.index('\n}\n')]
        self.assertIn("productFilter !== 'All' && productFilter !== BRAND_CATEGORY", strip)

    def test_an_empty_catalog_still_renders_nothing(self):
        strip = self.js[self.js.index('function brandStrip()'):]
        strip = strip[:strip.index('\n}\n')]
        self.assertIn('if (!available.length) return', strip)

    def test_each_tile_still_carries_its_brand_and_its_count(self):
        strip = self.js[self.js.index('function brandStrip()'):]
        strip = strip[:strip.index('\n}\n')]
        self.assertIn('data-brand-pick=', strip)
        self.assertIn('aria-pressed=', strip)
        self.assertIn('brand-pick-count', strip)

    def test_the_selected_brand_is_still_marked(self):
        strip = self.js[self.js.index('function brandStrip()'):]
        strip = strip[:strip.index('\n}\n')]
        self.assertIn('is-active', strip)


class TheCrowdedListsCollapse(unittest.TestCase):
    """The console side of the same complaint: the FAQ and the brand list were
    a wall of open forms. The rendering is proved in the jsdom suite; this is
    the rule underneath it, which is the part that broke."""

    def setUp(self):
        self.js = read('public/admin/admin.js')

    def test_a_row_records_which_row_is_open_by_position(self):
        self.assertIn('function setRowOpen(kind, index, on)', self.js)
        self.assertIn('open[kind] = on ? [index] :', self.js)

    def test_the_render_actually_passes_the_position(self):
        """This is the bug the suite caught. setRowOpen() stores by index, and
        both render sites called isRowOpen(kind, item) with no index - so every
        real row collapsed again the instant it was opened, and only the
        auto-open blank row ever showed."""
        self.assertIn("isRowOpen('brand', b, i)", self.js)
        self.assertIn("isRowOpen('faq', x, i)", self.js)
        self.assertNotIn("isRowOpen('brand', b)", self.js)
        self.assertNotIn("isRowOpen('faq', x)", self.js)

    def test_a_blank_row_opens_itself(self):
        """A row an operator just added is blank, and a collapsed blank row
        looks like the Add button did nothing."""
        fn = self.js[self.js.index('function isRowOpen('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('return !String(item', fn)

    def test_opening_one_row_closes_the_others(self):
        fn = self.js[self.js.index('function setRowOpen('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('on ? [index]', fn, 'the list is replaced, not appended to')

    def test_a_toggle_does_not_mark_the_form_dirty(self):
        """Opening a row to look at it is not an edit, and a dirty flag here
        would make every page leave warn about unsaved changes."""
        for act in ('brand-toggle', 'faq-toggle'):
            line = [l for l in self.js.split('\n') if f"act==='{act}'" in l][0]
            self.assertNotIn('state.dirty=true', line, f'{act} marks the form dirty')

    def test_a_row_says_whether_it_is_open(self):
        self.assertIn("aria-expanded=\"${open?'true':'false'}\"", self.js)

    def test_the_closed_body_is_really_hidden(self):
        self.assertIn('row-body', self.js)
        self.assertRegex(self.js, r'<div class="row-body"[^>]*\$\{open\?\'\':\' hidden\'\}'
                         r'|<div class="row-body"[^>]*hidden')


if __name__ == '__main__':
    unittest.main()
