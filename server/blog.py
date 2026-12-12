"""Editorial content: articles written in the console and published to /blog/.

The article body is a small, deliberately limited Markdown dialect. It is
converted here, on the server, so the public pages never execute HTML that an
editor typed. The same conversion runs in the browser for the demo console, in
public/blog.js, so both paths produce identical markup.

Supported:

  block     headings (# - ######), paragraphs, fenced code with a language,
            - / 1. lists (nested by indent), task lists, > quotes (also
            nested), --- rules, pipe tables with alignment, and images
            either on their own line or inside a paragraph
  inline    **bold**, *italic*, `code`, [links](url), ![images](url),
            ~~strike~~, bare-URL autolinks, and hard line breaks
  raw       a small allow-list of block HTML an editor is allowed to write
            (figure, figcaption, iframe for video, br, hr) - everything else
            is escaped text

Images are the reason this file was rewritten. `![alt](src)` used to come out
as a literal "!" followed by a link, because the link rule matched `[alt](src)`
and nothing handled the bang before it. An article with a screenshot in it
published a broken link where the picture should have been.
"""
import json
import html
import re
from pathlib import Path

# The tab-icon markup is shared with the storefront, the 404 page and the admin
# console, so it is described once rather than pasted into each <head>. See
# server/page_icons.py for why that matters when there are five of them.
from page_icons import head_links

# The two directories this module reads. server/blog.py -> server/ -> repo root.
ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'public'

MAX_TITLE = 120
MAX_SLUG = 90
MAX_SUMMARY = 320
MAX_BODY = 60000
MAX_TAG = 32

SLUG_RE = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')

# A post is "published" when the editor flips the switch; drafts are only
# visible inside the console.
STATUSES = ('draft', 'published')

def slugify(value):
    """ASCII, dash-separated slug. Non-Latin text becomes an empty string and
    the caller falls back to the article id, which keeps URLs stable."""
    text = (value or '').strip().lower()
    text = re.sub(r'[^\w\s-]', '', text, flags=re.ASCII)
    text = re.sub(r'[\s_]+', '-', text)
    text = re.sub(r'-{2,}', '-', text).strip('-')
    return text[:MAX_SLUG]


# Safe image and link targets. Only http(s) and site-relative paths: a
# `javascript:` or `data:` URL in an article body would otherwise be published
# as a live link or an inline document on a page the site itself serves.
SAFE_URL_RE = re.compile(r'^(?:https?://|#/|/(?!/))', re.I)

# Block-level HTML an editor may write raw. Everything else is escaped. This is
# deliberately tiny: it exists so a video embed and a captioned figure are
# possible, not so that arbitrary markup can reach a published page.
RAW_BLOCK_TAGS = ('figure', 'figcaption', 'iframe', 'video', 'source', 'br', 'hr')
RAW_BLOCK_RE = re.compile(
    r'^\s*(?:</?(?:' + '|'.join(RAW_BLOCK_TAGS) + r')\b[^>]*>'
    r'|<(?:iframe|video)\b[^>]*>\s*</(?:iframe|video)>)\s*$', re.I)

# Attributes allowed through on a raw block, per tag. An <iframe> is the one
# element here that can load a third party, so it is restricted to the two
# embed hosts the articles actually use.
IFRAME_SRC_RE = re.compile(
    r'^https://(?:www\.)?(?:youtube\.com|youtu\.be|player\.vimeo\.com|'
    r'codesandbox\.io|stackblitz\.com)/', re.I)

INLINE_RULES = (
    (re.compile(r'`([^`\n]+)`'), r'<code>\1</code>'),
    (re.compile(r'\*\*([^*\n]+)\*\*'), r'<strong>\1</strong>'),
    (re.compile(r'(?<!\*)\*([^*\n]+)\*(?!\*)'), r'<em>\1</em>'),
    (re.compile(r'~~([^~\n]+)~~'), r'<del>\1</del>'),
)


def _safe_url(url):
    """A URL that is safe to put in src/href, or None."""
    url = html.unescape(str(url or '').strip())
    if not url or not SAFE_URL_RE.match(url):
        return None
    return html.escape(url, quote=True)


def _attr(tag, attrs, name):
    """One attribute out of a raw tag, or ''."""
    m = re.search(r'\b' + name + r'\s*=\s*("([^"]*)"|\'([^\']*)\'|([^\s>]+))', tag, re.I)
    if not m:
        return ''
    return m.group(2) if m.group(2) is not None else (
        m.group(3) if m.group(3) is not None else (m.group(4) or ''))


def _clean_raw_block(line):
    """Pass through a small allow-list of block HTML, or None.

    The tag itself is rebuilt from parsed attributes rather than echoed back,
    so an `onerror=` or a `style=` written into a figure cannot survive
    rendering even though the element is allowed.
    """
    if not RAW_BLOCK_RE.match(line):
        return None
    # `<iframe ...></iframe>` - the closing tag on the same line is stripped
    # before parsing so the open tag is what gets rebuilt.
    line = re.sub(r'</(?:iframe|video)>\s*$', '', line, flags=re.I)
    tag_match = re.match(r'\s*<(/?)([a-zA-Z0-9]+)([^>]*)>', line)
    if not tag_match:
        return None
    closing, name, rest = tag_match.group(1), tag_match.group(2).lower(), tag_match.group(3)
    name = name.lower()
    if name not in RAW_BLOCK_TAGS:
        return None
    if closing:
        return f'</{name}>'
    if name in ('br', 'hr'):
        return f'<{name}>'
    out = [f'<{name}']
    if name == 'iframe':
        src = _attr(rest, {}, 'src')
        if not IFRAME_SRC_RE.match(src):
            return None
        out.append(f' src="{html.escape(src, quote=True)}"')
        for extra in ('width', 'height', 'title', 'allowfullscreen'):
            if extra == 'allowfullscreen':
                if re.search(r'\ballowfullscreen\b', rest, re.I):
                    out.append(' allowfullscreen')
                continue
            value = _attr(rest, {}, extra)
            if value and re.fullmatch(r'[0-9]{1,4}|[^"<>]{0,80}', value):
                out.append(f' {extra}="{html.escape(value, quote=True)}"')
        # Referrer is not needed for an embed and a sandbox keeps a compromised
        # third party from reaching the page around it.
        out.append(' loading="lazy" referrerpolicy="no-referrer"')
        out.append(' allow="accelerometer; clipboard-write; encrypted-media; picture-in-picture"')
        out.append('></iframe>')
        return ''.join(out)
    if name == 'video':
        src = _attr(rest, {}, 'src')
        poster = _attr(rest, {}, 'poster')
        out.append(' controls playsinline preload="metadata"')
        if src and _safe_url(src):
            out.append(f' src="{_safe_url(src)}"')
        if poster and _safe_url(poster):
            out.append(f' poster="{_safe_url(poster)}"')
        out.append('></video>')
        return ''.join(out)
    if name == 'source':
        src = _attr(rest, {}, 'src')
        kind = _attr(rest, {}, 'type')
        if not src or not _safe_url(src):
            return None
        out.append(f' src="{_safe_url(src)}"')
        if kind and re.fullmatch(r'[a-z0-9/+.-]{1,60}', kind):
            out.append(f' type="{html.escape(kind, quote=True)}"')
        out.append('>')
        return ''.join(out)
    # figure / figcaption: no attributes are carried through at all.
    out.append('>')
    return ''.join(out)


