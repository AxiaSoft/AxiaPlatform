"""Round 62, part 5: the occasion themes.

The administrator picks an occasion in the console and the public site wears its
palette. The palette lives in two places on purpose - server/site_settings.py,
which validates the id, and public/app.js, which paints before /api/site has
answered - and two copies of a list drift unless something checks them.

These tests are that something. They also pin the behaviour that makes the
feature honest: an unset occasion must not repaint anything, an unknown id must
be refused rather than stored, and `subtle` must leave the page background alone.
"""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))

import site_settings  # noqa: E402

APP = (ROOT / 'public' / 'app.js').read_text(encoding='utf-8')
CSS = (ROOT / 'public' / 'styles.css').read_text(encoding='utf-8')
ADMIN = (ROOT / 'public' / 'admin' / 'admin.js').read_text(encoding='utf-8')

IRANIAN = {'nowruz', 'yalda', 'ramadan', 'eid_fitr', 'eid_ghadir',
           'chaharshanbe_suri', 'sizdah_bedar', 'muharram'}
GLOBAL = {'new_year', 'christmas', 'valentine', 'halloween',
          'eid_mubarak', 'diwali', 'lunar_new_year'}


def palette_keys(js, name):
    """The TOP-LEVEL keys of a literal object in app.js, in source order.

    Only depth 1 counts. A regex over the whole body also matches the fields of
    each palette (`accent`, `glow`, ...), which are not occasion ids.
    """
    start = js.index(f'const {name}=')
    open_at = js.index('{', start)
    keys, depth, token = [], 0, ''
    i = open_at
    while i < len(js):
        ch = js[i]
        if ch == '{':
            depth += 1
            token = ''
        elif ch == '}':
            depth -= 1
            if depth == 0:
                break
            token = ''
        elif ch == ',':
            token = ''
        elif ch == ':' and depth == 1 and token.strip():
            keys.append(token.strip().strip("'"))
            token = ''
        else:
            token += ch
        i += 1
    return keys


class TheTwoListsAgree(unittest.TestCase):

    def test_the_browser_knows_every_occasion_the_server_accepts(self):
        server = set(site_settings.OCCASIONS)
        browser = set(palette_keys(APP, 'OCCASION_PALETTES'))
        self.assertEqual(server - browser, set(),
                         'the site cannot paint an occasion the console offers')
        self.assertEqual(browser - server, set(),
                         'the site ships a palette the console cannot select')

    def test_the_console_offers_every_occasion_the_server_accepts(self):
        admin = set(re.findall(r"\{id:'([a-z_]+)',label:", ADMIN))
        self.assertEqual(set(site_settings.OCCASIONS) - admin, set(),
                         'an occasion exists that no chip offers')
        self.assertEqual(admin - set(site_settings.OCCASIONS), set(),
                         'a chip offers an occasion the server would refuse')

    def test_the_colours_are_the_same_in_both_copies(self):
        """A palette that differs between the two is a theme that changes when
        the network answers - the worst of both worlds."""
        server = site_settings.OCCASIONS
        start = APP.index('const OCCASION_PALETTES=')
        body = APP[start:APP.index('window.AXIA_OCCASIONS=')]
        for key, spec in server.items():
            if key == 'none':
                continue
            m = re.search(r"\b" + key + r":\{([^}]*)\}", body)
            self.assertIsNotNone(m, f'{key} has no palette in app.js')
            chunk = m.group(1)
            for field in ('accent', 'accentSoft'):
                self.assertIn(f"{field}:'{spec[field]}'", chunk,
                              f'{key}.{field} differs between server and site')


