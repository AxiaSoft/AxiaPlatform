"""Storefront settings: schema, defaults and validation.

The admin console can change how the public website behaves — the announcement
bar, the hero copy, contact details and which sections are visible. Those values
live in one JSON document so they can be written by the SQLite server and by the
GitHub Pages demo (localStorage) from the same definition.

This module is the single source of truth: ``server/app.py`` stores the values,
``tools/build_static.py`` ships the defaults to the browser build, and
``public/demo-backend.js`` reads them back.
"""
from __future__ import annotations

import re

EMAIL_RE = re.compile(r'[^@\s]+@[^@\s]+\.[^@\s]+')
LINK_RE = re.compile(r'^(?:https://[^\s<>"\']+|#/[a-z0-9/_-]*)$', re.I)

# Ordered so the console can render groups without hard-coding them twice.
GROUPS = {
    'announcement': ['announcement_enabled', 'announcement_text', 'announcement_link', 'announcement_tone'],
    'hero': ['hero_title', 'hero_accent', 'hero_subtitle'],
    'contact': ['contact_email', 'contact_phone', 'github_url', 'footer_note'],
    'sections': ['show_catalog', 'show_services', 'show_aurion', 'show_about',
                 'show_contact', 'show_assistant', 'show_prices'],
    'appearance': ['default_theme', 'occasion', 'occasion_strength'],
    # Round 62, part 9: the controls an operator needs while the site is being
    # worked on rather than presented. Each one is a switch the public site
    # reads, so "maintenance" is a state the storefront can be put into and
    # taken out of from the console - not a file edited on the server and a
    # deploy. They are grouped apart from `sections` on purpose: hiding the
    # catalogue is an editorial decision, taking orders out of service is an
    # operational one, and an operator looking for the second should not have
    # to read through the first to find it.
    'maintenance': ['maintenance_mode', 'maintenance_message', 'pause_checkout',
                    'pause_contact', 'show_banner_again'],
    # Brands are not a form of scalar fields but a list the console edits with
    # its own editor; it is grouped here so a caller that walks GROUPS to build
    # a settings form knows the key exists and is not silently droppable.
    'brands': ['brands'],
    'categories': ['categories'],
    'faq': ['faq'],
}