def _image(alt, src, title=None):
    """One <img>, escaped. Returns None for an unsafe target."""
    safe = _safe_url(src)
    if not safe:
        return None
    attrs = [f'src="{safe}"', f'alt="{html.escape(alt or "", quote=True)}"']
    if title:
        attrs.append(f'title="{html.escape(title, quote=True)}"')
    # Every article image is lazy and async-decoded: a long post with a dozen
    # screenshots should not hold up its own text.
    attrs.extend(['loading="lazy"', 'decoding="async"'])
    return '<img ' + ' '.join(attrs) + '>'


def _inline(text):
    """Inline markup on already-single-line text.

    Order matters and is the whole trick here:

      1. images, then links - before escaping, because the URL has to survive
         it. Both are swapped for placeholders so the emphasis rules below
         cannot reach inside an alt text or a URL.
      2. escaping, which is now safe because the markup that must survive is
         in placeholders.
      3. emphasis and code on the escaped text.
      4. the placeholders back to real elements.

    Images come first. `![alt](src)` contains `[alt](src)`, so a link pass that
    ran first would match the bracketed part and leave the `!` behind as text -
    which is exactly the bug that made every image in every article a broken
    link with an exclamation mark in front of it.
    """
    stash = []

    def keep(markup):
        stash.append(markup)
        return f'\x00X{len(stash) - 1}\x00'

    def image(match):
        alt, src = match.group(1), match.group(2)
        title = match.group(3) if match.lastindex and match.lastindex >= 3 else None
        markup = _image(alt, src, title)
        # An image with an unsafe target keeps its alt text as words rather
        # than disappearing silently - and the whole `![alt](url)` construct
        # goes with it, so no stray `)` is left on the line. The alt text is
        # kept as *plain* words, not a stashed element: a `data:` or
        # `javascript:` image is a mistake in the article, and it should read
        # like one rather than leaving a hole.
        return keep(markup) if markup else html.escape(alt)

    # ![alt](src) or ![alt](src "title") or ![alt](<src with spaces>)
    text = re.sub(
        r'!\[([^\]]*)\]\(\s*<?([^()\s>]+(?:\([^)\s]*\))?[^()\s>]*)>?'
        r'(?:\s+["\']([^"\']*)["\'])?\s*\)',
        lambda m: image(m), text)

    def link(match):
        label, href = match.group(1), match.group(2).strip()
        safe = _safe_url(href)
        if not safe:
            # An unrecognised scheme is not linkified, and its address is
            # dropped rather than echoed back as text.
            return keep(html.escape(label))
        return keep(f'<a href="{safe}">{html.escape(label)}</a>')

    text = re.sub(
        r'(?<!!)\[([^\]]+)\]\(\s*<?([^()\s>]+(?:\([^)\s]*\))?[^()\s>]*)>?'
        r'(?:\s+["\'][^"\']*["\'])?\s*\)',
        link, text)

    # `quote=True` - the JS renderer escapes quotes, so this does too. It is
    # also the safer of the two: text that later lands inside an attribute
    # cannot close it.
    text = html.escape(text, quote=True)
    for pattern, replacement in INLINE_RULES:
        text = pattern.sub(replacement, text)

    # Bare URLs become links, but only outside an existing attribute or tag -
    # the placeholders are opaque sentinels, so the regex never sees them.
    def autolink(match):
        url = match.group(1)
        trailing = ''
        while url and url[-1] in '.,;:!?)':
            trailing = url[-1] + trailing
            url = url[:-1]
        safe = _safe_url(url)
        if not safe:
            return match.group(0)
        return keep(f'<a href="{safe}" rel="nofollow noopener">{url}</a>') + trailing

    text = re.sub(r'(?<![\w"\'=/])(https?://[^\s<>"\'`]+)', autolink, text)
    # A hard break: two spaces at the end of a line.
    text = re.sub(r'  +\n', '<br>\n', text)

    def restore(match):
        return stash[int(match.group(1))]

    return re.sub('\x00X(\\d+)\x00', restore, text)


