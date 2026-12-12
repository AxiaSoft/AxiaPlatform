"""The site's surface, after the round-45 polish pass.

Nine requests, each with one invariant worth pinning: the logo does not float,
the name is smaller than the emblem, the assistant is off behind one flag, a
weak device loses the glass, oversized panels do not tilt, AURION has a tab,
a card opens the product, the blog is the same site, and the demo console is
fully open.

These read the sources and the built stylesheet rather than driving a browser,
because several of the properties (computed font family, rendered widths under
a media query) are not observable in jsdom. Where a number matters - a
breakpoint, a size - the test asserts the relationship, not the literal value,
so a later restyle does not have to rewrite the test.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
APP = (PUBLIC / 'app.js').read_text(encoding='utf-8')
CSS = (PUBLIC / 'styles.css').read_text(encoding='utf-8')
BLOG_CSS = (PUBLIC / 'blog.css').read_text(encoding='utf-8')
EFFECTS = (PUBLIC / 'effects.js').read_text(encoding='utf-8')
DEMO = (PUBLIC / 'demo-backend.js').read_text(encoding='utf-8')


def css_rule(selector):
    """The first declaration block for an exact selector in styles.css."""
    m = re.search(re.escape(selector) + r'\s*\{([^}]*)\}', CSS)
    return m.group(1) if m else ''


def px(block, prop):
    m = re.search(re.escape(prop) + r'\s*:\s*(\d+)px', block)
    return int(m.group(1)) if m else None


class Logo(unittest.TestCase):
    """No animation, a bigger emblem, a smaller wordmark."""

    def test_the_mark_does_not_float(self):
        self.assertNotIn('floatmark', CSS,
                         'the header emblem must not animate')
        self.assertNotIn('animation', css_rule('.brand-mark'))

    def test_the_mark_keeps_no_glow(self):
        # A drop-shadow on a still mark reads as a blurry edge, not depth.
        self.assertNotIn('drop-shadow', css_rule('.brand-mark'))

    def test_the_emblem_is_larger_than_before(self):
        # It was 33px, which the wordmark overpowered.
        self.assertGreaterEqual(px(css_rule('.brand-mark'), 'width'), 40)

    def test_the_wordmark_renders_shorter_than_the_emblem(self):
        # The two are different files at different aspect ratios: the emblem is
        # 132x132 (square, so its height is its width), the wordmark is 208x44
        # (4.73:1, so its height is width/4.73). Comparing widths would be the
        # wrong question - a 72px-wide wordmark is only 15px tall next to a
        # 42px emblem. Height is what makes the mark read as the logo.
        mark_h = px(css_rule('.brand-mark'), 'height')
        header_word = re.search(
            r'\.topbar \.brand-wordmark\{width:(?:clamp\()?[^;}]*', CSS).group(0)
        widest = max(int(n) for n in re.findall(r'(\d+)px', header_word))
        wordmark_h = widest / 4.73
        self.assertLess(wordmark_h, mark_h,
                        f'a {widest}px wordmark is {wordmark_h:.1f}px tall, '
                        f'which must be under the {mark_h}px emblem')

    def test_every_small_screen_override_keeps_that_order(self):
        # The bug class here is a later media query re-growing the wordmark
        # until it overshadows the emblem again. Heights, for the reason above.
        pairs = re.findall(
            r'\.brand-mark\{width:(\d+)px;height:(\d+)px\}\.brand-wordmark\{width:(\d+)px\}',
            CSS)
        self.assertTrue(pairs, 'expected at least one paired override')
        for mark_w, mark_h, word_w in pairs:
            self.assertLess(int(word_w) / 4.73, int(mark_h),
                            f'at this breakpoint the {word_w}px wordmark renders '
                            f'{int(word_w)/4.73:.1f}px tall against a {mark_h}px mark')


class AssistantOff(unittest.TestCase):
    """One flag, and the whole feature follows it."""

    def test_there_is_one_flag_and_it_is_off(self):
        self.assertIn('const XIONA_ENABLED = false;', APP)

    def test_the_launcher_is_hidden_not_removed(self):
        # Removing the element left `#chat-launcher` meaning different things
        # depending on a feature flag; hiding it is not focusable or announced.
        block = APP[APP.index('if(!XIONA_ENABLED){\n  $$'):]
        block = block[:block.index('const launcher=')]
        self.assertIn('hidden=true', block)
        self.assertNotIn('.remove()', block)

    def test_the_flag_is_declared_before_apply_chrome_reads_it(self):
        # A `const` at module scope is hoisted but uninitialised, so reading it
        # from a function that runs earlier throws. This was a real regression:
        # the flag lived beside the launcher binding, applyChrome() read it, the
        # page threw and the launcher stayed visible.
        self.assertLess(APP.index('const XIONA_ENABLED'),
                        APP.index('function applyChrome()'))

    def test_apply_chrome_does_not_undo_the_hide(self):
        # applyChrome() rewrites `hidden` from the site setting and used to set
        # it straight back to false.
        i = APP.index("const chat = $('#chat-launcher');")
        self.assertIn('!XIONA_ENABLED', APP[i:i + 200])

    def test_the_loader_is_gated(self):
        start = APP.index('function loadXiona()')
        body = APP[start:start + 260]
        self.assertIn('if(!XIONA_ENABLED)return', body,
                      'the 66KB script must not load behind a closed panel')

    def test_no_pointer_handler_starts_the_download_when_off(self):
        # The launcher's pointerenter is what fetched the script on first
        # approach; it must be bound to the gated element, not to the page.
        self.assertIn("const launcher=XIONA_ENABLED?", APP)
        self.assertIn("if(launcher)['pointerenter'", APP)


class LowPower(unittest.TestCase):

    def test_the_flag_is_written_to_the_root(self):
        self.assertIn("root.dataset.perf=low?'low':'high'", APP)

    def test_it_can_be_overridden_by_the_visitor(self):
        self.assertIn("asked==='low'||asked==='high'", APP)

    def test_a_weak_device_loses_the_glass(self):
        for selector in ('.topbar', '.card'):
            block = CSS[CSS.index('html[data-perf="low"]'):]
            self.assertIn(selector, block)

    def test_the_glass_is_actually_disabled(self):
        start = CSS.index('html[data-perf="low"] .topbar,')
        block = CSS[start:start + 700]
        self.assertIn('backdrop-filter: none !important', block)

    def test_the_ambient_blur_is_dropped(self):
        # Two fixed 90px blurs across the viewport are the single most
        # expensive paint on the page.
        self.assertIn('html[data-perf="low"] .ambient { display: none; }', CSS)

    def test_effects_js_treats_low_power_as_reduced_motion(self):
        self.assertIn('root.dataset.perf === \'low\'', EFFECTS)
        self.assertIn('reduced.matches || lowPower()', EFFECTS)

    def test_one_weak_signal_is_not_enough(self):
        """Round 53 raised the sensitivity, not the certainty.

        The bars moved down - a 4-core 2GB phone now counts as weak, where it
        used to keep the glass - because the report was that glass was not
        auto-disabling on devices it should. What did not change is the rule
        that a single circumstantial number is not proof: the score has to
        reach the threshold, and an unreported value is unknown rather than
        zero.
        """
        self.assertRegex(APP, r'return weak\s*>=\s*3;')
        # Two cores alone still scores 2, which is not enough on its own.
        self.assertRegex(APP, r'if\(cores\s*<=\s*2\)\s*weak\s*\+=\s*2;')
        # Nothing reported is not "weak", it is unknown.
        self.assertIn('if(!known)return false;', APP)
        # And a reported floor is still unambiguous.
        self.assertRegex(APP, r'if\(!known\)return false;\s*return weak\s*>=\s*3;')

    def test_save_data_is_trusted_on_its_own(self):
        self.assertIn('if(saveData)return true;', APP)


class TiltIsBounded(unittest.TestCase):

    def test_there_are_limits(self):
        self.assertIn('TILT_MAX_W=', APP)
        self.assertIn('TILT_MAX_H=', APP)

    def test_a_too_big_element_does_not_tilt(self):
        start = APP.index('function tiltTo(')
        body = APP[start:start + 900]
        self.assertIn('r.width>TILT_MAX_W||r.height>TILT_MAX_H', body)

    def test_it_still_lights_a_big_element(self):
        # The pointer light is cheap and reads as feedback; only the 3D tip is
        # dropped.
        start = APP.index('function tiltTo(')
        body = APP[start:start + 900]
        gate = body[body.index('TILT_MAX_W'):body.index('const k=strength')]
        self.assertIn('is-lit', gate)

    def test_the_logos_are_exempt(self):
        # They are small and the tilt is the point of them.
        self.assertIn("const isLogo=el.classList.contains('hero-logo')", APP)

    def test_the_classes_are_not_the_trigger(self):
        # `is-tilting` is added only inside tiltTo, so the gate above is
        # authoritative; adding it in applyTiltClasses would bypass the gate.
        self.assertEqual(APP.count("classList.add('is-tilting')"), 1)


class AurionTab(unittest.TestCase):

    def test_there_is_a_tab(self):
        # Round 48 replaced the row of pills with a drawer. What this test
        # protects is not "there is a button with this attribute" - that was
        # the row's shape - but that AURION is offered as a filter the visitor
        # can pick, wherever the picker lives.
        self.assertIn('AURION_TAB', APP)
        self.assertRegex(APP, r"id:\s*AURION_TAB|data-filter=\"\$\{AURION_TAB\}")

    def test_it_is_declared_before_it_is_read(self):
        # A module-scope const is hoisted but uninitialised, so reading it from
        # a function that runs earlier throws - the products page went blank
        # for exactly this.
        decl = APP.index('const AURION_TAB')
        first = APP.index('AURION_TAB', APP.index('function catalog()'))
        self.assertLess(decl, APP.index('function catalog()'),
                        'AURION_TAB must be declared before catalog() is defined')
        self.assertGreater(first, decl)

    def test_the_tab_filters_rather_than_appends(self):
        # Mixing a showcase concept into a list of buildable products would
        # make the grid lie about what can be ordered.
        self.assertIn('productFilter===AURION_TAB', APP)

    def test_the_card_is_drawn(self):
        self.assertIn('function aurionCard()', APP)
        self.assertIn('data-aurion-card', APP)

    def test_the_card_opens_the_aurion_page(self):
        self.assertIn("location.hash='#/aurion'", APP)


class CardOpensTheProduct(unittest.TestCase):

    def test_the_card_body_opens_the_preview(self):
        # It used to navigate to /products/<slug>, a page of text about the
        # product rather than the product.
        marker = "const cardEl=e.target.closest('[data-open-product]')"
        i = APP.index(marker)
        line = APP[i:i + 300]
        self.assertIn('openPreview(', line)
        self.assertNotIn("location.hash='#/products/'", line)

    def test_the_details_button_still_reaches_the_page(self):
        self.assertIn('href="#/products/${esc(p.slug)}"', APP)

    def test_a_control_inside_the_card_keeps_its_own_behaviour(self):
        self.assertIn("!e.target.closest('a,button,[data-order]')", APP)

    def test_the_keyboard_does_the_same_thing(self):
        # The Enter/Space handler on a focused card must match the click.
        i = APP.index("[data-open-product]');if(!cardEl")
        block = APP[i:i + 260]
        self.assertIn('openPreview(', block)


class BlogIsPartOfTheSite(unittest.TestCase):

    def test_it_uses_the_storefront_measure(self):
        # A narrower column than the rest of the site was most of why the blog
        # felt like a different product.
        self.assertIn('width: min(1120px, 89vw)', BLOG_CSS)

    def test_its_cards_are_storefront_glass(self):
        block = re.search(r'\.blog-card \{[^}]*\}', BLOG_CSS).group(0)
        self.assertIn('backdrop-filter', block)
        self.assertIn('border-radius: var(--radius)', block)

    def test_its_cards_tilt(self):
        self.assertIn("'.blog-card'", APP)

    def test_the_pointer_root_is_whichever_page_is_loaded(self):
        self.assertIn('function pointerRoot()', APP)
        self.assertIn("document.querySelector('main.blog-main')", APP)

    def test_low_power_drops_the_blur_there_too(self):
        self.assertIn('html[data-perf="low"] .blog-card', BLOG_CSS)


class LanguageToggleFont(unittest.TestCase):

    def test_latin_labels_keep_the_latin_face(self):
        # Under lang="fa" every element is forced to Vazirmatn; the toggle
        # shows "EN" in that mode and read as a foreign label.
        #
        # The family is quoted here because the @font-face declares it quoted
        # (`font-family: "Inter"`). Unquoted works too - CSS treats an
        # identifier as a family name - but a test that demands the unquoted
        # spelling passes against a stylesheet that would not actually match
        # the face it ships.
        i = CSS.index('html[lang="fa"] .language-toggle')
        self.assertIn('font-family: "Inter"', CSS[i:i + 600])

    def test_the_rule_is_limited_to_latin_controls(self):
        i = CSS.index('html[lang="fa"] .language-toggle')
        head = CSS[max(0, i - 700):i]
        self.assertIn('Latin', head)

    def test_the_button_does_not_resize_between_labels(self):
        # Both labels are now two Latin capitals ("EN" and "FA"), so they are
        # the same width by construction. The minimum stays anyway: the button
        # sits in a row of icons and must not be sized by whichever pair the
        # font happens to render wider.
        block = css_rule('.language-toggle')
        self.assertIn('min-width', block)
        # The Persian-mode rule overrides size and weight, so it has to restate
        # the width or the toggle would shrink the moment the page flipped.
        fa = CSS[CSS.index('html[lang="fa"] .language-toggle {'):]
        self.assertIn('min-width', fa[:400])


class DemoConsoleIsOpen(unittest.TestCase):

    def test_the_demo_user_carries_permissions(self):
        # Without the array the console's can() answered false for everything
        # and the demo opened with an empty sidebar.
        self.assertIn('permissions: DEMO_PERMISSIONS', DEMO)

    def test_it_grants_every_console_page(self):
        perms = set(re.findall(r"'([a-z]+)'",
                               re.search(r'DEMO_PERMISSIONS = \[(.*?)\];',
                                         DEMO, re.S).group(1)))
        self.assertEqual(perms, {'support', 'customers', 'sales', 'catalog',
                                 'content', 'activity', 'admins'})


if __name__ == '__main__':
    unittest.main()