# The occasions the site can wear, and the palette each one means.
#
# A theme is six colours, not a stylesheet: the storefront already paints every
# surface from CSS custom properties, so an occasion only has to replace those
# variables and the whole site - header, buttons, glows, the CTA band - follows.
# Keeping them as data rather than as twelve stylesheets is what lets the console
# offer them as a list and both the server and the browser read the same table.
#
# `accent` is the interactive colour (links, buttons, the focus ring), `accentSoft`
# is the lighter half of its gradient, `glow` is the coloured haze behind the
# header and cards, `bg`/`surface` tint the page and its panels, and `ink` is the
# one decorative highlight (a star, a lantern, a snowflake).
#
# The Iranian dates move every year, so they are not scheduled here: the admin
# picks the occasion while it is running and turns it off afterwards. A scheduler
# that guessed the date would be wrong half the time and impossible to correct
# without a deploy.
OCCASIONS = {
    'none': {
        'label': 'No occasion', 'labelFa': 'بدون مناسبت',
        'accent': '', 'accentSoft': '', 'glow': '', 'bg': '', 'surface': '', 'ink': '',
    },
    # ---- Iranian occasions -------------------------------------------------
    'nowruz': {
        'label': 'Nowruz', 'labelFa': 'نوروز',
        'accent': '#2f9e6e', 'accentSoft': '#7fd6a8', 'glow': 'rgba(47,158,110,.22)',
        'bg': '#08150f', 'surface': 'rgba(14,38,27,.78)', 'ink': '#ffd166',
    },
    'yalda': {
        'label': 'Yalda night', 'labelFa': 'شب یلدا',
        'accent': '#d1495b', 'accentSoft': '#ff8fa3', 'glow': 'rgba(209,73,91,.24)',
        'bg': '#150a10', 'surface': 'rgba(48,14,26,.78)', 'ink': '#ffb3c1',
    },
    'ramadan': {
        'label': 'Ramadan', 'labelFa': 'رمضان',
        'accent': '#3d8bd4', 'accentSoft': '#8ec5f2', 'glow': 'rgba(61,139,212,.22)',
        'bg': '#0a1220', 'surface': 'rgba(16,32,54,.78)', 'ink': '#e8d8a8',
    },
    'eid_fitr': {
        'label': 'Eid al-Fitr', 'labelFa': 'عید فطر',
        'accent': '#c9a227', 'accentSoft': '#f0d878', 'glow': 'rgba(201,162,39,.22)',
        'bg': '#12100a', 'surface': 'rgba(40,34,14,.78)', 'ink': '#a8e6cf',
    },
    'eid_ghadir': {
        'label': 'Eid al-Ghadir', 'labelFa': 'عید غدیر',
        'accent': '#2f9e6e', 'accentSoft': '#ffd166', 'glow': 'rgba(47,158,110,.20)',
        'bg': '#0a1510', 'surface': 'rgba(14,38,27,.78)', 'ink': '#ffd166',
    },
    'chaharshanbe_suri': {
        'label': 'Chaharshanbe Suri', 'labelFa': 'چهارشنبه‌سوری',
        'accent': '#e8663d', 'accentSoft': '#ffb37a', 'glow': 'rgba(232,102,61,.24)',
        'bg': '#150d08', 'surface': 'rgba(48,22,12,.78)', 'ink': '#ffd166',
    },
    'sizdah_bedar': {
        'label': 'Sizdah Bedar', 'labelFa': 'سیزده‌بدر',
        'accent': '#3e9e4f', 'accentSoft': '#a8e063', 'glow': 'rgba(62,158,79,.22)',
        'bg': '#09140d', 'surface': 'rgba(16,38,24,.78)', 'ink': '#a8e063',
    },
    'muharram': {
        'label': 'Muharram', 'labelFa': 'محرم',
        'accent': '#5b6b7d', 'accentSoft': '#93a4b8', 'glow': 'rgba(91,107,125,.20)',
        'bg': '#0b0f14', 'surface': 'rgba(20,26,34,.80)', 'ink': '#c8d2df',
    },
    # ---- global occasions ---------------------------------------------------
    'new_year': {
        'label': 'New Year', 'labelFa': 'سال نو میلادی',
        'accent': '#c9a227', 'accentSoft': '#f5e28a', 'glow': 'rgba(201,162,39,.22)',
        'bg': '#12100a', 'surface': 'rgba(40,34,14,.78)', 'ink': '#f5e28a',
    },
    'christmas': {
        'label': 'Christmas', 'labelFa': 'کریسمس',
        'accent': '#c0392b', 'accentSoft': '#2f9e6e', 'glow': 'rgba(192,57,43,.22)',
        'bg': '#0e0a0a', 'surface': 'rgba(38,16,16,.78)', 'ink': '#f2f2f2',
    },
    'valentine': {
        'label': "Valentine's Day", 'labelFa': 'روز ولنتاین',
        'accent': '#d64570', 'accentSoft': '#ff9ab5', 'glow': 'rgba(214,69,112,.22)',
        'bg': '#140a10', 'surface': 'rgba(44,16,28,.78)', 'ink': '#ffc2d1',
    },
    'halloween': {
        'label': 'Halloween', 'labelFa': 'هالووین',
        'accent': '#e8862f', 'accentSoft': '#9b59b6', 'glow': 'rgba(232,134,47,.22)',
        'bg': '#0f0c0a', 'surface': 'rgba(34,24,16,.80)', 'ink': '#9b59b6',
    },
    'eid_mubarak': {
        'label': 'Eid (global)', 'labelFa': 'عید (جهانی)',
        'accent': '#2f9e6e', 'accentSoft': '#ffd166', 'glow': 'rgba(47,158,110,.22)',
        'bg': '#0a1510', 'surface': 'rgba(14,38,27,.78)', 'ink': '#ffd166',
    },
    'diwali': {
        'label': 'Diwali', 'labelFa': 'دیوالی',
        'accent': '#e8a33d', 'accentSoft': '#d64570', 'glow': 'rgba(232,163,61,.22)',
        'bg': '#14100a', 'surface': 'rgba(44,32,14,.78)', 'ink': '#ffd166',
    },
    'lunar_new_year': {
        'label': 'Lunar New Year', 'labelFa': 'سال نو چینی',
        'accent': '#d1342b', 'accentSoft': '#e8a33d', 'glow': 'rgba(209,52,43,.24)',
        'bg': '#140a0a', 'surface': 'rgba(44,16,16,.78)', 'ink': '#ffd166',
    },
}