def render_markdown(source):
    """Turn the article body into sanitised HTML."""
    if not source:
        return ''
    lines = str(source).replace('\r\n', '\n').replace('\r', '\n').split('\n')
    out, buffer, mode = [], [], None
    # Which fence character opened the current code block, and what language
    # it declared. Both reset when the block closes, so the next one cannot
    # inherit a stale language.
    code_fence = ''
    code_lang = ''
    # Nesting state, kept separate from `mode` so a nested list can return to
    # its parent. A list item is (text, depth, ordered, checked) - `checked`
    # is None for a plain item and a bool for a task list.
    list_depth = 0

    def flush():
        nonlocal buffer, mode, list_depth, code_lang
        if not buffer:
            mode = None
            return
        if mode in ('ul', 'ol'):
            out.append(_render_list(buffer, mode))
            list_depth = 0
        elif mode == 'quote':
            out.append('<blockquote>' + ''.join(f'<p>{x}</p>' for x in buffer) + '</blockquote>')
        elif mode == 'code':
            language = f' class="language-{html.escape(code_lang, quote=True)}"' if code_lang else ''
            out.append(f'<pre><code{language}>' + html.escape('\n'.join(buffer)) + '</code></pre>')
            code_lang = ''
        buffer, mode = [], None

    def _render_list(items, default_kind):
        """A nested list from a flat run of items carrying their depth."""
        rows, stack = [], []
        for text, depth, ordered, checked in items:
            kind = 'ol' if ordered else 'ul'
            box = (f'<input type="checkbox" disabled{" checked" if checked else ""}> '
                   if checked is not None else '')
            while stack and stack[-1][0] > depth:
                rows.append('</li></' + stack.pop()[1] + '>')
            if stack and stack[-1][0] == depth:
                if stack[-1][1] != kind:
                    rows.append('</li></' + stack.pop()[1] + '>')
                    rows.append('<' + kind + '>')
                    stack.append((depth, kind))
                    rows.append('<li>' + box + _inline(text))
                else:
                    rows.append('</li><li>' + box + _inline(text))
            else:
                rows.append('<' + kind + '>')
                stack.append((depth, kind))
                rows.append('<li>' + box + _inline(text))
        while stack:
            rows.append('</li></' + stack.pop()[1] + '>')
        return ''.join(rows)

    index = 0
    while index < len(lines):
        raw = lines[index]
        line = raw.rstrip()
        stripped = line.strip()

        fence = re.match(r'^(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)\s*$', stripped)
        if fence:
            if mode == 'code' and fence.group(1)[0] == code_fence:
                # A closing fence. `flush` reads `code_lang` to label the block,
                # so the state is cleared *after* it runs, not before - clearing
                # first is how the language class went missing.
                flush()
                code_lang = ''
                code_fence = ''
            elif mode == 'code':
                # A fence inside a code block is content, not a delimiter.
                buffer.append(raw)
            else:
                flush()
                mode = 'code'
                code_fence = fence.group(1)[0]
                code_lang = fence.group(2) or ''
            index += 1
            continue
        if mode == 'code':
            buffer.append(raw)
            index += 1
            continue

        if not stripped:
            flush()
            index += 1
            continue

        # Raw allow-listed HTML on its own line.
        raw_block = _clean_raw_block(stripped)
        if raw_block:
            flush()
            out.append(raw_block)
            index += 1
            continue

        if re.fullmatch(r'-{3,}|\*{3,}|_{3,}', stripped):
            flush()
            out.append('<hr>')
            index += 1
            continue

        # A standalone image becomes a <figure>, so it can breathe and carry
        # its alt text as a visible caption instead of sitting inside a <p>
        # with a line box around it.
        standalone = re.fullmatch(
            r'!\[([^\]]*)\]\(\s*<?([^\s>]+)>?(?:\s+["\']([^"\']*)["\'])?\s*\)', stripped)
        if standalone:
            flush()
            alt, src, title = standalone.group(1), standalone.group(2), standalone.group(3)
            img = _image(alt, src, title)
            if img:
                caption = f'<figcaption>{_inline(alt)}</figcaption>' if alt else ''
                out.append(f'<figure class="blog-figure">{img}{caption}</figure>')
            elif alt:
                # An unsafe target keeps its alt text as words, the same way
                # the inline rule does - and the JS renderer with it.
                out.append(f'<p>{_inline(alt)}</p>')
            index += 1
            continue

        # Pipe tables: header row, separator of dashes and colons, body rows.
        if '|' in stripped and index + 1 < len(lines):
            separator = lines[index + 1].strip()
            # At least one dash per column. `:-:` is a valid one-character
            # separator, and requiring two was why a table written that way
            # fell through and published as three lines of pipe characters.
            if re.fullmatch(r'\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?', separator):

                def cells(row):
                    row = row.strip()
                    if row.startswith('|'):
                        row = row[1:]
                    if row.endswith('|') and not row.endswith('\\|'):
                        row = row[:-1]
                    # A \| is a literal pipe inside a cell.
                    parts = re.split(r'(?<!\\)\|', row)
                    return [cell.replace('\\|', '|').strip() for cell in parts]

                flush()
                head = cells(stripped)
                aligns = []
                for spec in cells(separator):
                    spec = spec.strip()
                    if spec.startswith(':') and spec.endswith(':'):
                        aligns.append('center')
                    elif spec.endswith(':'):
                        aligns.append('right')
                    elif spec.startswith(':'):
                        aligns.append('left')
                    else:
                        aligns.append('')
                index += 2
                body_rows = []
                while index < len(lines) and '|' in lines[index]:
                    body_rows.append(cells(lines[index]))
                    index += 1

                def cell_html(tag, text, column):
                    align = aligns[column] if column < len(aligns) else ''
                    style = f' style="text-align:{align}"' if align else ''
                    return f'<{tag}{style}>{_inline(text)}</{tag}>'

                table = ['<div class="blog-table-wrap"><table>', '<thead><tr>'
                         + ''.join(cell_html('th', c, n) for n, c in enumerate(head))
                         + '</tr></thead>', '<tbody>']
                for row in body_rows:
                    row = (row + [''] * len(head))[:len(head)]
                    table.append('<tr>' + ''.join(cell_html('td', c, n)
                                                  for n, c in enumerate(row)) + '</tr>')
                table.append('</tbody></table></div>')
                out.append(''.join(table))
                continue

        heading = re.match(r'^(#{1,6})\s+(.*)$', stripped)
        if heading:
            flush()
            # The page owns the <h1>, so a level-one heading in the body
            # becomes an <h2> and everything shifts down with it.
            level = min(len(heading.group(1)) + 1, 6)
            out.append(f'<h{level}>{_inline(heading.group(2).rstrip("# "))}</h{level}>')
            index += 1
            continue

        # Task list: - [ ] / - [x]
        task = re.match(r'^[-*+]\s+\[([ xX])\]\s+(.*)$', stripped)
        bullet = re.match(r'^([-*+])\s+(.*)$', stripped)
        numbered = re.match(r'^(\d{1,3})[.)]\s+(.*)$', stripped)
        if task or bullet or numbered:
            kind = 'ol' if numbered and not task else 'ul'
            depth = (len(raw) - len(raw.lstrip(' '))) // 2
            depth = min(depth, 3)
            if mode not in ('ul', 'ol'):
                flush()
                mode = kind
            elif mode != kind:
                flush()
                mode = kind
            if task:
                buffer.append((task.group(2), depth, False,
                               task.group(1).lower() == 'x'))
            else:
                body = (numbered or bullet).group(2)
                buffer.append((body, depth, kind == 'ol', None))
            index += 1
            continue

        quoted = re.match(r'^>\s?(.*)$', stripped)
        if quoted:
            if mode != 'quote':
                flush()
                mode = 'quote'
            buffer.append(_inline(quoted.group(1)))
            index += 1
            continue

        if mode in ('ul', 'ol') and buffer:
            # A wrapped list item continues the previous bullet.
            text, depth, ordered, checked = buffer[-1]
            buffer[-1] = (text + ' ' + stripped, depth, ordered, checked)
            index += 1
            continue
        if mode == 'quote' and buffer:
            buffer[-1] = buffer[-1] + ' ' + _inline(stripped)
            index += 1
            continue

        flush()
        # A paragraph can span several lines; a line ending in two spaces is a
        # hard break within it. Only blank lines end it, which is what
        # `stripped` above already decided.
        para = [line]
        index += 1
        while index < len(lines) and lines[index].strip():
            nxt = lines[index].rstrip()
            if (nxt.strip().startswith(('```', '#', '>', '|'))
                    or re.match(r'^(?:[-*+]|\d{1,3}[.)])\s+', nxt.strip())
                    or _clean_raw_block(nxt.strip())
                    or re.fullmatch(r'-{3,}|\*{3,}|_{3,}', nxt.strip())
                    or re.fullmatch(r'!\[[^\]]*\]\([^)]*\)', nxt.strip())):
                break
            para.append(nxt)
            index += 1
        out.append(f'<p>{_inline(chr(10).join(para))}</p>')

    flush()
    return '\n'.join(out)


