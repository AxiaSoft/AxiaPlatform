"""The browser-tab icon markup, declared once.

Every page on this site has its own <head> - the storefront's index.html, the
static 404 page, the admin console and the two blog templates in
server/blog.py - and each of them had no icon at all. A page with no icon
leaves the browser to ask for /favicon.ico, and when that is missing too the
tab shows the browser's own document glyph.

Writing the five links out four times is how they would drift: one page would
gain the manifest and the others would not, or the touch icon would be added
to the storefront and forgotten on the blog, and the tab would look right on
one page and generic on the next. So the block lives here and every template
asks for it.

`root` is the deployment prefix - '' on a server at the origin, '/AxiaPlatform'
on a GitHub Pages project site. The same prefix head_links() is given for the
stylesheets is the one this needs, so the two cannot disagree about where the
assets live.
"""
from __future__ import annotations

# The one place the icon list is described: (rel, href, extra attributes).
# `sizes="any"` on the SVG-style entry would be wrong here - these are raster
# frames - so the href points at the multi-frame .ico and the sizes attribute
# is left off, which is the conventional way to say "there are several in
# there, pick one".
ICONS = (
    ('icon', '/favicon.ico', 'sizes="any"'),
    ('icon', '/favicons/axiasoft-icon-192.png', 'type="image/png" sizes="192x192"'),
    ('icon', '/favicons/axiasoft-icon-512.png', 'type="image/png" sizes="512x512"'),
    ('apple-touch-icon', '/favicons/axiasoft-touch-icon.png', ''),
    # Safari on iOS does not read the manifest for the home-screen icon and
    # only honours apple-touch-icon, which is why both are declared.
    ('manifest', '/site.webmanifest', ''),
)


def head_links(root: str = '') -> str:
    """The icon/manifest links, indented for a <head> block."""
    prefix = root.rstrip('/')
    lines = []
    for rel, href, extra in ICONS:
        attrs = ' '.join(x for x in (extra,) if x)
        lines.append(
            f'  <link rel="{rel}" href="{prefix}{href}"{(" " + attrs) if attrs else ""}>'
        )
    return '\n'.join(lines)


__all__ = ['ICONS', 'head_links']
