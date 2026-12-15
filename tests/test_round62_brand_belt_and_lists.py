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


class TheBrandRowIsAGrid(unittest.TestCase):
    def test_brand_cards_are_static_and_rendered_once(self):
        js = read('public/app.js')
        strip = js[js.index('function brandStrip()'):]
        strip = strip[:strip.index('\n}\n')]
        self.assertIn('class="brand-picker-row"', strip)
        self.assertIn("}).join('')", strip)
        self.assertNotIn('brandBelt', js)
        self.assertNotIn('paceBrandMarquee', js)
        css = read('public/styles.css')
        self.assertIn('.brand-picker-row {', css)
        self.assertNotIn('.brand-track', css)
        for field in ('b.taglineFa : b.tagline', 'b.nameFa : b.name'):
            self.assertIn(f'esc(fa ? {field})', strip)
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