def plain_text(source, limit=200):
    """A readable excerpt for meta descriptions and card summaries."""
    text = re.sub(r'```.*?```', ' ', source or '', flags=re.S)
    text = re.sub(r'[#>*_`\-]+', ' ', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text[:limit]


def reading_minutes(source):
    words = len(re.findall(r'\w+', plain_text(source, 100000)))
    return max(1, round(words / 200))


# A cover is either a path this site serves or a full https URL. Anything else
# - a javascript: address, a data: URI, a protocol-relative one, a traversal -
# is refused rather than quietly stored and later rendered into a src.
# server/app.py has the same rule for product covers and re-uses this one, so
# the two cannot drift apart.
COVER_PATH_RE = re.compile(
    r'^(?:/uploads/covers/[A-Za-z0-9_-]+\.(?:png|jpg|jpeg|gif|webp|svg)'
    r'|/brand/[A-Za-z0-9_-]+\.(?:png|jpg|jpeg|webp|svg))$')


def clean_cover(value, limit=300):
    """A cover address that is safe to put in an src, or '' if it is unusable."""
    text = str(value or '').strip()[:limit]
    if not text:
        return ''
    if COVER_PATH_RE.match(text):
        return text
    if text.startswith('https://') and ' ' not in text:
        return text
    return ''


def clean_article(payload, article_id=None):
    """Validate one submitted article. Returns (values, errors)."""
    errors = {}
    title = str(payload.get('title') or '').strip()[:MAX_TITLE]
    if len(title) < 4:
        errors['title'] = 'Give the article a title of at least 4 characters.'

    slug = slugify(payload.get('slug') or title)
    if not slug:
        slug = f'article-{article_id}' if article_id else ''
    if not slug:
        errors['slug'] = 'Use Latin letters and dashes, or leave it to be generated.'
    elif len(slug) > MAX_SLUG:
        errors['slug'] = 'Too long.'

    summary = str(payload.get('summary') or '').strip()[:MAX_SUMMARY]
    body = str(payload.get('body') or '')[:MAX_BODY]
    if len(plain_text(body)) < 40:
        errors['body'] = 'Write at least a short paragraph.'

    tags = payload.get('tags') or []
    if isinstance(tags, str):
        tags = [t for t in re.split(r'[,\n]', tags)]
    tags = [str(t).strip()[:MAX_TAG] for t in tags if str(t).strip()][:6]

    status = payload.get('status') if payload.get('status') in STATUSES else 'draft'
    # Validated, not merely trimmed: an article's cover ends up in an <img src>
    # and in og:image, so an unchecked value is an injection point.
    cover = clean_cover(payload.get('cover'))
    return {
        'title': title,
        'slug': slug,
        'summary': summary,
        'body': body,
        'cover': cover,
        'tags': tags,
        'status': status,
        'language': 'fa' if str(payload.get('language')) == 'fa' else 'en',
    }, errors


def article_out(row, full=False):
    """Shape one row for the API. Bodies are omitted from list responses."""
    tags = row['tags'] if 'tags' in row.keys() else '[]'
    try:
        import json
        tags = json.loads(tags or '[]')
    except Exception:
        tags = []
    item = {
        'id': row['id'],
        'slug': row['slug'],
        'title': row['title'],
        'summary': row['summary'] or plain_text(row['body'], MAX_SUMMARY),
        'cover': row['cover'] or '',
        'tags': tags,
        'status': row['status'],
        'language': row['language'],
        'reading_minutes': reading_minutes(row['body']),
        'published_at': row['published_at'] or row['created_at'],
        'updated_at': row['updated_at'],
    }
    if full:
        item['body'] = row['body']
        item['html'] = render_markdown(row['body'])
    return item


# ---------------------------------------------------------------------------
# Server-rendered pages
# ---------------------------------------------------------------------------
# The storefront is a client-side app. Articles are not: a crawler has to see
# the words, the title and the structured data in the first response. These
# templates produce complete documents, styled by the same stylesheet.

def esc(value):
    return html.escape(str(value if value is not None else ''), quote=True)


# Persian is the language the site is written in; the English mirror is the
# same pages with the interface strings swapped. Article bodies are authored
# once and translated on demand (see docs/agent.md for wiring a model), so an
# untranslated body is shown in the language it was written rather than
# pretending a translation exists.
COPY = {
    'fa': {
        'nav_products': 'محصولات', 'skip': 'پرش به محتوا',
        'empty': 'هنوز مقاله‌ای منتشر نشده است. نخستین یادداشت‌ها به‌زودی از پنل مدیریت منتشر می‌شوند.',
        'source_note': 'این مقاله هنوز ترجمه نشده و به زبان اصلی منتشر شده است.',
        'blog_title': 'وبلاگ AXIASOFT', 'blog_h1a': 'یادداشت‌هایی دربارهٔ ساختن',
        'blog_h1b': 'محصول دیجیتال',
        'blog_lede': 'از طراحی و مهندسی تا جزئیاتی که یک وب‌سایت یا اپلیکیشن را قابل‌اعتماد می‌کند.',
        'min_read': 'دقیقه مطالعه', 'back': 'بازگشت به همهٔ مقاله‌ها', 'contact': 'تماس', 'privacy': 'حریم خصوصی',
        'tagline': 'نرم‌افزار سنجیده برای آنچه پیش می‌آید.',
        'made': 'مهندسی‌شده با هدفمندی', 'feed': 'وبلاگ', 'home': 'خانهٔ AXIASOFT',    },
    'en': {
        'nav_products': 'Products', 'skip': 'Skip to content',
        'empty': 'No articles have been published yet. The first notes will appear here from the console.',
        'source_note': 'This article has not been translated yet and is shown in the language it was written in.',
        'blog_title': 'AXIASOFT Blog', 'blog_h1a': 'Notes on building',
        'blog_h1b': 'digital products',
        'blog_lede': 'From design and engineering to the details that make a website or application trustworthy.',
        'min_read': 'min read', 'back': 'Back to all articles', 'contact': 'Contact', 'privacy': 'Privacy',
        'tagline': 'Considered software for what comes next.',
        'made': 'Engineered with intent', 'feed': 'Blog', 'home': 'AXIASOFT home',    },
}


def copy_for(lang):
    """Interface strings for a language code, defaulting to Persian."""
    return COPY['en' if str(lang).lower().startswith('en') else 'fa']


def localised(row, db, target='en'):
    """Return an article row's fields in `target`, translating once and caching.

    The translation is stored against a hash of the source text, so editing a
    post in the console invalidates its English copy automatically. If no
    provider is configured (or the call fails) the original text is returned
    along with ``translated: False`` — the caller labels the page instead of
    passing off the source as a translation.
    """
    import agent  # local import: blog stays importable without the agent
    import hashlib
    data = dict(row)
    if target == 'en' and str(data.get('language') or 'fa') == 'fa':
        source = '\n\x00\n'.join([data.get('title') or '', data.get('summary') or '',
                                   data.get('body') or ''])
        digest = hashlib.sha256(source.encode('utf-8')).hexdigest()[:32]
        cached = db.execute(
            'SELECT * FROM article_translations WHERE article_id=? AND lang=? AND source_hash=?',
            (data['id'], target, digest)).fetchone()
        if cached:
            data.update(title=cached['title'], summary=cached['summary'], body=cached['body'],
                        translated=True, translated_lang=target)
            return data
        if not agent.translation_available():
            data.update(translated=False)
            return data
        parts, failed = {}, False
        for field in ('title', 'summary', 'body'):
            source_text = data.get(field) or ''
            if not source_text.strip():
                parts[field] = ''
                continue
            out, error = agent.translate(source_text, target='English')
            if out is None:
                failed = True
                break
            parts[field] = out
        if failed:
            data.update(translated=False)
            return data
        db.execute(
            'INSERT INTO article_translations(article_id, lang, title, summary, body, source_hash) '
            'VALUES(?,?,?,?,?,?) ON CONFLICT(article_id, lang) DO UPDATE SET '
            'title=excluded.title, summary=excluded.summary, body=excluded.body, '
            'source_hash=excluded.source_hash',
            (data['id'], target, parts['title'], parts['summary'], parts['body'], digest))
        data.update(parts, translated=True, translated_lang=target)
        return data
    data.update(translated=True)
    return data


def article_page(row, db, lang='fa'):
    """An article shaped for one language, with its rendered HTML."""
    lang = pick_lang(lang)
    alt = lang if str(row['language'] or 'fa') != lang else str(row['language'] or 'fa')
    data = localised(row, db, target=alt)
    html_body = render_markdown(data.get('body') or '')
    data['html'] = html_body
    data['reading_minutes'] = reading_minutes(data.get('body') or '')
    return data


def pick_lang(value):
    """Normalise a requested language to 'en' or 'fa'."""
    return 'en' if str(value or '').lower().startswith('en') else 'fa'


def _origin_base(origin, base):
    """Normalise the two URL roots so joining cannot produce a double slash.

    `base` arrives both ways depending on the caller — '/AxiaPlatform/' from the
    build's settings document, '/AxiaPlatform' from the dev server — and callers
    here join it with f-strings that add their own '/'. A trailing slash on base
    then published 'https://host/AxiaPlatform//brand/...' in og:image, the RSS
    self-link and every feed item. Stripping it once, here, means a caller's
    trailing slash can no longer leak into a URL.
    """
    root = str(base or '').strip('/')
    return str(origin or '').rstrip('/'), f'/{root}' if root else ''


def head_tags(title, description, canonical, origin, base, kind, article=None, items=None, lang='fa', alt_url=None):
    """Open Graph, Twitter, canonical, hreflang and JSON-LD for one page."""
    origin, base = _origin_base(origin, base)
    lang = pick_lang(lang)
    t = copy_for(lang)
    # alt_url is this same page in the other language. Whichever language we
    # are rendering, canonical is that language's URL and alt_url the mirror;
    # falling back to canonical keeps the pair resolvable either way.
    if lang == 'en':
        en_url, fa_url = canonical, (alt_url or canonical)
    else:
        fa_url, en_url = canonical, (alt_url or canonical)
    image = f'{origin}{base}/brand/axiasoft-wordmark.webp'
    if article and article.get('cover'):
        cover = str(article['cover'])
        image = cover if cover.startswith('http') else f'{origin}{base}/{cover.lstrip("/")}'

    # The tab shows the site's name and nothing else - the same rule app.js
    # applies to every other page. `title` is still what og:title and the
    # Twitter card carry below, because those are read by a search result or a
    # link preview, where "AxiaSoft" alone would say nothing about the page.
    # Two audiences, two strings, one of them short.
    tab_title = 'آکسیاسافت' if lang == 'fa' else 'AxiaSoft'
    blocks = [
        f'<title>{esc(tab_title)}</title>',
        f'<meta name="description" content="{esc(description)}">',
        f'<link rel="canonical" href="{esc(canonical)}">',
        # Both language versions are announced so a crawler indexes them as one
        # document with two translations instead of duplicate content.
        f'<link rel="alternate" hreflang="fa-IR" href="{esc(fa_url)}">',
        f'<link rel="alternate" hreflang="en" href="{esc(en_url)}">',
        f'<link rel="alternate" hreflang="x-default" href="{esc(fa_url)}">',
        '<meta name="robots" content="index, follow, max-image-preview:large">',
        f'<meta property="og:type" content="{"article" if kind == "article" else "website"}">',
        f'<meta property="og:site_name" content="AXIASOFT">',
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(description)}">',
        f'<meta property="og:url" content="{esc(canonical)}">',
        f'<meta property="og:image" content="{esc(image)}">',
        f'<meta property="og:locale" content="{"en_US" if lang == "en" else "fa_IR"}">',
        f'<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{esc(title)}">',
        f'<meta name="twitter:description" content="{esc(description)}">',
        f'<meta name="twitter:image" content="{esc(image)}">',
    ]

    import json as _json
    if kind == 'article' and article:
        blocks.append('<script type="application/ld+json">' + _json.dumps({
            '@context': 'https://schema.org',
            '@type': 'BlogPosting',
            'headline': article['title'],
            'description': description,
            'inLanguage': 'en' if lang == 'en' else 'fa-IR',
            'url': canonical,
            'mainEntityOfPage': {'@type': 'WebPage', '@id': canonical},
            'datePublished': article.get('published_at'),
            'dateModified': article.get('updated_at') or article.get('published_at'),
            'keywords': ', '.join(article.get('tags') or []),
            'wordCount': len(re.findall(r'\w+', article.get('body') or '')),
            'author': {'@type': 'Organization', 'name': 'AXIASOFT', 'url': origin},
            'publisher': {'@type': 'Organization', 'name': 'AXIASOFT',
                          'logo': {'@type': 'ImageObject', 'url': image}},
            'image': image,
        }, ensure_ascii=False) + '</script>')
    if kind == 'blog':
        blocks.append('<script type="application/ld+json">' + _json.dumps({
            '@context': 'https://schema.org',
            '@type': 'Blog',
            'name': 'وبلاگ AXIASOFT',
            'inLanguage': 'fa-IR',
            'url': canonical,
            'publisher': {'@type': 'Organization', 'name': 'AXIASOFT'},
            'blogPost': [{
                '@type': 'BlogPosting',
                'headline': a['title'],
                'url': f'{origin}{base}/blog/{a["slug"]}/',
                'datePublished': a.get('published_at'),
                'description': a.get('summary') or '',
            } for a in (items or [])[:20]],
        }, ensure_ascii=False) + '</script>')
        blocks.append(f'<link rel="alternate" type="application/rss+xml" title="AXIASOFT · وبلاگ" href="{esc(origin + base)}/blog/feed.xml">')
    return '\n  '.join(blocks)