class EveryOccasionIsUsable(unittest.TestCase):

    def test_each_occasion_has_both_languages(self):
        for key, spec in site_settings.OCCASIONS.items():
            if key == 'none':
                continue
            self.assertTrue(spec['label'], f'{key} has no English label')
            self.assertTrue(spec['labelFa'], f'{key} has no Persian label')
            # Persian text must actually be Persian, not a transliteration.
            self.assertRegex(spec['labelFa'], r'[\u0600-\u06FF]',
                             f'{key}.labelFa is not in Persian')

    def test_each_occasion_has_a_complete_palette(self):
        for key, spec in site_settings.OCCASIONS.items():
            if key == 'none':
                continue
            for field in ('accent', 'accentSoft', 'glow', 'bg', 'surface', 'ink'):
                self.assertTrue(spec[field], f'{key} is missing {field}')
            for field in ('accent', 'accentSoft', 'ink'):
                self.assertRegex(spec[field], r'^#[0-9a-f]{6}$',
                                 f'{key}.{field} is not a hex colour')
            for field in ('glow', 'surface'):
                self.assertRegex(spec[field], r'^rgba\(',
                                 f'{key}.{field} is not an rgba colour')

    def test_the_iranian_occasions_are_all_there(self):
        self.assertEqual(IRANIAN - set(site_settings.OCCASIONS), set(),
                         'an Iranian occasion is missing')

    def test_the_global_occasions_are_all_there(self):
        self.assertEqual(GLOBAL - set(site_settings.OCCASIONS), set(),
                         'a global occasion is missing')

    def test_an_occasion_never_reuses_the_default_accent(self):
        """#6aa9ff is the site's own blue. A theme that paints it is a theme
        that does nothing, which would look broken in the picker."""
        for key, spec in site_settings.OCCASIONS.items():
            if key == 'none':
                continue
            self.assertNotEqual(spec['accent'].lower(), '#6aa9ff',
                                f'{key} is the same colour as an unthemed site')


class TheSettingIsSafe(unittest.TestCase):

    def test_the_default_is_no_occasion(self):
        self.assertEqual(site_settings.DEFAULTS['occasion'], 'none')
        self.assertEqual(site_settings.DEFAULTS['occasion_strength'], 'subtle')

    def test_an_unknown_occasion_is_refused(self):
        cleaned, errors = site_settings.clean_settings({'occasion': '../../etc/passwd'})
        self.assertTrue(errors, 'an arbitrary string was accepted as a theme')
        self.assertNotIn('occasion', cleaned)

    def test_a_known_occasion_is_accepted(self):
        cleaned, errors = site_settings.clean_settings({'occasion': 'nowruz'})
        self.assertEqual(errors, {})
        self.assertEqual(cleaned['occasion'], 'nowruz')

    def test_the_strength_is_a_closed_set(self):
        cleaned, errors = site_settings.clean_settings({'occasion_strength': 'maximal'})
        self.assertTrue(errors)
        for value in ('subtle', 'full'):
            _, errs = site_settings.clean_settings({'occasion_strength': value})
            self.assertEqual(errs, {}, f'{value} should be allowed')

    def test_the_setting_survives_a_round_trip_through_json(self):
        cleaned, _ = site_settings.clean_settings(
            {'occasion': 'yalda', 'occasion_strength': 'full'})
        stored = json.loads(json.dumps({**site_settings.DEFAULTS, **cleaned}))
        self.assertEqual(stored['occasion'], 'yalda')
        merged = site_settings.merge(stored)
        self.assertEqual(merged['occasion'], 'yalda')


