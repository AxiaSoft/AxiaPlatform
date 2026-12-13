# The published build is a committed tree, and it went stale.
#
# Round 62 changed public/ and passed 1350 tests, and the site GitHub Pages
# serves had none of it. That is the whole failure in one sentence: every test
# in this repository reads public/, and public/ is source. What Pages serves is
# the repository ROOT, which is *generated* - by
#
#     python3 tools/build_static.py --out . --base /AxiaPlatform/ --origin ...
#
# - and nobody rang the bell when the two drifted apart. A visitor saw the old
# console, the old editor and none of the round's work, while the suite said
# everything was fine.
#
# So this file checks the one thing no other file checks: that the published
# tree is a build of the current source, not the source of some earlier day.
#
# It is deliberately a structural comparison rather than a byte comparison -
# the build rewrites every root-relative URL to be base-aware, so the two files
# are never identical, and a test demanding that would fail on correct output.
import os
import unittest


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as fh:
        return fh.read()


def exists(rel):
    return os.path.isfile(os.path.join(ROOT, rel))


# The files the build writes from public/. Each pair is (source, published).
# This is the list that made the drift invisible: it is short, and none of
# these paths was ever compared.
PAIRS = [
    ('public/app.js', 'app.js'),
    ('public/styles.css', 'styles.css'),
    ('public/i18n.js', 'i18n.js'),
    ('public/admin/admin.js', 'admin/admin.js'),
    ('public/admin/admin.css', 'admin/admin.css'),
    ('public/admin/index.html', 'admin/index.html'),
]


class ThePublishedTreeIsABuildOfThisSource(unittest.TestCase):
    def test_the_published_files_exist(self):
        for _, published in PAIRS:
            self.assertTrue(exists(published),
                            f'{published} is missing from the published tree')

    def test_the_published_javascript_is_the_same_program(self):
        """Comparing on the things that change when source changes.

        Line counts are a crude instrument and would fail on a comment-only
        edit, so the comparison is on *structure*: the number of functions and
        the identifiers they define. A published file that does not know about
        a function the source has is a published file built from something
        else.
        """
        import re
        for source, published in PAIRS:
            if not source.endswith('.js'):
                continue
            src = read(source)
            pub = read(published)
            src_fns = set(re.findall(r'function\s+([A-Za-z_$][\w$]*)\s*\(', src))
            pub_fns = set(re.findall(r'function\s+([A-Za-z_$][\w$]*)\s*\(', pub))
            missing = src_fns - pub_fns
            self.assertEqual(missing, set(),
                             f'{published} is missing {len(missing)} function(s) that '
                             f'{source} defines: {sorted(missing)[:8]} - the '
                             f'published tree needs rebuilding')

    def test_the_published_css_has_the_rules_the_source_has(self):
        """A selector in source and not in the published stylesheet means the
        stylesheet is older than the source."""
        import re
        for source, published in PAIRS:
            if not source.endswith('.css'):
                continue
            src = read(source)
            pub = read(published)
            # Class selectors only: the build rewrites paths, not classes.
            src_sel = set(re.findall(r'\.([a-z][a-z0-9-]{3,})\s*[,{:]', src))
            pub_sel = set(re.findall(r'\.([a-z][a-z0-9-]{3,})\s*[,{:]', pub))
            missing = src_sel - pub_sel
            self.assertEqual(missing, set(),
                             f'{published} is missing {len(missing)} class '
                             f'selector(s): {sorted(missing)[:8]}')

    def test_the_published_settings_snapshot_has_every_field(self):
        """The static build has no server, so data/settings.json *is* the
        settings. A field missing here is a setting the published console
        cannot edit - and the five maintenance fields are new in round 62."""
        import json
        published = json.loads(read('data/settings.json'))
        import sys
        sys.path.insert(0, os.path.join(ROOT, 'server'))
        import site_settings
        missing = set(site_settings.DEFAULTS) - set(published)
        self.assertEqual(missing, set(),
                         f'the published snapshot cannot edit: {sorted(missing)}')


class TheRoundThatWentMissing(unittest.TestCase):
    """Named markers, so the next rebuild that is skipped fails here with a
    sentence rather than with a selector diff nobody reads."""

    def test_the_console_has_its_pages(self):
        published = read('admin/admin.js')
        for marker in ('databaseHTML', 'maintenancePanelHTML',
                       'ARTICLE_TOOL_GROUPS', 'occasion-chip'):
            self.assertIn(marker, published,
                          f'the published console has no {marker}')

    def test_the_storefront_has_its_features(self):
        published = read('app.js')
        for marker in ('brandBelt', 'paceBrandMarquee', 'maintenancePage',
                       'announcementBar', 'applyOccasion'):
            self.assertIn(marker, published,
                          f'the published storefront has no {marker}')


if __name__ == '__main__':
    unittest.main()