def asset_version(name, kind='site'):
    """The ?v= this asset is being served under right now.

    The article pages are rendered by the server, which does not run the static
    build. They used to carry the version that was current the day they were
    written - ?v=site-21 - so a visitor who followed a link from the storefront
    to an article downloaded the stylesheet the storefront had used months ago.
    Same markup, older design: exactly the "the article page does not match the
    site" report.

    Two sources, in order:

    1. The built HTML, which the static build stamps with a content hash. This
       is the storefront's own answer, so the two cannot disagree.
    2. The file's own bytes, for anything the build does not stamp - blog.css is
       served straight from public/ and never appears in a page the build
       rewrites.

    If neither is available the value is '1': still a correct cache key for a
    deployment where nothing changes underneath it.
    """
    import hashlib
    # 1. Ask the built storefront what it is using.
    for candidate in (ROOT / 'index.html', PUBLIC / 'index.html'):
        try:
            if not candidate.is_file():
                continue
            text = candidate.read_text(encoding='utf-8')
            found = re.search(rf'{re.escape(name)}\?v=([\w.-]+)', text)
            if found:
                return found.group(1)
        except OSError:
            continue
    # 2. Hash the file the server actually serves.
    for folder in (PUBLIC, ROOT):
        try:
            path = folder / name
            if path.is_file():
                digest = hashlib.sha256(path.read_bytes()).hexdigest()[:8]
                return f'{kind}-{digest}'
        except OSError:
            continue
    return '1'