class TheSiteActuallyAdoptsIt(unittest.TestCase):
    """The acceptance criterion: the choice visibly changes the public site."""

    def test_the_storefront_applies_the_palette(self):
        self.assertIn('applyOccasion', APP)
        self.assertIn('applyOccasion(site.occasion', APP,
                      'the occasion setting is stored and never applied')

    def test_it_applies_after_the_settings_land(self):
        load = APP[APP.index('async function loadSite()'):]
        load = load[:load.index('\n')]
        self.assertIn('applyOccasion', load,
                      'the theme must be applied when settings arrive')

    def test_it_paints_css_variables_not_pages(self):
        body = APP[APP.index('function applyOccasion'):]
        body = body[:body.index('\nwindow.AXIA_OCCASIONS')]
        self.assertIn('setProperty', body)
        self.assertIn('--blue', APP)

    def test_clearing_the_occasion_restores_the_stylesheet(self):
        body = APP[APP.index('function applyOccasion'):]
        body = body[:body.index('\nwindow.AXIA_OCCASIONS')]
        self.assertIn('removeProperty', body,
                      'without this a theme cannot be switched off')
        self.assertIn('removeAttribute', body)

    def test_subtle_keeps_the_page_background(self):
        body = APP[APP.index('function applyOccasion'):]
        body = body[:body.index('\nwindow.AXIA_OCCASIONS')]
        self.assertIn('isCanvas', body)
        self.assertIn("strength!=='subtle'", APP)

    def test_the_engine_runs_correctly(self):
        """The behaviour, not the source: run the palette code in a DOM."""
        node = Path('/tmp/jsd')
        runner = node / 'occasion.js'
        self.assertTrue(runner.exists(), 'the occasion probe is missing')
        out = subprocess.run(['node', str(runner)], cwd=str(node),
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0,
                         out.stdout + out.stderr)
        self.assertNotIn('FAIL', out.stdout)


if __name__ == '__main__':
    unittest.main()

class TheChangeIsRevealedInACircle(unittest.TestCase):
    """Round 62 asked for the theme change to be an animation, not a flip.

    The mechanism is the View Transitions API: the browser snapshots the old
    picture, the change runs, and it animates the new one in through a circular
    clip-path whose centre is the button the visitor pressed. All app.js
    supplies is the origin and the radius, and the radius has to reach the
    furthest CORNER - half the diagonal is only right when the origin is the
    centre of the screen, which a corner button never is.
    """

    def fn(self):
        """The wipe function itself.

        It has to be cut out by its body, not by the first mention of its name:
        the doc comment above it explains `startViewTransition`, so anchoring on
        the name slices a comment and every assertion in this class fails on text
        that is not code.
        """
        body = APP[APP.index('function switchTheme(event)'):]
        return body[:body.index('document.startViewTransition(apply)')]

    def test_it_uses_a_view_transition(self):
        self.assertIn('startViewTransition', APP)

    def test_the_circle_starts_at_the_button(self):
        body = APP[APP.index('document.startViewTransition(apply)'):]
        body = body[:body.index('transition.finished')]
        window = self.fn()
        self.assertIn('getBoundingClientRect', window,
                      'the origin must be measured, not guessed')
        self.assertIn('box.left + box.width / 2', window)
        self.assertIn('box.top + box.height / 2', window)

    def test_the_radius_reaches_the_furthest_corner(self):
        window = self.fn()
        self.assertIn('Math.max', window)
        # Four corners, each measured from the origin.
        for corner in ('innerWidth - x', 'x', 'innerHeight - y', 'y'):
            self.assertIn(corner, window, f'the {corner} corner is not measured')
        self.assertIn('Math.hypot', window)

    def test_a_reduced_motion_visitor_gets_no_animation(self):
        window = self.fn()
        self.assertIn('prefers-reduced-motion', window)

    def test_a_browser_without_the_api_still_changes_theme(self):
        """The fallback must be the change itself, not nothing: an older
        browser that got no theme because it could not animate it would be a
        regression dressed as a graceful degradation."""
        window = self.fn()
        self.assertIn("typeof document.startViewTransition !== 'function'", window)
        self.assertIn('apply()', window)

    def test_the_flag_does_not_outlive_the_run(self):
        """`data-theme-wipe` is what turns the animation on. Left behind, it
        would put a circle on a route change minutes later."""
        window = APP[APP.index('document.startViewTransition(apply)'):]
        window = window[:window.index('\n}')]
        self.assertIn("removeAttribute('data-theme-wipe')", window)
        self.assertIn('transition.finished.then', window)

    def test_the_animation_is_styled(self):
        """The clip lives in its own rule (the shared one only sets the timing),
        so this reads the whole run of data-theme-wipe rules, not the first
        block - cutting at the first `}` misses the clip entirely."""
        start = CSS.index('html[data-theme-wipe]')
        end = CSS.index('opacity: 1', CSS.index('themeCircleIn'))
        body = CSS[start:end]
        self.assertIn('::view-transition-new(root)', body)
        self.assertIn('clip-path: circle(', body)
        self.assertIn('animation-name: themeCircleIn', body)
        # The circle has to start where the button was and grow past the corner,
        # so both numbers come from app.js rather than being written down here.
        self.assertIn('--theme-x', body)
        self.assertIn('--theme-y', body)
        # The old theme must not fade ahead of the circle: it is the ground the
        # new one is painted over. The comment between the brace and the rule
        # means this cannot be one regex - read the block and check its rules.
        old_rule = CSS[CSS.index('view-transition-old(root) {', CSS.index('themeCircleIn')):]
        old_rule = old_rule[:old_rule.index('\n}')]
        self.assertIn('animation: none', old_rule)
        self.assertIn('opacity: 1', old_rule)


