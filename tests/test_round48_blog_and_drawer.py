"""The blog is a tab of this site, and the catalog's categories are a drawer.

Two requests, each with one idea behind it.

The blog: it was a separate document. /blog/ was HTML the Python server
rendered with its own stylesheet, so pressing Blog in the header left the
single-page app - a white flash, a rebuilt header, a scroll position that
started at the top of a page the visitor had never seen. It is a route now,
rendered into #app like the catalog or the contact page. The server-rendered
pages stay for crawlers, RSS and shared links; they are generated from the same
article records.

The products drawer: the category filter was a row of pills above the grid.
It is a drawer now, opened from one button, listing every category the
operator defines plus AURION. The grid did not change shape - same cards, same
order, same brand strip, same CTA - only the way a category is chosen.

These read the sources and the stylesheets. The behaviour (does pressing the
button open a dialog, does picking a row filter the grid) is driven in
tests/browser/round48.dom.test.mjs.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
APP = (PUBLIC / 'app.js').read_text(encoding='utf-8')
CSS = (PUBLIC / 'styles.css').read_text(encoding='utf-8')
BLOG_CSS = (PUBLIC / 'blog.css').read_text(encoding='utf-8')
BLOG_PY = (ROOT / 'server' / 'blog.py').read_text(encoding='utf-8')
I18N = (PUBLIC / 'i18n.js').read_text(encoding='utf-8')


def rule(css, selector):
    """Every declaration block whose selector list contains this selector."""
    text = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    out = []
    for m in re.finditer(r'([^{}]+)\{([^}]*)\}', text):
        if selector in [x.strip() for x in m.group(1).split(',')]:
            out.append(m.group(2))
    return ';'.join(out)


def fn(name):
    """The body of a top-level function, by name."""
    i = APP.index('function ' + name + '(')
    depth, j = 0, APP.index('{', i)
    for k in range(j, len(APP)):
        if APP[k] == '{':
            depth += 1
        elif APP[k] == '}':
            depth -= 1
            if depth == 0:
                return APP[i:k + 1]
    raise AssertionError('unbalanced braces around ' + name)


class TheBlogIsARoute(unittest.TestCase):

    def test_the_router_knows_both_blog_addresses(self):
        route = APP[APP.index("if(path==='/blog'"):]
        route = route[:160]
        self.assertIn("path==='/blog'", route)
        self.assertIn("path.startsWith('/blog/')", route)
        self.assertIn('blogRoute(', route)

    def test_the_list_and_a_post_are_different_views(self):
        self.assertIn('function blogIndex(', APP)
        self.assertIn('function blogArticle(', APP)

    def test_the_route_renders_into_the_app(self):
        # The whole point: no document load, the header survives, the URL is a
        # hash the way every other tab's is.
        body = fn('blogRoute')
        self.assertIn('app.innerHTML=', body)
        self.assertNotIn('location.assign', body)
        self.assertNotIn('location.href', body)

    def test_the_blog_uses_the_storefront_page_frame(self):
        index = fn('blogIndex')
        self.assertIn('class="container"', index)
        self.assertIn('page-head', index,
                      'the blog must open with the same head every other tab does')

    def test_it_does_not_use_the_old_standalone_body(self):
        # `.blog-body` is the server-rendered document's class. If the in-app
        # view carried it, the stylesheet's blog-only rules would apply to the
        # storefront chrome.
        self.assertNotIn("classList.add('blog-body')", APP)

    def test_a_post_sets_the_document_title(self):
        """The tab is the site's name, in the page's language (round 52).

        It used to be the headline with the brand appended, which on twelve
        open tabs read as twelve different titles whose only shared part - the
        brand - was the part a narrow tab cuts off first. The headline is on
        the page where it can be read in full; the tab names the site.
        """
        body = fn('blogRoute')
        self.assertEqual(body.count('setSiteTitle'), 2,
                         'both the post and the index must set the tab name')
        self.assertNotIn('document.title=`${a.title}', body)
        self.assertNotIn('${a.title} · ', APP)

    def test_a_slow_post_does_not_overwrite_the_next_page(self):
        # The route awaits a fetch; a visitor who presses Back while it is in
        # flight must not get the post painted over the page they asked for.
        body = fn('blogRoute')
        self.assertGreaterEqual(body.count('currentPath!=='), 1,
                                'both branches should check the route is still current')

    def test_the_styles_are_attached_on_demand(self):
        # blog.css is the reading layout. A visitor who never opens a post
        # should not download prose, table and pull-quote rules.
        self.assertIn('ensureBlogStyles()', fn('blogRoute'))
        body = fn('ensureBlogStyles')
        self.assertIn("assetUrl('blog.css')", body)
        self.assertIn('data-blog-css', body)

    def test_the_cards_link_inside_the_app(self):
        self.assertIn('href="#/blog/${esc(a.slug)}"', fn('blogCard'))

    def test_the_reading_measure_survives_outside_the_blog_body(self):
        # --blog-measure used to be declared only on .blog-body, which the
        # in-app blog does not have; without a root value an article would
        # render at the full 1120px column.
        self.assertIn(':root { --blog-measure: 68ch; }', BLOG_CSS)

    def test_the_card_lift_does_not_fight_the_tilt(self):
        # Both write `transform`, so one silently wins. The 3D tilt is the
        # treatment the rest of the site uses.
        self.assertNotIn('translateY(-4px)', rule(BLOG_CSS, '.blog-card:hover'))


class TheBlogReadsItsOwnData(unittest.TestCase):

    def test_it_prefers_the_shipped_snapshot(self):
        # The static build writes the articles into data/products.js beside the
        # products, so a built site needs no request at all.
        self.assertIn('window.AXIA_STATIC', fn('loadBlogPosts'))
        self.assertIn('snap.articles', fn('loadBlogPosts'))

    def test_it_falls_back_to_the_api_then_to_the_json(self):
        body = fn('loadBlogPosts')
        self.assertIn("api('/api/articles')", body)
        self.assertIn('data/articles.json', body)

    def test_unpublished_posts_never_reach_the_list(self):
        self.assertIn("a.status==='published'", fn('loadBlogPosts'))
        self.assertIn("!a.status", fn('loadBlogPosts'))

    def test_one_post_is_fetched_by_slug(self):
        self.assertIn("'/api/articles/'+encodeURIComponent(slug)", fn('loadBlogPost'))

    def test_a_missing_post_says_so(self):
        self.assertIn('not_found', APP)
        self.assertIn('blogRoute', APP)

    def test_the_list_request_is_de_duplicated(self):
        # Two navigations in the same frame must not fire two requests.
        body = fn('loadBlogPosts')
        self.assertIn('if(blogPostsPromise)return blogPostsPromise', body)

    def test_it_can_render_a_body_that_has_no_html(self):
        # server/blog.py's render_markdown is Python. A record that arrives as
        # markdown (the committed articles.json is exactly that) is converted
        # here instead of printing the raw asterisks.
        self.assertIn('function blogMarkdown(', APP)
        self.assertIn('blogMarkdown(a.body)', fn('withArticleHtml'))

    def test_markdown_is_escaped_before_it_is_marked_up(self):
        """The property, not the spelling.

        Round 59 rewrote `inlineMd` (it had no image support at all), so the
        local variable stopped being called `text`. What must not change is the
        order: escape everything, then apply emphasis to the escaped string.
        """
        body = APP[APP.index('function inlineMd('):]
        body = body[:body.index('\n}')]
        self.assertRegex(body, r'=\s*esc\(\w+\)',
                         'a title with an angle bracket must not open a tag')
        # and the emphasis rules must run on that escaped value, not the input
        escaped_at = body.index('=esc(') if '=esc(' in body else body.index('= esc(')
        strong_at = body.index("'<strong>")
        self.assertLess(escaped_at, strong_at,
                        'emphasis is applied after escaping, never before')

    def test_reading_time_is_estimated_when_absent(self):
        self.assertIn('reading_minutes', fn('withArticleHtml'))


class TheBlogCopyHasOneSource(unittest.TestCase):

    def test_both_languages_are_present(self):
        block = APP[APP.index('const BLOG_COPY='):]
        block = block[:block.index('\n};')]
        for lang in ('fa', 'en'):
            self.assertIn(lang + ':', block)
        fa = block[block.index('fa:'):block.index('en:')]
        en = block[block.index('en:'):]
        for key in ('min_read', 'back', 'empty', 'blog_title', 'blog_lede', 'feed'):
            self.assertIn(key + ":'", fa, 'Persian is missing ' + key)
            self.assertIn(key + ":'", en, 'English is missing ' + key)

    def test_the_app_and_the_server_say_the_same_thing(self):
        # The in-app route and the crawler-facing page are two renderings of
        # one blog. If their words differ, the same post reads differently
        # depending on how you arrived - the exact drift the header suffered.
        pairs = {
            'blog_title': 'blog_title',
            'blog_h1a': 'blog_h1a',
            'blog_h1b': 'blog_h1b',
            'blog_lede': 'blog_lede',
            'min_read': 'min_read',
            'back': 'back',
        }
        py_fa = re.search(r"'fa': \{(.*?)'en':", BLOG_PY, re.S).group(1)
        py_en = BLOG_PY[BLOG_PY.index("'en': {"):]
        js_fa = APP[APP.index('fa:{min_read'):APP.index('en:{min_read')]
        js_en = APP[APP.index('en:{min_read'):]
        js_en = js_en[:js_en.index('}')]
        for key in pairs:
            for py, js, lang in ((py_fa, js_fa, 'fa'), (py_en, js_en, 'en')):
                m = re.search(r"'" + key + r"':\s*'([^']*)'", py)
                self.assertIsNotNone(m, f'{key} missing from blog.py {lang}')
                self.assertIn(m.group(1), js,
                              f'{lang} {key} differs between blog.py and app.js')


class TheCategoriesAreADrawer(unittest.TestCase):

    def test_the_row_of_tabs_is_gone(self):
        # `tabsHtml` built the pill row. It must not be rendered anywhere.
        self.assertNotIn('tabsHtml', APP)
        self.assertNotIn('class="tabs"', fn('catalog'))

    def test_there_is_one_trigger(self):
        self.assertIn('id="catalog-drawer-btn"', APP)
        self.assertEqual(APP.count('id="catalog-drawer-btn"'), 1)

    def test_the_trigger_says_what_is_showing(self):
        # "Which filter am I looking at" must be answerable without opening it.
        self.assertIn('catalog-drawer-current', APP)
        self.assertIn('activeLabel', APP)

    def test_the_drawer_is_a_menu_not_a_dialog(self):
        """Round 53: the report was that it opened like a modal.

        It was one - `role="dialog"`, `aria-modal`, a dimmed backdrop and a
        scroll lock - for a list of four categories that the visitor is meant
        to pick from while still seeing the page. It is a listbox now, the page
        behind stays live, and a tap outside dismisses it.
        """
        body = fn('catalogDrawer')
        self.assertIn('role="listbox"', body)
        self.assertNotIn('role="dialog"', body)
        self.assertNotIn('aria-modal', body)
        self.assertIn('aria-labelledby="drawer-title"', body)
        self.assertIn('role="option"', body,
                      'the rows have to be options inside the listbox')

    def test_it_is_opened_from_the_trigger(self):
        self.assertIn('openCatalogDrawer(', fn('bindFilters'))

    def test_it_lists_every_operator_category(self):
        # The list must come from site.categories, not from a hardcoded pair,
        # or a category added in the console would have no door.
        body = fn('bindFilters')
        self.assertIn('siteCategories()', body)
        self.assertIn('shown.map(', body)

    def test_a_category_with_nothing_published_is_left_out(self):
        body = fn('bindFilters')
        self.assertIn('products.some(p => p.category === c.id && !isAurion(p))', body)

    def test_aurion_is_in_the_drawer(self):
        self.assertIn('AURION_TAB', fn('bindFilters'))

    def test_aurion_is_not_counted_as_a_product(self):
        # It is a showcase card, not a catalog row: counting rows printed "0"
        # next to the one entry that does lead somewhere.
        body = fn('bindFilters')
        self.assertIn("note: AXIA_T('Showcase')", body)

    def test_counts_come_from_the_products_shown(self):
        body = fn('bindFilters')
        self.assertIn('count:', body)
        self.assertIn('products.filter(', body)

    def test_picking_a_row_filters_and_shares(self):
        body = fn('openCatalogDrawer')
        self.assertIn('productFilter=id', body.replace(' ', ''))
        self.assertIn("go('/products'", body)
        self.assertIn('app.innerHTML=catalog()', body)

    def test_escape_closes_it(self):
        self.assertIn("e.key==='Escape'", fn('openCatalogDrawer'))

    def test_the_keyboard_can_leave_it(self):
        """Round 53 removed the Tab trap with the modal.

        Trapping Tab is what a dialog does, because a dialog is a room the page
        is not in. This is a menu over a page the visitor is still using, so
        Tab has to be able to walk out of it exactly as it walks out of the
        header. Escape still closes it.
        """
        body = fn('openCatalogDrawer')
        self.assertNotIn("e.key!=='Tab'", body)
        self.assertIn("e.key==='Escape'", body)
        self.assertIn('.focus()', body, 'opening still moves focus into the list')

    def test_the_page_behind_it_still_scrolls(self):
        body = fn('openCatalogDrawer')
        self.assertNotIn("classList.add('drawer-open')", body)
        self.assertNotIn('body.drawer-open{overflow:hidden}', CSS)

    def test_a_press_outside_closes_it(self):
        """There is no backdrop to click any more, so the page itself is it."""
        body = fn('openCatalogDrawer')
        self.assertIn("addEventListener('pointerdown'", body)
        self.assertIn('onOutside', body)
        self.assertIn('data-drawer-close', fn('catalogDrawer'),
                      'the panel keeps its own close button')


class TheGridDidNotChangeShape(unittest.TestCase):

    def test_the_cards_are_the_same_cards(self):
        cat = fn('catalog')
        self.assertIn('rows.map(card).join(\'\')', cat)

    def test_the_brand_strip_is_untouched(self):
        self.assertIn('${brandStrip()}', fn('catalog'))

    def test_the_cta_is_untouched(self):
        self.assertIn('cta-band', fn('catalog'))

    def test_the_page_head_is_untouched(self):
        self.assertIn('Made to move you', fn('catalog'))

    def test_the_drawer_only_replaces_the_row(self):
        # The catalogue's markup gained one thing - the bar that holds the
        # trigger - where the tab row used to be.
        cat = fn('catalog')
        self.assertIn('${drawerHtml}', cat)
        self.assertNotIn('<div class="tabs">', cat)

    def test_the_filter_state_is_still_in_the_address(self):
        # A filtered catalog must stay shareable and Back must still work.
        self.assertIn("location.hash.includes('/products?category=')", APP)


class TheDrawerIsStyled(unittest.TestCase):

    def test_the_panel_rises_from_the_bottom_edge(self):
        """Round 53: a sheet on a phone, not a sidebar from the side.

        The sidebar version slid in from the inline-start edge, which in
        Persian is the right one - and covered the whole screen height. A sheet
        that rises from the bottom puts the list where the thumb already is and
        leaves the page it belongs to visible above it.
        """
        sheet = CSS[CSS.index('@media (max-width: 820px)', CSS.index('.drawer-layer')):]
        self.assertIn('inset-block-end:0', sheet.replace(' ', ''))
        self.assertIn('translateY(100%)', sheet.replace(' ', ''))
        self.assertIn('max-height:min(72vh,560px)', sheet.replace(' ', ''))
        # And the old full-height sidebar geometry is gone from the phone.
        self.assertNotIn('height:100%', rule(CSS, '.drawer'))

    def test_its_list_scrolls_inside_the_panel(self):
        lst = rule(CSS, '.drawer-list')
        self.assertIn('overflow-y:auto', lst)
        self.assertIn('min-height:0', lst)
        self.assertIn('overscroll-behavior:contain', lst)

    def test_the_head_and_the_close_button_stay_put(self):
        self.assertIn('flex:none', rule(CSS, '.drawer-head'))

    def test_the_active_row_is_marked(self):
        self.assertIn('is-active', CSS)
        self.assertIn('.drawer-item.is-active', CSS)

    def test_it_respects_reduced_motion(self):
        block = CSS[CSS.index('@media(prefers-reduced-motion:reduce){.drawer'):]
        block = block[:block.index('}')]
        self.assertIn('transition:none', block)

    def test_the_strings_are_translated(self):
        for key in ('Browse by category',
                    'Everything in the catalog, grouped the way the console groups it.',
                    'Showing'):
            self.assertIn(f'"{key}"', I18N, f'{key} needs a Persian translation')


class TheLanguageSwitchStillWorks(unittest.TestCase):
    """A route change must translate the new markup like any other render."""

    def test_the_blog_copy_follows_the_document_language(self):
        self.assertIn("document.documentElement.lang==='fa'", fn('blogCopy'))

    def test_the_prose_keeps_the_articles_own_direction(self):
        # An English post inside the Persian site reads left to right, and the
        # chrome stays right to left around it.
        body = fn('blogArticle')
        self.assertIn('dir="${dir}"', body)
        self.assertIn("String(a.language||'fa')==='fa'?'rtl':'ltr'", body)

    def test_the_date_is_formatted_the_same_in_both_languages(self):
        self.assertIn('function blogDate(', APP)
        self.assertIn('padStart(2,\'0\')', fn('blogDate'))


if __name__ == '__main__':
    unittest.main()