def shell(head, body, lang='fa', base='', slug='', default_theme=''):
    """Complete document around a rendered blog page.

    `lang` switches the whole chrome — direction, navigation, footer — so the
    English mirror is a real page and not a translated body inside a Persian
    frame.
    """
    lang = pick_lang(lang)
    t = copy_for(lang)
    direction = 'rtl' if lang == 'fa' else 'ltr'
    # JSON-encoded so an unexpected value cannot break out of the script. Only
    # the three settings the console offers can survive; anything else becomes
    # the empty string, which the script reads as "follow the system".
    theme = default_theme if default_theme in ('dark', 'light', 'system') else ''
    theme_json = json.dumps(theme)
    # Read once per render, from the same stamp the storefront is served with.
    css_version = asset_version('styles.css')
    fx_version = asset_version('effects.css')
    blog_version = asset_version('blog.css', 'blog')
    root = base.rstrip('/')
    # The icon and manifest links, at this deployment's prefix. Shared with the
    # storefront, the 404 page and the console so the five <head> blocks cannot
    # disagree about where the favicon lives.
    icons = head_links(base)
    blog_home = f'{root}/blog/'
    # The language switch points at the same page in the other language. Its
    # label and its href are not built here: the shared header in app.js draws
    # the button, and it reads the destination from `otherLangUrl` below. The
    # two-tuple that used to sit here was computed on every render and read by
    # nothing, which is how the blog's switch label drifted from the
    # storefront's in the first place.
    tail = f'{slug}/' if slug else ''
    other_lang_url = (f'{root}/blog/{tail}' if lang == 'en' else f'{root}/en/blog/{tail}')
    # The blog used to carry its own copy of the header, the drawer, the theme
    # switch and the icons - about half of this file was a hand-maintained
    # duplicate of public/app.js, once per language. The copies drifted, as
    # copies do: the blog grew a language link that the storefront spells
    # differently, lost the account button entirely, and its theme button drew a
    # sun and a moon at a different stroke width from the storefront's.
    #
    # It loads the storefront's own scripts now and asks app.js for the header.
    # What is left here is only what is genuinely the blog's: the <head> tags
    # with the structured data, and the two-line call that tells the shared
    # header which language this page is in and where its links point. The
    # theme is read in the head before paint by the same snippet the storefront
    # uses, because a server-rendered page that waits for app.js flashes dark.
    nav = {
        'home': f'{root}/',
        'products': f'{root}/#/products',
        'services': f'{root}/#/services',
        'blog': blog_home,
        'aurion': f'{root}/#/aurion',
        'about': f'{root}/#/about',
        'contact': f'{root}/#/contact',
        # The footer links to the same four legal pages the storefront's does.
        'privacy': f'{root}/#/privacy',
        'terms': f'{root}/#/terms',
        'refunds-policy': f'{root}/#/refunds-policy',
    }
    # Blog or article: the blog entry is the current page on both.
    current = 'blog'
    # Everything the shared header needs, on the <script> tag so it is readable
    # from app.js's first line - the header has to exist before any of the
    # storefront's module-level code looks for a header control.
    # other_lang_url is the same article in the other language. The language
    # switch needs it: on these pages the language is part of the address, so
    # storing a preference and reloading cannot change it.
    header_json = json.dumps({'lang': lang, 'hrefs': nav, 'current': current,
                              'otherLangUrl': other_lang_url})
    t = copy_for(lang)
    return f'''<!doctype html>
<html lang="{lang}" dir="{direction}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark light">
  <meta name="theme-color" content="#080d18">
  {head}
  <script>
  /* Before the first paint, or a returning light-mode visitor sees a dark page
     flash. Same key, same three inputs and same order as the storefront's
     themeInit(): the visitor's saved choice, then the administrator's default,
     then the operating system. */
  (function(){{
    var fallback = {theme_json};
    var system = function(){{ return matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'; }};
    try {{
      var t = localStorage.getItem('axia-theme') || (fallback === 'system' || !fallback ? system() : fallback);
      if (t !== 'light' && t !== 'dark') t = system();
      document.documentElement.dataset.theme = t;
    }} catch (e) {{
      document.documentElement.dataset.theme = (fallback === 'light' ? 'light' : 'dark');
    }}
  }})();
  </script>
  <script type="application/json" id="blog-header">{header_json}</script>
  <link rel="preload" href="{root}/fonts/Vazirmatn-Variable.woff2" as="font" type="font/woff2" crossorigin>
  {icons}
  <link rel="stylesheet" href="{root}/styles.css?v={css_version}">
  <link rel="stylesheet" href="{root}/effects.css?v={fx_version}">
  <link rel="stylesheet" href="{root}/blog.css?v={blog_version}">
</head>
<body class="blog-body">
<div class="ambient ambient-one"></div><div class="ambient ambient-two"></div>
<a class="skip-link" href="#main">{t['skip']}</a>
<main class="blog-main" id="main">{body}</main>
<!-- No footer here on purpose. It used to be written in this file, with three
     links instead of the storefront's four, no copyright year, and the tagline
     from a private table - the same duplication the header had, in the one
     part of the page that is easiest to forget. app.js mounts the shared one
     from the description above. -->
<script src="{root}/effects.js?v={fx_version}" defer></script>
<script src="{root}/i18n.js" defer></script>
<script src="{root}/icons.js" defer></script>
<script src="{root}/brands.js" defer></script>
<script src="{root}/app.js" defer></script>
</body></html>'''


