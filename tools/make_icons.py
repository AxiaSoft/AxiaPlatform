"""Generate the browser-tab icon set from the one original mark.

The site had no favicon at all: no `<link rel="icon">` in any page and no
image on disk. A browser that finds neither asks for `/favicon.ico`, gets a
404 from the static host, and shows its own generic document glyph - which is
what the tab looked like.

There is exactly one piece of artwork to work from, `brand/axiasoft-original.webp`
- the same file the header's mark is drawn from. Deriving every icon from it
means the tab cannot drift from the site: change the artwork, run this script,
and the whole set follows. It is a build-time step rather than something the
server does per request, because a favicon is fetched once and cached for a
long time, and hand-drawing a second copy of the mark is how the two end up
different.

Two things this has to get right:

  * **The .ico carries several sizes, not one scaled copy.** Windows, older
    Safari and anything that asks for /favicon.ico directly pick a size out of
    it; shipping a single 64px frame means the browser downsamples it itself
    and the thin strokes in the mark go soft. 16 and 32 are the two that
    actually get used, so they are rendered from the vector-ish source at their
    own size rather than resampled from each other.

  * **The small sizes get a little more room.** The mark is a pinwheel of four
    thin arcs; at 16px the gaps between them close up and it reads as a dot.
    The 16px frame is rendered with a slightly tighter crop so the strokes use
    more of the tile, while 32 and up keep the original proportions.

Run:  python3 tools/make_icons.py
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:  # pragma: no cover - the message is the point
    sys.exit('Pillow is required: python3 -m pip install pillow')

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'
SOURCE = PUBLIC / 'brand' / 'axiasoft-original.webp'
# The generated icons go here. See the note at the bottom of main() for why
# they are not in brand/ with the artwork they come from.
ICONS_DIR = PUBLIC / 'favicons'

# Every icon is written next to the artwork it came from, and copied to the
# repository root by tools/build_static.py along with the rest of public/.
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
# The PNG the manifest points at. 192 and 512 are the two Android asks for;
# 512 is also what a lot of link unfurlers and app switchers reach for.
PNG_SIZES = (192, 512)
# iOS rounds the corners itself and does not want transparency, so the touch
# icon is the mark on a solid tile.
TOUCH_SIZE = 180
TOUCH_BG = (8, 13, 24, 255)  # --bg, the site's dark canvas


def load_mark() -> Image.Image:
    """The mark, trimmed to its visible pixels and squared off.

    The source already sits in a square with symmetric padding, so the trim is
    a normalisation rather than a crop: if the artwork is ever replaced with
    something off-centre, this puts the icon back on centre instead of
    inheriting the new file's margins.
    """
    image = Image.open(SOURCE).convert('RGBA')
    box = image.getbbox() or image.split()[-1].getbbox()
    if box:
        image = image.crop(box)
    side = max(image.size)
    square = Image.new('RGBA', (side, side), (0, 0, 0, 0))
    square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
    return square


def render(mark: Image.Image, size: int, *, crop: float = 1.0) -> Image.Image:
    """The mark at `size`, optionally cropped by `crop` to fill more of the tile.

    `crop` < 1 takes a slightly tighter window on the artwork, which makes the
    strokes thicker relative to the tile - the thing that keeps a 16px favicon
    from closing up into a smudge.
    """
    if crop != 1.0:
        side = max(1, round(mark.width * crop))
        inset = (mark.width - side) // 2
        mark = mark.crop((inset, inset, inset + side, inset + side))
    return mark.resize((size, size), Image.LANCZOS)


def main() -> int:
    mark = load_mark()
    print(f'source : {SOURCE.relative_to(ROOT)} ({mark.width}x{mark.height} after trim)')

    # ---- favicon.ico: several frames, each rendered at its own size ---------
    frames = []
    for size in ICO_SIZES:
        # 16 and 24 are the sizes where the mark's gaps disappear; 32 is the
        # boundary and keeps the full frame.
        tight = 0.86 if size <= 24 else 1.0
        frames.append(render(mark, size, crop=tight))
    ico = PUBLIC / 'favicon.ico'
    # `sizes` is taken from the frames themselves so the two cannot disagree.
    frames[-1].save(ico, format='ICO', sizes=[(f.width, f.height) for f in frames])
    print(f'wrote  : {(ico.relative_to(ROOT))} ({", ".join(f"{s}" for s in ICO_SIZES)} px)')

    # ---- PNGs for the manifest and for iOS ---------------------------------
    # They live in public/favicons/, not public/brand/: brand/ is WebP-only by
    # an existing rule, and that rule is about *logos* - page artwork, where a
    # PNG was 5x the weight of the WebP beside it. A manifest icon and an
    # apple-touch-icon cannot be WebP: the manifest's `type` is read by app
    # stores and older Android, and iOS only accepts PNG for the touch icon.
    # A tab icon is not a logo, so it gets its own directory rather than an
    # exception in that rule.
    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    for size in PNG_SIZES:
        target = ICONS_DIR / f'axiasoft-icon-{size}.png'
        render(mark, size).save(target, format='PNG', optimize=True)
        print(f'wrote  : {target.relative_to(ROOT)} ({size} px)')

    touch = Image.new('RGBA', (TOUCH_SIZE, TOUCH_SIZE), TOUCH_BG)
    # Two thirds of the tile, which is the proportion Apple's own icons use and
    # leaves room for the system's rounded-corner mask.
    inner = round(TOUCH_SIZE * 0.68)
    glyph = render(mark, inner)
    touch.alpha_composite(glyph, ((TOUCH_SIZE - inner) // 2, (TOUCH_SIZE - inner) // 2))
    touch_path = ICONS_DIR / 'axiasoft-touch-icon.png'
    touch.convert('RGB').save(touch_path, format='PNG', optimize=True)
    print(f'wrote  : {touch_path.relative_to(ROOT)} ({TOUCH_SIZE} px)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