class TheGlassComesOffWeakDevices(unittest.TestCase):
    """Round 62 asked that liquid glass switch itself off on a weak system.

    "Weak" is decided three ways, because no single signal is trustworthy: what
    the visitor says (Save-Data), what the link reports (2G/3G), and what the
    device reports about itself (cores and memory together, because browsers
    round and redact both). A device that reports nothing is assumed capable
    and then measured, which is the honest order.
    """

    def setUp(self):
        self.fn = APP[APP.index('function detectLowPower'):]
        self.fn = self.fn[:self.fn.index('function applyPerformanceMode')]

    def test_save_data_is_believed_alone(self):
        self.assertIn('if(saveData)return true', self.fn)

    def test_a_slow_link_counts(self):
        self.assertIn('effectiveType', self.fn)
        self.assertIn('2g', self.fn)
        self.assertIn('3g', self.fn)

    def test_4g_is_not_evidence_of_anything(self):
        """Every fast link, including fibre, reports 4g. Treating it as a
        signal would be treating a default as a measurement."""
        self.assertIn('is not evidence either way', self.fn)

    def test_cores_and_memory_are_weighed_together(self):
        self.assertIn('cores', self.fn)
        self.assertIn('memory', self.fn)
        self.assertIn('weak>=3', self.fn)

    def test_an_unreported_device_keeps_the_glass(self):
        self.assertIn('if(!known)return false', self.fn,
                      'a browser that redacts its specs is not a weak device')

    def test_the_frame_rate_is_watched_anyway(self):
        self.assertIn('watchFrameRate', APP)
        watch = APP[APP.index('function watchFrameRate'):]
        watch = watch[:watch.index('\n}')]
        self.assertIn('requestAnimationFrame', watch)

    def test_the_measurement_only_downgrades(self):
        """A fast device is never promoted on two seconds of idle time: the
        guess and the measurement can only disagree in the direction of
        "this really is slow"."""
        self.assertIn('It only ever downgrades', APP)

    def test_an_explicit_request_is_never_overridden(self):
        watch = APP[APP.index('function watchFrameRate'):]
        watch = watch[:watch.index('\n}')]
        self.assertIn("get('perf')==='high'", watch)
        self.assertIn("localStorage.getItem(PERF_KEY)==='high'", watch)

    def test_switching_it_off_actually_removes_the_blur(self):
        self.assertRegex(CSS, r'html\[data-perf="low"\] \.topbar,[\s\S]*?backdrop-filter: none !important')
        # and the panels become opaque, because a translucent surface with no
        # blur behind it loses its contrast
        self.assertRegex(CSS, r'html\[data-perf="low"\] \.topbar \{ background: var\(--bg2\)')

    def test_the_expensive_ambient_fields_go(self):
        self.assertIn('html[data-perf="low"] .ambient { display: none; }', CSS)

    def test_the_pointer_light_goes(self):
        self.assertIn('html[data-perf="low"] .mouse-light::before', CSS)

    def test_the_detector_runs_before_the_first_paint_of_the_page(self):
        """Applying it after the page is built means one frame of full glass on
        every load, on exactly the devices that cannot afford it."""
        self.assertLess(APP.index('applyPerformanceMode();'), APP.index('function themeInit'))
