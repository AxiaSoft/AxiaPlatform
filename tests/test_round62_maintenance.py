# Round 62, part 9: the maintenance controls.
#
# The ask was "more site controls" in the maintenance section. What was there
# was five bulk actions - publish everything, hide the catalog, load samples,
# reset the demo, export JSON - and a link to the support agent's status. None
# of them is a control over the site in the sense an operator means: the only
# ways to take the site out of service were to hide the catalogue (which hides
# one page), to hide a section (which hides one page), or to stop the server
# (which hides everything including the way back in).
#
# Added here: a whole-site maintenance mode with the operator's own wording, two
# narrower pauses for the contact form and product requests, and the
# announcement bar - whose four settings have been stored, validated and served
# through /api/site since the first console, and which nothing on the storefront
# had ever drawn.
import os
import re
import sys
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'server'))

import site_settings  # noqa: E402

APP = (open(os.path.join(ROOT, 'public', 'app.js'), encoding='utf-8').read())
ADMIN = (open(os.path.join(ROOT, 'public', 'admin', 'admin.js'), encoding='utf-8').read())
CSS = (open(os.path.join(ROOT, 'public', 'styles.css'), encoding='utf-8').read())
ADMIN_CSS = (open(os.path.join(ROOT, 'public', 'admin', 'admin.css'), encoding='utf-8').read())


class TheControlsAreSettings(unittest.TestCase):
    """Every switch is a field the public site reads, so turning the site back
    on is the same click that turned it off - no file edited on the server, no
    redeploy, no restart."""

    def test_they_have_defaults(self):
        for key in ('maintenance_mode', 'maintenance_message', 'pause_checkout',
                    'pause_contact', 'show_banner_again'):
            self.assertIn(key, site_settings.DEFAULTS, f'{key} has no default')

    def test_a_fresh_install_is_open(self):
        """A maintenance switch that shipped on would make every new
        installation look broken from the moment it was deployed."""
        self.assertFalse(site_settings.DEFAULTS['maintenance_mode'])
        self.assertFalse(site_settings.DEFAULTS['pause_checkout'])
        self.assertFalse(site_settings.DEFAULTS['pause_contact'])

    def test_they_are_a_group_of_their_own(self):
        """Apart from `sections`: hiding the catalogue is an editorial
        decision, taking orders out of service is an operational one."""
        self.assertIn('maintenance', site_settings.GROUPS)
        self.assertEqual(site_settings.GROUPS['maintenance'],
                         ['maintenance_mode', 'maintenance_message', 'pause_checkout',
                          'pause_contact', 'show_banner_again'])
        self.assertNotIn('maintenance_mode', site_settings.GROUPS['sections'])

    def test_the_switch_is_a_boolean(self):
        out, errors = site_settings.clean_settings({'maintenance_mode': True})
        self.assertEqual(out['maintenance_mode'], True)
        self.assertEqual(errors, {})

    def test_the_message_has_a_limit(self):
        out, errors = site_settings.clean_settings({'maintenance_message': 'x' * 300})
        self.assertEqual(out, {})
        self.assertIn('maintenance_message', errors)

    def test_the_message_is_trimmed(self):
        out, _ = site_settings.clean_settings({'maintenance_message': '  Back at six.  '})
        self.assertEqual(out['maintenance_message'], 'Back at six.')

    def test_the_banner_version_is_a_number(self):
        """It is compared, not shown. As a string "10" sorts before "9" and
        the version would go backwards."""
        out, _ = site_settings.clean_settings({'show_banner_again': '7'})
        self.assertEqual(out['show_banner_again'], 7)
        self.assertIsInstance(out['show_banner_again'], int)

    def test_the_banner_version_has_bounds(self):
        for bad in (5000, -1, 'abc', None):
            out, errors = site_settings.clean_settings({'show_banner_again': bad})
            self.assertEqual(out, {}, f'{bad!r} was accepted')
            self.assertIn('show_banner_again', errors)

    def test_the_bounds_are_declared_for_the_console(self):
        rule = site_settings.SPEC['show_banner_again']
        self.assertEqual(rule['min'], 0)
        self.assertEqual(rule['max'], 999)