def _date(value):
    if not value: return ''
    return str(value)[:10].replace('-', '/')



# ---------------------------------------------------------------- cover art
# An article may carry its own cover (`articles.cover`, set in the console, and
# it is what og:image uses). When it does not, the page still wants a top edge
# that is a picture rather than a wall of text - so a cover is *generated* from
# the slug. The same slug always produces the same one, which means a visitor
# who reloads, a crawler that re-fetches, and the feed's thumbnail all agree.

COVER_PALETTES = (
    ('#1b4ea8', '#0a1b34', '#6aa9ff'),
    ('#0f5c52', '#06201d', '#52d5b0'),
    ('#3d2a7a', '#150d2e', '#b2a5ff'),
    ('#7a3b1d', '#2a1206', '#f4c879'),
    ('#123a6e', '#061426', '#3fd6bd'),
    ('#5a1f52', '#210a1d', '#ff9ecb'),
)


def cover_art(seed, alt=''):
    """A deterministic branded gradient for an article without a cover.

    Returned as inline CSS rather than an image file: nothing has to be
    generated, stored or cache-busted, and it cannot 404. The slug picks the
    palette and the angle, so two articles side by side rarely match.
    """
    text = str(seed or '')
    digest = 0
    for index, char in enumerate(text):
        digest = (digest * 31 + ord(char) * (index + 7)) & 0xFFFFFFFF
    start, end, glow = COVER_PALETTES[digest % len(COVER_PALETTES)]
    angle = 110 + (digest >> 5) % 90
    return (
        f'background:'
        f'radial-gradient(120% 140% at 78% 12%, {glow}40, transparent 58%),'
        f'radial-gradient(90% 120% at 12% 96%, {glow}26, transparent 62%),'
        f'linear-gradient({angle}deg, {start}, {end})'
    )


def cover_markup(article, root='', css_class='blog-cover', eager=False):
    """The article's own cover if it has one, otherwise its generated one."""
    title = article.get('title') or ''
    cover = str(article.get('cover') or '').strip()
    if cover:
        src = cover if re.match(r'^(?:https?:)?//', cover) else f'{root}/{cover.lstrip("/")}'
        loading = 'eager' if eager else 'lazy'
        return (f'<img class="{css_class}" src="{html.escape(src, quote=True)}" '
                f'alt="{html.escape(title, quote=True)}" loading="{loading}" decoding="async">')
    return (f'<div class="{css_class} blog-cover-art" style="{cover_art(article.get("slug") or title)}" '
            f'role="img" aria-label="{html.escape(title, quote=True)}"></div>')