SPEC = {
    'announcement_enabled': {'type': 'bool'},
    'announcement_text': {'type': 'text', 'max': 180},
    'announcement_link': {'type': 'link'},
    'announcement_tone': {'type': 'enum', 'values': ('info', 'promo', 'warning')},

    'hero_title': {'type': 'text', 'max': 90},
    'hero_accent': {'type': 'text', 'max': 90},
    'hero_subtitle': {'type': 'text', 'max': 300},

    'contact_email': {'type': 'email'},
    'contact_phone': {'type': 'text', 'max': 40},
    'github_url': {'type': 'link'},
    'footer_note': {'type': 'text', 'max': 120},

    'show_catalog': {'type': 'bool'},
    'show_services': {'type': 'bool'},
    'show_aurion': {'type': 'bool'},
    'show_about': {'type': 'bool'},
    'show_contact': {'type': 'bool'},
    'show_assistant': {'type': 'bool'},
    'show_prices': {'type': 'bool'},

    'default_theme': {'type': 'enum', 'values': ('dark', 'light', 'system')},

    # ---- maintenance ------------------------------------------------------
    # Maintenance mode is a whole-site state, not a hidden section: the
    # storefront still answers, but every route shows the notice instead of its
    # content, and the console stays reachable so an operator can turn it off.
    # The default message is written for a visitor, not for an operator - the
    # person reading it did not schedule the work.
    'maintenance_mode': {'type': 'bool'},
    'maintenance_message': {'type': 'text', 'max': 240},
    # Two narrower switches, because a site being rebuilt is not always a site
    # to close. Pausing the contact form stops enquiries arriving in a mailbox
    # nobody is reading; pausing the catalogue stops people ordering a product
    # whose page is being rewritten. Both leave the rest of the site standing.
    'pause_checkout': {'type': 'bool'},
    'pause_contact': {'type': 'bool'},
    # The announcement bar is otherwise a one-shot: once a visitor dismisses it,
    # it is dismissed for good, and an operator who changed the message had no
    # way to make anybody see the new one. Raising this number shows the bar
    # again to every visitor who dismissed an earlier version.
    'show_banner_again': {'type': 'int', 'min': 0, 'max': 999},

    # Round 62: occasion theming. The administrator picks a date - Nowruz, Yalda,
    # Ramadan, Christmas, or "no occasion" - and the public site wears its
    # palette. The value is an id from OCCASIONS below; the palette itself is
    # not stored here, it is shipped with both the server and the browser so a
    # theme can never be half-downloaded or arrive corrupted.
    'occasion': {'type': 'enum', 'values': tuple(OCCASIONS)},
    'occasion_strength': {'type': 'enum', 'values': ('subtle', 'full')},

    # Which site brands the storefront offers. This used to be a hardcoded list
    # in public/brands.js, which meant adding a brand was a code change and a
    # deploy. It is data now: the console writes it, the storefront reads it.
    'brands': {'type': 'brands'},

    # The catalog categories, same story as brands: the storefront used to draw
    # its tabs from a literal ['Websites','Applications'] in public/app.js, so
    # renaming one meant editing three files. The console owns the list now.
    # An empty list is a valid answer - it means the catalog is not split into
    # categories at all, and the storefront hides the tab row.
    'categories': {'type': 'categories'},

    # The AURION questions, owned by the console. They were a literal array in
    # public/app.js, which meant every edit to a sentence about pricing was a
    # deploy. The console writes them; both the AURION page and its plan
    # landing read them. An empty list means "no questions", which the pages
    # render by omitting the section entirely.
    'faq': {'type': 'faq'},
}

# A brand is a small record, not free text, so it is checked field by field.
BRAND_FIELDS = ('id', 'name', 'nameFa', 'tagline', 'taglineFa',
                'accent', 'accentSoft', 'mark', 'logo')
BRAND_MAX = 12
CATEGORY_FIELDS = ('id', 'name', 'nameFa')
CATEGORY_MAX = 24
# A question has a short heading and a paragraph of answer, in both languages.
# The limits are generous enough for a real answer and small enough that pasting
# an entire policy document into one field is refused outright.
FAQ_FIELDS = ('q', 'qFa', 'a', 'aFa')
FAQ_MAX = 20
FAQ_QUESTION_MAX = 160
FAQ_ANSWER_MAX = 900
# Category ids appear in a URL query (?category=sites) and in the data attribute
# the tab button carries, so they stay in the same alphabet as product slugs.
ID_RE = re.compile(r'^[a-z0-9-]{2,40}$')
COLOUR_RE = re.compile(r'^#[0-9a-f]{6}$', re.I)
# Asset paths are stored the way assetUrl() in the storefront reads them: a
# root-relative path ('/brand/x.png'), a bare relative one ('brand/x.png',
# which assetUrl prefixes with the deploy base) or an absolute https URL. A
# scheme such as javascript: or data: is refused because these values end up in
# an <img src> and in a CSS background.
ASSET_RE = re.compile(r'^(?:/|https://)?[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$', re.I)