class TheSiteCanBeClosed(unittest.TestCase):
    """Maintenance mode is a state of the whole site, not of one route."""

    def test_the_storefront_knows_maintenance_mode(self):
        self.assertIn('maintenance_mode:false', APP, 'the default is missing from the page')
        self.assertIn('function maintenancePage(', APP)
        self.assertIn('function underMaintenance(', APP)

    def test_the_check_sits_above_every_route(self):
        """Below the route branches, a route that returns early would never
        reach it - and every route on this page returns early."""
        render = APP[APP.index('function render(){'):]
        first_route = min(
            render.index("path==='/products'"),
            render.index("path==='/about'"),
            render.index("path==='/contact'"),
        )
        self.assertLess(render.index('underMaintenance(path)'), first_route,
                        'a route is matched before maintenance is checked')

    def test_the_console_is_never_closed(self):
        """An operator locked out of the console by their own switch has no way
        to turn it off."""
        self.assertIn("path!=='/admin'&&underMaintenance(path)", APP)

    def test_the_contact_page_stays_reachable(self):
        """The closing message tells visitors to get in touch. Closing the page
        that says so would be a message with no door."""
        fn = APP[APP.index('function underMaintenance('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn("path==='/contact'", fn)
        self.assertIn('return false', fn)

    def test_an_off_site_shows_its_own_routes(self):
        self.assertIn('if(!site.maintenance_mode)return false', APP)

    def test_the_message_is_the_operators_wording(self):
        fn = APP[APP.index('function maintenancePage('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('site.maintenance_message', fn)
        # And there is a fallback, because a blank message is a blank page.
        self.assertIn('||', fn)

    def test_the_message_is_escaped(self):
        fn = APP[APP.index('function maintenancePage('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('esc(msg)', fn)


class TheNarrowerPausesAreNarrow(unittest.TestCase):
    """Closing one half of the site to rebuild it is the common case; closing
    all of it is the rare one."""

    def test_a_paused_form_is_replaced_not_hidden(self):
        """The page keeps the address, the products and the explanation of what
        happens next. Removing the whole page would make a paused form look
        like a broken site."""
        self.assertIn('site.pause_contact', APP)
        self.assertIn('contact-paused', APP)

    def test_a_paused_form_still_offers_the_address(self):
        contact = APP[APP.index('contact-paused'):]
        contact = contact[:contact.index('</div>`')]
        self.assertIn('mailto:', contact)

    def test_the_form_is_not_bound_when_it_is_not_there(self):
        """A listener attached to a form that was replaced by a notice is a
        page error, and this page binds on every visit."""
        self.assertIn("visible('show_contact')&&!site.pause_contact", APP)

    def test_a_paused_request_says_why(self):
        """The button stays - removing it would leave a card with no way
        forward - and pressing it explains instead of opening a dead form."""
        handler = APP[APP.index("e.target.closest('[data-order]')"):]
        handler = handler[:handler.index('openAuth')]
        self.assertIn('site.pause_checkout', handler)
        self.assertIn('toast(', handler)


class TheAnnouncementBarExistsAtLast(unittest.TestCase):
    """Four settings, stored and served since the first console, rendered
    nowhere. An operator could write a banner and watch nothing happen."""

    def test_the_storefront_draws_it(self):
        self.assertIn('function announcementBar(', APP)
        self.assertIn('paintAnnouncement()', APP)

    def test_it_is_off_when_it_is_off(self):
        fn = APP[APP.index('function announcementBar('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('if(!site.announcement_enabled)return', fn)

    def test_an_enabled_but_empty_bar_draws_nothing(self):
        """An empty strip across the top of the page is worse than no strip."""
        fn = APP[APP.index('function announcementBar('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('if(!text)return', fn)

    def test_the_text_is_escaped(self):
        fn = APP[APP.index('function announcementBar('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('esc(text)', fn)

    def test_a_hostile_link_is_refused(self):
        """The link is operator text. An unchecked href is how a site is asked
        to host a javascript: address."""
        fn = APP[APP.index('function announcementBar('):]
        fn = fn[:fn.index('\n}\n')]
        # Read the expression rather than trying to spell its escaping: the
        # test file and the source file escape `/` differently and the two
        # never match as literal text.
        self.assertRegex(fn, r'const safe=/\^\(https\?:')
        self.assertIn('#', fn[fn.index('const safe='):fn.index('const safe=') + 40])
        self.assertIn('?link:null', fn)

    def test_the_close_button_is_named(self):
        fn = APP[APP.index('function announcementBar('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('aria-label=', fn)
        self.assertIn('data-act="banner-dismiss"', fn)

    def test_it_is_a_status_region(self):
        fn = APP[APP.index('function announcementBar('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('role="status"', fn)

    def test_the_three_tones_are_closed(self):
        fn = APP[APP.index('function announcementBar('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn("['info','promo','warning'].includes(", fn)
        self.assertIn('announcement-', fn)
        # `tone` can only ever be one of those three literals - the fallback is
        # 'info' - so it cannot carry markup and does not need escaping. What
        # matters is that it is not the raw setting.
        self.assertIn("?site.announcement_tone:'info'", fn)

    def test_the_tones_are_styled_and_work_in_both_themes(self):
        for tone in ('promo', 'warning'):
            self.assertIn(f'.announce-{tone}', CSS)
        self.assertIn('[data-theme=light] .announce-warning', CSS,
                      'the warning tone is invisible in the light theme')


class DismissingItStaysDismissedUntilItChanges(unittest.TestCase):
    """Without a version, the first dismissal is permanent and the second
    announcement is never read by anyone who saw the first."""

    def test_the_dismissal_records_a_version(self):
        handler = APP[APP.index("data-act=\"banner-dismiss\"]')"):]
        handler = handler[:handler.index('return')]
        self.assertIn('BANNER_KEY', handler)
        self.assertIn('bannerVersion', handler)
        self.assertIn('setItem', handler)

    def test_a_higher_version_shows_it_again(self):
        fn = APP[APP.index('function announcementBar('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('localStorage.getItem(BANNER_KEY)===version', fn)

    def test_the_version_is_a_string_on_both_sides(self):
        """localStorage hands back strings. Comparing a number to a string is
        always false, so raising the version would never show the bar again."""
        fn = APP[APP.index('function announcementBar('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn("String(Number(site.show_banner_again)||0)", fn)

    def test_storage_being_unavailable_does_not_break_the_page(self):
        """Private browsing throws on localStorage access, and a banner is not
        worth an exception."""
        fn = APP[APP.index('function announcementBar('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('try{', fn)


class TheBarFollowsTheContent(unittest.TestCase):
    """Every route reassigns #app.innerHTML. Painting the bar before the route
    paints the content means the first line of every route wipes it."""

    def test_it_is_repainted_when_the_content_changes(self):
        self.assertIn('MutationObserver', APP)
        self.assertIn('function watchAnnouncement(', APP)

    def test_the_watcher_starts_at_boot(self):
        self.assertIn('watchAnnouncement();', APP)

    def test_repainting_is_idempotent(self):
        """MutationObserver callbacks arrive after the task that caused them, so
        a synchronous "I am painting" flag is already back to false and the
        function calls itself for ever. The real page hung on this."""
        fn = APP[APP.index('function paintAnnouncement('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn('bannerSig', fn)
        self.assertIn('return', fn)

    def test_it_is_the_first_thing_in_main(self):
        fn = APP[APP.index('function paintAnnouncement('):]
        fn = fn[:fn.index('\n}\n')]
        self.assertIn("insertAdjacentHTML('afterbegin'", fn)


class TheConsoleExposesThem(unittest.TestCase):
    """A control an operator cannot reach is not a control."""

    def setUp(self):
        self.panel = ADMIN[ADMIN.index('function maintenancePanelHTML('):]
        self.panel = self.panel[:self.panel.index('\nfunction siteTabHTML')]

    def test_the_tab_renders_the_panel(self):
        tab = ADMIN[ADMIN.index("if(t==='danger'){"):]
        tab = tab[:tab.index('Bulk actions')]
        self.assertIn('${maintenancePanelHTML(st)}', tab)

    def test_it_says_whether_the_site_is_open(self):
        self.assertIn('The site is closed', self.panel)
        self.assertIn('The site is open', self.panel)
        self.assertIn('role="status"', self.panel)

    def test_the_box_changes_when_maintenance_is_on(self):
        self.assertIn("on?' is-on'", self.panel)
        self.assertIn('.maint-panel.is-on', ADMIN_CSS)

    def test_an_off_site_offers_the_way_to_look_at_it(self):
        self.assertIn("data-act=\"preview-site\" data-target=\"/\"", self.panel)

    def test_every_control_is_on_screen(self):
        for field in ('maintenance_mode', 'maintenance_message', 'pause_contact',
                      'pause_checkout', 'announcement_enabled', 'announcement_text',
                      'announcement_link', 'announcement_tone', 'show_banner_again'):
            self.assertIn(field, self.panel, f'{field} has no control')

    def test_the_switches_are_the_shared_switch(self):
        """Two kinds of toggle in one console is two behaviours to learn."""
        for call in re.findall(r'switchField\(([^)]*)\)', self.panel):
            name = call.split(',')[0].strip().strip("'")
            self.assertIn(name, ('maintenance_mode', 'pause_contact',
                                 'pause_checkout', 'announcement_enabled'), name)

    def test_the_panel_saves_through_the_shared_form(self):
        """One way to save a setting. The panel is inside the same
        data-form="settings" form the other tabs use, so it inherits the
        validation, the dirty flag and the error display."""
        tab = ADMIN[ADMIN.index("if(t==='danger'){"):]
        tab = tab[:tab.index('maintenancePanelHTML(st)')]
        self.assertIn('<form data-form="settings">', tab)

    def test_the_version_control_is_a_number_field(self):
        self.assertIn('name="show_banner_again" type="number"', self.panel)
        self.assertIn('min="0" max="999"', self.panel)


if __name__ == '__main__':
    unittest.main()