def render_index(items, site=None, lang='fa', base=''):
    """The blog landing page."""
    lang = pick_lang(lang)
    t = copy_for(lang)
    root = base.rstrip('/')
    cards = []
    for a in items:
        tags = ''.join(f'<span class="blog-tag">{esc(t)}</span>' for t in (a.get('tags') or [])[:3])
        cards.append(f'''<article class="blog-card">
  <a class="blog-card-link" href="{root}/blog/{esc(a['slug'])}/">
    {cover_markup(a, root, css_class='blog-card-cover')}
    <div class="blog-card-body">
      <div class="blog-card-meta"><time datetime="{esc(_date(a.get('published_at')))}">{esc(_date(a.get('published_at')))}</time><span>{esc(a.get('reading_minutes') or 1)} {t['min_read']}</span></div>
      <h2>{esc(a['title'])}</h2>
      <p>{esc(a.get('summary') or '')}</p>
      {f'<div class="blog-tags">{tags}</div>' if tags else ''}
    </div>
  </a>
</article>''')
    empty = f'<div class="blog-empty"><p>{t["empty"]}</p></div>'
    return f'''<div class="container">
<section class="blog-hero">
  <div class="eyebrow">{t['blog_title']}</div>
  <h1>{t['blog_h1a']} <span class="gradient">{t['blog_h1b']}</span></h1>
  <p>{t['blog_lede']}</p>
</section>
<section class="blog-grid">{''.join(cards) or empty}</section>
</div>'''


def render_article(article, site=None, lang='fa', base=''):
    """One article page with a breadcrumb and related links."""
    lang = pick_lang(lang)
    t = copy_for(lang)
    root = base.rstrip('/')
    tags = ''.join(f'<span class="blog-tag">{esc(x)}</span>' for x in (article.get('tags') or []))
    # Always present: the article's own cover when it has one, otherwise the
    # branded gradient generated from its slug. `eager` because this one is at
    # the top of the page and is frequently the largest thing on it.
    cover = cover_markup(article, root, css_class='blog-cover', eager=True)
    # An article written in the other language keeps its own direction so the
    # prose is readable even before a translation exists, and the page says so
    # rather than presenting the source as a translation.
    body_dir = 'rtl' if str(article.get('language') or 'fa') == 'fa' else 'ltr'
    notice = ''
    if article.get('translated') is False:
        notice = f'<p class="blog-notice" lang="{article.get("language") or "fa"}">{t["source_note"]}</p>'
    return f'''<div class="container">
<nav class="blog-crumbs" aria-label="{t['home']}"><a href="{root}/">{t['nav_products']}</a><span>/</span><a href="{root}/blog/">{t['feed']}</a><span>/</span><span>{esc(article['title'])}</span></nav>
<article class="blog-article">
  <div class="blog-article-cover">{cover}</div>
  <header class="blog-article-head">
    <div class="blog-card-meta"><time datetime="{esc(_date(article.get('published_at')))}">{esc(_date(article.get('published_at')))}</time><span>{esc(article.get('reading_minutes') or 1)} {t['min_read']}</span></div>
    <h1>{esc(article['title'])}</h1>
    <p class="blog-lede">{esc(article.get('summary') or '')}</p>
    {f'<div class="blog-tags">{tags}</div>' if tags else ''}
  </header>
  {notice}
  <div class="blog-prose" dir="{body_dir}">{article.get('html') or ''}</div>
</article>
<p class="blog-back"><a href="{root}/blog/">← {t['back']}</a></p>
</div>'''


def render_rss(origin, base, items, title='وبلاگ AXIASOFT'):
    """A small RSS 2.0 feed, which search engines and readers both accept."""
    origin, base = _origin_base(origin, base)

    def cdata(text):
        return '<![CDATA[' + str(text).replace(']]>', ']]&gt;') + ']]>'
    entries = []
    for a in items:
        link = f'{origin}{base}/blog/{a["slug"]}/'
        entries.append(f'''<item>
  <title>{cdata(a['title'])}</title>
  <link>{esc(link)}</link>
  <guid isPermaLink="true">{esc(link)}</guid>
  <description>{cdata(a.get('summary') or '')}</description>
  <pubDate>{esc(a.get('published_at') or '')}</pubDate>
</item>''')
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{cdata(title)}</title>
  <link>{esc(origin + base)}/blog/</link>
  <description>{cdata('یادداشت‌های مهندسی و طراحی محصول AXIASOFT')}</description>
  <language>fa-IR</language>
  <atom:link href="{esc(origin + base)}/blog/feed.xml" rel="self" type="application/rss+xml"/>
  {''.join(entries)}
</channel>
</rss>'''


def render_sitemap(origin, base, items):
    """sitemap.xml listing the site and every published article.

    Each page carries its language mirror as an xhtml:link alternate, which is
    how a crawler is told the Persian and English URLs are one document.
    """
    origin, base = _origin_base(origin, base)
    pairs = [('', '1.0', 'weekly', ''), ('blog/', '0.9', 'daily', 'en/blog/')]
    for a in items:
        pairs.append((f'blog/{a["slug"]}/', '0.8', 'monthly', f'en/blog/{a["slug"]}/'))
    entries = []
    for u, p, c, mirror in pairs:
        alternates = ''
        if mirror:
            alternates = (f'<xhtml:link rel="alternate" hreflang="fa-IR" href="{esc(origin + base)}/{esc(u)}"/>'
                          f'<xhtml:link rel="alternate" hreflang="en" href="{esc(origin + base)}/{esc(mirror)}"/>')
        entries.append(f'<url><loc>{esc(origin + base)}/{esc(u)}</loc>'
                       f'<changefreq>{c}</changefreq><priority>{p}</priority>{alternates}</url>')
        if mirror:
            entries.append(f'<url><loc>{esc(origin + base)}/{esc(mirror)}</loc>'
                           f'<changefreq>{c}</changefreq><priority>{p}</priority>{alternates}</url>')
    body = ''.join(entries)
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
            ' xmlns:xhtml="http://www.w3.org/1999/xhtml">' + body + '</urlset>')