# Every value here is also the copy the storefront already ships, so an empty
# settings row renders exactly the site that existed before this feature.
DEFAULTS = {
    'announcement_enabled': False,
    'announcement_text': '',
    'announcement_link': '',
    'announcement_tone': 'info',

    'hero_title': 'Building digital experiences.',
    'hero_accent': "Engineering what's next.",
    'hero_subtitle': ('AXIASOFT creates thoughtful websites, mobile applications and custom software '
                      'that help ambitious teams move forward.'),

    'contact_email': '',
    'contact_phone': '',
    'github_url': '',
    'footer_note': 'Thoughtful software. Built for what comes next.',

    'show_catalog': True,
    'show_services': True,
    'show_aurion': True,
    'show_about': True,
    'show_contact': True,
    'show_assistant': True,
    'show_prices': True,

    'default_theme': 'dark',

    # Off by default, all four of them: a fresh install is an open site, and a
    # maintenance switch that shipped on would make every new installation look
    # broken. The message is written so that it reads correctly the moment an
    # operator flips the switch without editing it.
    'maintenance_mode': False,
    'maintenance_message': 'We are making a few changes. The site will be back shortly.',
    'pause_checkout': False,
    'pause_contact': False,
    'show_banner_again': 0,

    # Off by default: an occasion nobody chose must not repaint the site.
    'occasion': 'none',
    'occasion_strength': 'subtle',

    # Empty on purpose: a fresh install publishes no categories, so the catalog
    # shows one flat grid and no tab row. An operator adds them in the console;
    # the demo build ships its own list from tools/demo_catalog.py so a visitor
    # trying the demo has something to filter by.
    'categories': [],

    # The four brands ship with their names, taglines and colours but with no
    # image: the logos that used to be here were the studio's own artwork, and
    # shipping them meant the site carried somebody's drawings whether or not
    # they were wanted. An operator uploads their own marks in the console; the
    # storefront draws a monogram from the brand's initial until one exists.
    # The three questions the AURION page shipped with, now editable. They are
    # the default so a fresh install renders the site as it looked before the
    # console owned them, and an operator starts from real copy rather than a
    # blank editor. Emptying the list in the console removes the section, which
    # is a real choice and is stored as such.
    'faq': [
        {'q': 'Does AURION place trades?',
         'qFa': 'آیا اوریون معامله انجام می‌دهد؟',
         'a': 'No. This showcase does not connect to a broker or execute trades.',
         'aFa': 'نه. این نمایش به کارگزاری متصل نمی‌شود و معامله‌ای اجرا نمی‌کند.'},
        {'q': 'Can I purchase or activate a license?',
         'qFa': 'می‌توانم مجوز بخرم یا فعال کنم؟',
         'a': 'Not in this development phase. The packages are visual examples only.',
         'aFa': 'در این مرحلهٔ توسعه نه. بسته‌ها فقط نمونهٔ نمایشی هستند.'},
        {'q': 'Does it work with MetaTrader?',
         'qFa': 'با متاتریدر کار می‌کند؟',
         'a': 'AURION is a concept for a MetaTrader environment. No live integration is available.',
         'aFa': 'اوریون مفهومی برای محیط متاتریدر است. هیچ یکپارچه‌سازی زنده‌ای در دسترس نیست.'},
    ],

    'brands': [
        {'id': 'arya', 'name': 'Arya', 'nameFa': 'آریا',
         'tagline': 'Software with wings.', 'taglineFa': 'نرم‌افزاری با بال‌های پرواز.',
         'accent': '#1f5fa8', 'accentSoft': '#3f8ad8',
         'mark': 'brand/arya-logo.webp', 'logo': 'brand/arya-logo.webp'},
        {'id': 'ersha', 'name': 'Ersha', 'nameFa': 'ارشا',
         'tagline': 'Built to stand.', 'taglineFa': 'ساخته‌شده برای ماندن.',
         'accent': '#1b64a8', 'accentSoft': '#4d97d8',
         'mark': 'brand/ersha-logo.webp', 'logo': 'brand/ersha-logo.webp'},
        {'id': 'mino', 'name': 'Mino', 'nameFa': 'مینو',
         'tagline': 'Clarity, by design.', 'taglineFa': 'شفافیت، به‌صورت طراحی‌شده.',
         'accent': '#1a5c9e', 'accentSoft': '#4a8fd0',
         'mark': 'brand/mino-logo.webp', 'logo': 'brand/mino-logo.webp'},
        {'id': 'homa', 'name': 'Homa', 'nameFa': 'هما',
         'tagline': 'Rise above the noise.', 'taglineFa': 'بالاتر از همهمه.',
         'accent': '#1e5fa6', 'accentSoft': '#4d92d6',
         'mark': 'brand/homa-logo.webp', 'logo': 'brand/homa-logo.webp'},
    ],
}

