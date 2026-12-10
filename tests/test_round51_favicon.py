"""The tab shows the site's own mark, not the browser's generic document.

There was no favicon at all. Not a wrong one - none: no `<link rel="icon">` in
any of the four page templates and no image on disk. A browser that is given
no icon asks for /favicon.ico, and a static host answers 404, so the tab fell
back to its own placeholder glyph on every page.

The icons are generated from `brand/axiasoft-original.webp`, the same file the
header draws its mark from, so the tab cannot drift from the site: replace the
artwork, re-run tools/make_icons.py, and the whole set follows. These tests
check that the files exist, that they are the sizes they claim to be, that
every page declares them, and that the two deploy prefixes both point at real
paths. What they cannot check is whether the mark is legible at 16px - that is
a judgement about the artwork, and it was made by looking at it.
"""
import json
import re
import struct
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
INDEX = (PUBLIC / 'index.html').read_text(encoding='utf-8')
NOT_FOUND = (PUBLIC / '404.html').read_text(encoding='utf-8')
ADMIN = (PUBLIC / 'admin' / 'index.html').read_text(encoding='utf-8')
BLOG_PY = (ROOT / 'server' / 'blog.py').read_text(encoding='utf-8')
MANIFEST = (PUBLIC / 'site.webmanifest').read_text(encoding='utf-8')


def ico_frames(path: Path) -> list[tuple[int, int]]:
    """The (width, height) of every frame in an .ico, read from its directory.

    Pillow is not a dependency of this project, so the container is parsed by
    hand: a 6-byte header, then one 16-byte directory entry per image. That is
    enough to tell a real multi-size icon from a single frame renamed.
    """
    data = path.read_bytes()
    reserved, kind, count = struct.unpack('<HHH', data[:6])
    assert reserved == 0 and kind == 1, 'not an icon file'
    frames = []
    for i in range(count):
        entry = data[6 + i * 16: 6 + (i + 1) * 16]
        width, height = entry[0] or 256, entry[1] or 256
        frames.append((width, height))
    return frames


PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'


def png_size(path: Path) -> tuple[int, int]:
    """Width and height from the IHDR chunk, without Pillow."""
    data = path.read_bytes()
    assert data[:8] == PNG_SIGNATURE, f'{path.name} is not a PNG'
    width, height = struct.unpack('>II', data[16:24])
    return width, height


class TheIconsExist(unittest.TestCase):

    def test_the_fallback_icon_is_a_real_multi_size_ico(self):
        """Windows and older Safari read /favicon.ico directly."""
        path = PUBLIC / 'favicon.ico'
        self.assertTrue(path.is_file())
        frames = ico_frames(path)
        # 16 and 32 are the two sizes that are actually used in a tab; a single
        # frame would be resampled by the browser and the thin strokes would go.
        self.assertIn((16, 16), frames)
        self.assertIn((32, 32), frames)
        self.assertGreaterEqual(len(frames), 4)

    def test_the_manifest_icons_are_the_sizes_they_claim(self):
        for size in (192, 512):
            path = PUBLIC / 'favicons' / f'axiasoft-icon-{size}.png'
            self.assertTrue(path.is_file(), f'{path.name} missing')
            self.assertEqual(png_size(path), (size, size))

    def test_the_touch_icon_is_opaque(self):
        """iOS rounds the corners itself and composites onto the icon; a
        transparent one gets a black tile behind the mark on some versions."""
        path = PUBLIC / 'favicons' / 'axiasoft-touch-icon.png'
        self.assertTrue(path.is_file())
        self.assertEqual(png_size(path), (180, 180))
        # Colour type 2 is RGB, 6 is RGBA. The touch icon must not be 6.
        colour_type = path.read_bytes()[25]
        self.assertEqual(colour_type, 2, 'the touch icon still has an alpha channel')

    def test_every_declared_path_exists_in_public(self):
        """A link to a missing file is worse than no link: it caches a 404."""
        for rel, href in re.findall(
                r'<link rel="([^"]+)" href="(/[^"]+)"', INDEX):
            if rel in ('icon', 'apple-touch-icon', 'manifest'):
                self.assertTrue((PUBLIC / href.lstrip('/')).is_file(),
                                f'{rel} points at a missing {href}')