# Section toggles also decide whether a route is reachable.
ROUTE_FLAGS = {
    '/products': 'show_catalog',
    '/services': 'show_services',
    '/aurion': 'show_aurion',
    '/about': 'show_about',
    '/contact': 'show_contact',
}


def _as_bool(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str) and value.strip().lower() in ('true', '1', 'yes', 'on'):
        return True
    if isinstance(value, str) and value.strip().lower() in ('false', '0', 'no', 'off', ''):
        return False
    return None


def clean_brand(raw, seen_ids):
    """Validate one brand. Returns ``(brand, error)``; error is a field message.

    A brand drives the header lockup, the accent colour and the page title, so
    a malformed one is worse than a missing one: it would put a broken image in
    the header of every page. Every field is therefore checked here rather than
    trusted, including the two asset paths and the two colours.
    """
    if not isinstance(raw, dict):
        return None, 'A brand must be an object.'
    brand = {}
    for field in BRAND_FIELDS:
        brand[field] = str(raw.get(field) or '').strip()

    brand['id'] = brand['id'].lower()
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,30}', brand['id']):
        return None, 'Brand id must be lowercase letters, numbers and hyphens (max 31).'
    if brand['id'] in seen_ids:
        return None, f'Two brands use the id "{brand["id"]}".'
    if not brand['name']:
        return None, 'A brand needs a name.'
    if len(brand['name']) > 40 or len(brand['nameFa']) > 40:
        return None, 'A brand name must be 40 characters or fewer.'
    if len(brand['tagline']) > 90 or len(brand['taglineFa']) > 90:
        return None, 'A tagline must be 90 characters or fewer.'
    for colour in ('accent', 'accentSoft'):
        if not COLOUR_RE.fullmatch(brand[colour]):
            return None, f'{colour} must be a #rrggbb colour.'
    # Either image may be absent. The shipped brands carry none — the studio
    # does not ship its artwork with the site — and the storefront draws a
    # monogram from the brand's initial until an operator uploads one. A path
    # that *is* given has to be one this site can serve, so the check is on the
    # shape, not on the presence.
    if brand['mark'] and not ASSET_RE.fullmatch(brand['mark']):
        return None, 'The header mark must be a path such as brand/name-mark.png.'
    if brand['logo'] and not ASSET_RE.fullmatch(brand['logo']):
        return None, 'The logo must be a path such as brand/name-logo.png.'
    return brand, None


def clean_brand_list(value):
    if not isinstance(value, list):
        return False, None
    if len(value) > BRAND_MAX:
        return False, None
    out, seen = [], set()
    for raw in value:
        brand, error = clean_brand(raw, seen)
        if error:
            return False, None
        seen.add(brand['id'])
        out.append(brand)
    return True, out


def clean_faq(raw, seen):
    """Validate one question/answer pair. Returns ``(entry, error)``.

    An entry needs an English question and answer. The Persian pair is
    optional: when it is empty the storefront shows the English text in both
    languages rather than a blank card, which is what an operator who only
    wrote one language would expect.
    """
    if not isinstance(raw, dict):
        return None, 'Each question must be an object.'
    item = {field: str(raw.get(field) or '').strip() for field in FAQ_FIELDS}
    if not item['q'] or len(item['q']) > FAQ_QUESTION_MAX:
        return None, f'A question is required (max {FAQ_QUESTION_MAX} characters).'
    if item['q'] in seen:
        return None, 'Questions must be unique.'
    if not item['a'] or len(item['a']) > FAQ_ANSWER_MAX:
        return None, f'An answer is required (max {FAQ_ANSWER_MAX} characters).'
    for field in ('qFa', 'aFa'):
        limit = FAQ_QUESTION_MAX if field == 'qFa' else FAQ_ANSWER_MAX
        if len(item[field]) > limit:
            return None, 'A Persian field is longer than its limit.'
    return item, None


def clean_faq_list(value):
    if not isinstance(value, list):
        return False, None
    if len(value) > FAQ_MAX:
        return False, None
    out, seen = [], set()
    for raw in value:
        item, error = clean_faq(raw, seen)
        if error:
            return False, None
        seen.add(item['q'])
        out.append(item)
    return True, out


def clean_category(raw, seen_ids):
    """Validate one catalog category. Returns ``(category, error)``.

    A category is deliberately tiny: an id the products reference and the two
    labels the storefront's tab row prints. Keeping the id separate from the
    label is what lets an operator rename "Websites" to "Sites" without touching
    every product that sits in it.
    """
    if not isinstance(raw, dict):
        return None, 'Each category must be an object.'
    cat = {field: str(raw.get(field) or '').strip() for field in CATEGORY_FIELDS}
    if not ID_RE.fullmatch(cat['id'] or ''):
        return None, 'Category id must be lowercase letters, digits and hyphens.'
    if cat['id'] in seen_ids:
        return None, 'Category ids must be unique.'
    if not cat['name'] or len(cat['name']) > 40:
        return None, 'Category name is required (max 40 characters).'
    if len(cat['nameFa']) > 40:
        return None, 'The Persian category name is too long.'
    return cat, None


def clean_category_list(value):
    if not isinstance(value, list):
        return False, None
    if len(value) > CATEGORY_MAX:
        return False, None
    out, seen = [], set()
    for raw in value:
        cat, error = clean_category(raw, seen)
        if error:
            return False, None
        seen.add(cat['id'])
        out.append(cat)
    return True, out


def clean_value(name, value):
    """Validate one setting. Returns ``(ok, cleaned)``.

    Unknown names are rejected rather than ignored so a typo in the console is a
    visible error instead of a setting that silently never saves.
    """
    rule = SPEC.get(name)
    if not rule:
        return False, None
    kind = rule['type']

    if kind == 'brands':
        return clean_brand_list(value)
    if kind == 'categories':
        return clean_category_list(value)
    if kind == 'faq':
        return clean_faq_list(value)
    if kind == 'bool':
        parsed = _as_bool(value)
        return (parsed is not None), parsed

    text = str(value if value is not None else '').strip()
    if kind == 'text':
        return len(text) <= rule['max'], text
    if kind == 'email':
        if not text:
            return True, ''
        return bool(EMAIL_RE.fullmatch(text)) and len(text) <= 254, text
    if kind == 'link':
        if not text:
            return True, ''
        return bool(LINK_RE.fullmatch(text)) and len(text) <= 300, text
    if kind == 'enum':
        values = rule['values']
        if text not in values:
            return False, None
        return True, text
    # A number, kept as a number. It exists for counters like the banner
    # version, where the value is compared rather than shown, and where a
    # string would compare as text ("10" sorts before "9"). The range is in the
    # rule so the console can render the same bounds it is held to.
    if kind == 'int':
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            return False, None
        low = rule.get('min')
        high = rule.get('max')
        if low is not None and number < low:
            return False, None
        if high is not None and number > high:
            return False, None
        return True, number
    if kind == 'brands':
        # Handled before the text branch, because a list is not text. It is
        # checked here so a caller that only looks at SPEC still works.
        return clean_brand_list(value)
    return False, None


def clean_settings(payload):
    """Validate a partial settings document.

    Returns ``(settings, errors)``. ``errors`` is a dict of field -> message so
    the console can show exactly which control was refused.
    """
    if not isinstance(payload, dict):
        return {}, {'_': 'Settings must be an object.'}
    cleaned = {}
    errors = {}
    for name, value in payload.items():
        ok, result = clean_value(name, value)
        if ok:
            cleaned[name] = result
        else:
            rule = SPEC.get(name) or {}
            if rule.get('type') == 'email':
                errors[name] = 'Enter a valid email address or leave the field empty.'
            elif rule.get('type') == 'link':
                errors[name] = 'Enter an https:// link or an in-site #/ link, or leave it empty.'
            elif rule.get('type') == 'enum':
                errors[name] = 'Choose one of the allowed values.'
            elif not rule:
                errors[name] = 'Unknown setting.'
            else:
                errors[name] = 'This value is too long or invalid.'
    return cleaned, errors


def merge(settings):
    """Return a complete settings document: stored values over the defaults."""
    merged = dict(DEFAULTS)
    for name in SPEC:
        if isinstance(settings, dict) and name in settings:
            ok, value = clean_value(name, settings[name])
            if ok and value is not None:
                merged[name] = value
    return merged