class EveryPageDeclaresThem(unittest.TestCase):
    """Four templates, four <head> blocks, one icon set."""

    def test_the_storefront(self):
        self.assertIn('rel="icon" href="/favicon.ico"', INDEX)
        self.assertIn('rel="apple-touch-icon"', INDEX)
        self.assertIn('rel="manifest"', INDEX)

    def test_the_static_404(self):
        self.assertIn('rel="icon"', NOT_FOUND)
        self.assertIn('rel="manifest"', NOT_FOUND)

    def test_the_admin_console(self):
        self.assertIn('rel="icon"', ADMIN)
        self.assertIn('rel="manifest"', ADMIN)

    def test_the_server_rendered_blog(self):
        """The blog builds its own <head>, so it asks the shared helper."""
        self.assertIn('from page_icons import head_links', BLOG_PY)
        self.assertIn('icons = head_links(base)', BLOG_PY)
        self.assertIn('{icons}', BLOG_PY)

    def test_one_description_not_four(self):
        """The blog must not paste its own copy of the block."""
        self.assertNotIn('rel="apple-touch-icon" href="{root}', BLOG_PY)


class TheManifestIsUsable(unittest.TestCase):

    def test_it_parses_and_names_the_site(self):
        data = json.loads(MANIFEST)
        self.assertIn('AXIASOFT', data['name'])
        self.assertEqual(data['short_name'], 'AXIASOFT')

    def test_it_points_at_both_icons(self):
        sizes = {icon['sizes'] for icon in json.loads(MANIFEST)['icons']}
        self.assertEqual(sizes, {'192x192', '512x512'})

    def test_it_starts_at_the_root(self):
        data = json.loads(MANIFEST)
        self.assertEqual(data['start_url'], '/')
        self.assertEqual(data['scope'], '/')

    def test_the_theme_colour_is_the_site_canvas(self):
        """It is the colour the OS paints behind the icon on the splash."""
        styles = (PUBLIC / 'styles.css').read_text(encoding='utf-8')
        self.assertIn('--bg:#080d18', styles)
        self.assertEqual(json.loads(MANIFEST)['theme_color'], '#080d18')


class TheBuildRewritesThem(unittest.TestCase):
    """On Pages the site lives under /AxiaPlatform, and a root path is a 404."""

    def setUp(self):
        import sys
        sys.path.insert(0, str(ROOT / 'tools'))
        from build_static import rewrite_references
        self.rewrite = rewrite_references

    def test_a_root_deploy_is_left_alone(self):
        self.assertEqual(self.rewrite('href="/favicon.ico"', '/'),
                         'href="/favicon.ico"')

    def test_a_sub_path_deploy_gets_the_prefix(self):
        out = self.rewrite('href="/favicon.ico"', '/AxiaPlatform/')
        self.assertEqual(out, 'href="/AxiaPlatform/favicon.ico"')

    def test_the_manifest_icons_survive_the_rewrite(self):
        """JSON writes `"src": "..."`, which the attribute rule cannot see."""
        out = self.rewrite(MANIFEST, '/AxiaPlatform/')
        data = json.loads(out)
        for icon in data['icons']:
            self.assertTrue(icon['src'].startswith('/AxiaPlatform/'), icon['src'])

    def test_the_manifest_start_url_follows_too(self):
        """A manifest that starts at "/" opens the origin, not the project."""
        data = json.loads(self.rewrite(MANIFEST, '/AxiaPlatform/'))
        self.assertEqual(data['start_url'], '/AxiaPlatform/')
        self.assertEqual(data['scope'], '/AxiaPlatform/')


if __name__ == '__main__':
    unittest.main()
