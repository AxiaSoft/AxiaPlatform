"""AXIASOFT API and development server.

Production deployments should still move to a hardened ASGI/WSGI stack and
PostgreSQL. This module is a development server, but it is now defensive:

* every database connection is closed on every path (no wedged SQLite locks);
* JSON writes are atomic per request (BEGIN IMMEDIATE / COMMIT / ROLLBACK);
* fixed-name rate-limit buckets, per-email lockout, body-size and header limits;
* bounded in-flight requests per client and overall, plus a slow-header guard;
* restrictive security headers, no directory listing, no static caching surprises.

Abuse control can be tuned with environment variables documented in README.md.
"""
from http.server import HTTPServer, SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote
from datetime import datetime, timedelta, timezone
from email.utils import formatdate
from socketserver import ThreadingMixIn
import base64
import gzip
import hashlib
import hmac
import http.client
import io
import json
import os
import re
import secrets
import signal
import socket
import sqlite3
import sys
import threading
import time
import uuid

import db as database
import audit_export
import blog
import roles
import agent
import xiona_engine
import uploads
import site_settings
import db_console
from db import connect, init, ROOT, DB_PATH
from security import (
    ConcurrencyGuard,
    Lockout,
    RateLimiter,
    client_from_forwarded,
    env_float,
    env_int,
    normalize_ip,
)

PUBLIC = ROOT / 'public'
SESSION_DAYS = 7
STATUSES = ['Submitted', 'Under Review', 'Requirements Analysis', 'Quotation Sent', 'Awaiting Confirmation', 'In Development', 'Testing', 'Ready for Delivery', 'Delivered', 'Cancelled']

# --------------------------------------------------------------------------- #
# Tunables (environment overridable, documented in README)                     #
# --------------------------------------------------------------------------- #
MAX_INFLIGHT_PER_CLIENT = env_int('AXIA_MAX_INFLIGHT_PER_CLIENT', 16, 1, 256)
MAX_BODY_BYTES = env_int('AXIA_MAX_BODY_BYTES', 100_000, 1_024, 1_000_000)
MAX_HEADER_BYTES = env_int('AXIA_MAX_HEADER_BYTES', 16_384, 1_024, 131_072)
HEADER_TIMEOUT = env_float('AXIA_HEADER_TIMEOUT', 10.0, 1.0, 120.0)
SOCKET_TIMEOUT = env_float('AXIA_SOCKET_TIMEOUT', 20.0, 2.0, 300.0)
TRUSTED_PROXIES = {p.strip() for p in (os.environ.get('AXIA_TRUSTED_PROXIES') or '').split(',') if p.strip()}

RATE_WINDOW = 60
# On bigger machines allow proportionally more concurrent work (the ceiling that
# actually protects the process), while per-client limits stay strict.
CPU_HINT = os.cpu_count() or 2
MAX_INFLIGHT = env_int('AXIA_MAX_INFLIGHT', min(1024, max(256, CPU_HINT * 32)), 8, 8192)
RATE_LIMITS = {
    # bucket            per-window limit (per client)
    'api_read': env_int('AXIA_RATE_READ', 1800),
    'identity': env_int('AXIA_RATE_IDENTITY', 3000),
    'api_write': env_int('AXIA_RATE_WRITE', 120),
    'auth': env_int('AXIA_RATE_AUTH', 30),
    'register': env_int('AXIA_RATE_REGISTER', 12),
    'support': env_int('AXIA_RATE_SUPPORT', 10),
    'static': env_int('AXIA_RATE_STATIC', 3000),
}
WRITE_COST = {'register': 1}
LOCKOUT_THRESHOLD = env_int('AXIA_LOCKOUT_THRESHOLD', 8, 2, 100)
LOCKOUT_SECONDS = env_int('AXIA_LOCKOUT_SECONDS', 900, 30, 86_400)

RATE = RateLimiter()
GUARD = ConcurrencyGuard(MAX_INFLIGHT, MAX_INFLIGHT_PER_CLIENT)
LOGIN_LOCKOUT = Lockout(LOCKOUT_THRESHOLD, LOCKOUT_SECONDS)

# In-flight database connections owned by the current request.
_local = threading.local()
STATIC_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.webp': 'image/webp',
    '.ico': 'image/x-icon',
    '.woff2': 'font/woff2',
    '.woff': 'font/woff',
    '.txt': 'text/plain; charset=utf-8',
    '.xml': 'application/xml; charset=utf-8',
    '.webmanifest': 'application/manifest+json',
}
BIG_ASSET_TYPES = {'.png', '.jpg', '.jpeg', '.webp', '.woff2', '.woff', '.ico'}
# Buckets that must always be counted per network address, never per session.
PER_IP_BUCKETS = {'auth', 'register'}
# Routes that monitoring may poll freely: never rate limited, never shed.
UNMETERED_PATHS = {'/api/health'}
IMMUTABLE_DIRS = ('/fonts/', '/brand/')
# path+mtime+size -> compressed bytes. Small and fixed: the site ships about a
# dozen text files. Cleared wholesale rather than evicted, because a rebuild
# changes every entry at once anyway.
_GZIP_CACHE = {}
# Only text is worth compressing; a PNG or a woff2 is already compressed and
# gzipping it just burns CPU to add a header.
COMPRESSIBLE_TYPES = ('text/', 'application/javascript', 'application/json',
                      'application/xml', 'image/svg+xml', 'application/manifest+json')
COMPRESS_MIN_BYTES = 1024


def file_etag(stat):
    """A strong validator for a static file: size and mtime, both in hex.

    The same pair the gzip cache is keyed on, for the same reason - a rebuild
    changes one or the other, so a client can never be told "unchanged" about a
    file that is not the one it holds.
    """
    return '"%x-%x"' % (stat.st_size, stat.st_mtime_ns)


def etag_matches(header, etag):
    """Whether an If-None-Match header covers ``etag``.

    The grammar allows a list, weak prefixes and ``*``. Only the common shape
    is handled exactly; anything unrecognised returns False, which costs a full
    response and never serves the wrong bytes.
    """
    if not header:
        return False
    if header.strip() == '*':
        return True
    for candidate in header.split(','):
        candidate = candidate.strip()
        if candidate.startswith('W/'):
            candidate = candidate[2:].strip()
        if candidate == etag:
            return True
    return False


def compressed_static(path, content_type, accept_encoding=''):
    """Return ``(body, encoding)`` for a static file, gzipped when it pays.

    The handler used to copy every file byte for byte, so a visitor downloaded
    64KB of CSS and 87KB of JS uncompressed. These compress about four to one;
    the cache is keyed on the file's mtime so a rebuilt site can never serve
    yesterday's stylesheet.
    """
    try:
        stat = path.stat()
        raw = path.read_bytes()
    except OSError:
        raise
    worth = (any(content_type.startswith(prefix) for prefix in COMPRESSIBLE_TYPES)
             and len(raw) >= COMPRESS_MIN_BYTES)
    if not worth or 'gzip' not in accept_encoding.lower():
        return raw, None
    key = (str(path), stat.st_mtime_ns, stat.st_size)
    packed = _GZIP_CACHE.get(key)
    if packed is None:
        try:
            packed = gzip.compress(raw, compresslevel=6, mtime=0)
        except Exception:
            return raw, None
        if len(_GZIP_CACHE) > 96:
            _GZIP_CACHE.clear()
        _GZIP_CACHE[key] = packed
    # A body that does not actually shrink is sent as it is: the encoding
    # header would cost more than it saves.
    if len(packed) >= len(raw):
        return raw, None
    return packed, 'gzip'

EMAIL_RE = re.compile(r'[^@\s]+@[^@\s]+\.[^@\s]+')
SLUG_RE = re.compile(r'[a-z0-9-]{3,100}')
# A product's category is an id from the operator's own list, so it is checked
# for shape only — the set of valid ids lives in the settings document and can
# change without a code change. 'aurion' keeps its special meaning: it marks the
# showcase concept, which the storefront routes to its own page.
CATEGORY_ID_RE = re.compile(r'[a-z0-9-]{2,40}')
# Preview links are opened in a new tab by the storefront, so only plain https
# URLs on a real host are accepted. This blocks javascript:/data: payloads and
# anything the browser would have to guess about.
GITHUB_URL_RE = re.compile(r'^https://(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d{2,5})?(?:/[^\s<>"]*)?$', re.I)


def clean_github_url(value, limit=300):
    """Return a validated preview URL, or '' when the input is blank/unsafe."""
    url = clean(value, limit)
    if not url:
        return ''
    return url if GITHUB_URL_RE.match(url) else None
SAFE_PATH_RE = re.compile(r'^/[a-z0-9._/-]*$', re.IGNORECASE)

# Covers this server can vouch for: an uploaded file, or one of the images
# shipped in the brand folder. Both are paths inside the public tree, so a
# stored cover is always something the site itself serves.
# The rule lives in blog.py, which owns the article side of the same problem,
# and is re-exported here so products and articles cannot accept different
# things. `COVER_PATH_RE` stays because a couple of call sites read it.
COVER_PATH_RE = blog.COVER_PATH_RE


def clean_cover(value, limit=300):
    """Validate a product cover.

    Two shapes are accepted: a path produced by the upload endpoint, and a full
    https URL for a cover hosted elsewhere. Anything else - a javascript: URL, a
    data: URI, a protocol-relative address, a traversal attempt - is refused
    rather than quietly stored.

    Shares `blog.clean_cover`: the caller there wanted `''` for "unusable" and
    the caller here wants `None`, and that difference is the only reason this
    wrapper exists.
    """
    # Empty is not invalid: a product may have no cover at all, and the caller
    # treats `None` as "you sent something I cannot use". Only a *present but
    # unusable* value is refused.
    text = clean(value, limit)
    if not text:
        return ''
    return blog.clean_cover(text, limit) or None


# --------------------------------------------------------------------------- #
# Small helpers                                                               #
# --------------------------------------------------------------------------- #
def now():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.isoformat(timespec='seconds')


def hash_password(pw, salt=None):
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac('sha256', pw.encode(), salt, 310000)
    return 'pbkdf2_sha256$310000$' + base64.b64encode(salt).decode() + '$' + base64.b64encode(dk).decode()


def verify_password(pw, encoded):
    try:
        alg, rounds, salt, expected = encoded.split('$')
        return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256', pw.encode(), base64.b64decode(salt), int(rounds)), base64.b64decode(expected))
    except Exception:
        return False


def token_hash(v):
    return hashlib.sha256(v.encode()).hexdigest()


def clean(s, n=5000):
    return str(s or '').strip()[:n]


# A ticket's status, in every form the interface can produce.
#
# The database stores three canonical values. The console displays them through
# the site's dictionary, so a Persian operator clicks 'در حال انجام' and - until
# the <option value=> fix - that is literally what arrived here. Normalising at
# the edge means the stored data stays canonical no matter which console, cached
# or current, sent the request.
TICKET_STATUSES = ('Open', 'In progress', 'Closed')
TICKET_STATUS_ALIASES = {
    'open': 'Open', 'باز': 'Open',
    'in progress': 'In progress', 'in_progress': 'In progress',
    'در حال انجام': 'In progress', 'در حال پیگیری': 'In progress',
    'closed': 'Closed', 'closed.': 'Closed', 'بسته‌شده': 'Closed', 'بسته': 'Closed',
}


def ticket_status(value):
    """The canonical status for what a client sent, or None if it is unknown."""
    if value is None:
        return None
    if value in TICKET_STATUSES:
        return value
    text = str(value).strip()
    if text in TICKET_STATUSES:
        return text
    return TICKET_STATUS_ALIASES.get(text.lower())


# A ticket's priority. Same reasoning as the status above: the column already
# existed with a 'Normal' default, but nothing ever wrote another value, so a
# customer could not say "this is urgent" and the console could not sort by it.
TICKET_PRIORITIES = ('Low', 'Normal', 'High', 'Urgent')
TICKET_PRIORITY_ALIASES = {
    'low': 'Low', 'کم': 'Low', 'پایین': 'Low',
    'normal': 'Normal', 'medium': 'Normal', 'معمولی': 'Normal', 'متوسط': 'Normal',
    'high': 'High', 'بالا': 'High', 'زیاد': 'High',
    'urgent': 'Urgent', 'critical': 'Urgent', 'فوری': 'Urgent', 'خیلی فوری': 'Urgent',
}


def ticket_priority(value, default='Normal'):
    """The canonical priority for what a client sent, or the default."""
    if value is None:
        return default
    text = str(value).strip()
    if text in TICKET_PRIORITIES:
        return text
    return TICKET_PRIORITY_ALIASES.get(text.lower(), default)


def public_user(row):
    """What the client is told about an account.

    The administrator's role and its permissions travel with the session so the
    console can draw only the tabs this person can actually open. They are a
    convenience, never the check: every admin route re-reads the role from the
    database, so editing the response in a browser unlocks nothing.
    """
    data = {'id': row['id'], 'name': row['name'], 'email': row['email'],
            'role': row['role'], 'phone': row['phone']}
    if row['role'] == 'admin':
        try:
            stored = row['admin_role']
        except (IndexError, KeyError):
            stored = None
        role = roles.role_of(dict(row))
        data['admin_role'] = role
        data['admin_role_label'] = roles.ROLE_LABELS.get(role, 'Unknown role')
        data['admin_roles'] = roles.assigned_roles(dict(row))
        data['permissions'] = roles.permissions_of(dict(row))
    return data


# --------------------------------------------------------------------------- #
# Xiona's knowledge
# --------------------------------------------------------------------------- #
# The assistant learns from what the site publishes. These readers are the one
# definition of "published": the same query the catalog and the blog use, so the
# assistant can never cite something a visitor cannot open.

def _xiona_products():
    conn = database.connect()
    try:
        rows = conn.execute('SELECT * FROM products WHERE published=1 ORDER BY id').fetchall()
    finally:
        conn.close()
    out = []
    for row in rows:
        product = dict(row)
        try:
            product['features'] = json.loads(product.get('features') or '[]')
            product['technologies'] = json.loads(product.get('technologies') or '[]')
        except (TypeError, json.JSONDecodeError):
            product['features'] = product['technologies'] = []
        out.append(product)
    return out


def _xiona_articles():
    conn = database.connect()
    try:
        rows = conn.execute(
            "SELECT * FROM articles WHERE status='published' ORDER BY id").fetchall()
    finally:
        conn.close()
    return [blog.article_out(row, full=True) for row in rows]


def _xiona_stamp():
    """Cheap fingerprint of the published content.

    Rebuilding the index on every question would be wasteful; never rebuilding
    it would answer from a catalog the administrator already changed. A count
    plus the newest update is enough to notice both an edit and a new row.
    """
    conn = database.connect()
    try:
        # products has no updated_at column; an edit changes the title or the
        # body text, so fold the mutable fields into the stamp instead.
        products = conn.execute(
            "SELECT count(*), COALESCE(max(created_at), ''), "
            "COALESCE(sum(length(title) + length(summary) + length(description) "
            "+ length(cover) + length(price_label)), 0) "
            "FROM products WHERE published=1").fetchone()
        articles = conn.execute(
            "SELECT count(*), COALESCE(max(COALESCE(updated_at, published_at, created_at)), '') "
            "FROM articles WHERE status='published'").fetchone()
        settings = conn.execute(
            'SELECT updated_at FROM site_settings WHERE id=1').fetchone()
    finally:
        conn.close()
    # Site settings are in the stamp because the FAQ answers the operator writes
    # are indexed too; without it, editing a question would leave the assistant
    # answering the previous wording until the next restart.
    return (tuple(products or (0, '')),
            tuple(articles or (0, '')),
            str(settings['updated_at']) if settings else '')


agent.configure_content(_xiona_products, _xiona_articles, _xiona_stamp)


def _xiona_settings():
    """The storefront settings, so the FAQ answers are part of the index.

    Questions the operator writes in the console are published on the site; if
    the assistant cannot see them it refuses to answer what the page in front
    of the visitor displays.
    """
    conn = database.connect()
    try:
        return database.get_settings(conn)
    finally:
        conn.close()


agent.configure_settings(_xiona_settings)


def product_out(r):
    x = dict(r)
    try:
        x['features'] = json.loads(x['features'])
    except Exception:
        x['features'] = []
    try:
        x['technologies'] = json.loads(x['technologies'])
    except Exception:
        x['technologies'] = []
    return x


def ref(prefix):
    return prefix + '-' + uuid.uuid4().hex[:8].upper()


# Which permission group each administrator route belongs to. Ordered: the
# first prefix that matches wins, so the longer, more specific routes are
# listed before the collection they live under.
_ADMIN_ROUTES = (
    ('/api/admin/admins', 'admins'),
    ('/api/admin/tickets', 'support'),
    ('/api/admin/support', 'support'),
    ('/api/admin/customers', 'customers'),
    ('/api/admin/orders', 'sales'),
    ('/api/admin/refunds', 'sales'),
    ('/api/admin/products', 'catalog'),
    ('/api/admin/categories', 'catalog'),
    ('/api/admin/brands', 'catalog'),
    ('/api/admin/uploads', 'catalog'),
    ('/api/admin/articles', 'content'),
    ('/api/admin/settings', 'content'),
    ('/api/admin/site', 'content'),
    ('/api/admin/audit', 'activity'),
    ('/api/admin/agent', 'content'),
    # Everything else under /api/admin is the dashboard: it reads counts from
    # every area, so a role with no area at all still needs the overview to
    # land on something. It is read-only and carries no customer records.
    ('/api/admin/overview', 'activity'),
    # Round 62: the Database panel names the engine, the file path and every
    # table's row count. Nothing customer-specific, but it describes the
    # server's own configuration, so it is owner-only like the audit trail.
    ('/api/admin/database', 'database'),
)


def ADMIN_ROUTE_PERMISSION(path):
    """The permission group an /api/admin route needs.

    Anything not listed falls back to 'activity' - the read-only group - so a
    route added without a decision here is closed to everyone except the owner
    and the analyst, rather than open to all.
    """
    for prefix, permission in _ADMIN_ROUTES:
        if path == prefix or path.startswith(prefix + '/'):
            return permission
    return 'activity'


def validate_admin_access(data, primary):
    """Validate explicit grants; omitted arrays retain legacy single-role behavior."""
    selected = data.get('admin_roles')
    extra = data.get('extra_permissions')
    if selected is not None:
        if not isinstance(selected, list) or not selected or any(r not in roles.ADMIN_ROLES or r == 'owner' for r in selected):
            raise ValueError('Choose at least one valid non-owner role.')
        if primary not in selected:
            raise ValueError('The primary role must be selected.')
    if extra is not None:
        if not isinstance(extra, list) or any(p not in roles.PERMISSIONS or p == 'admins' for p in extra):
            raise ValueError('Choose valid additional permissions.')
    return (json.dumps(selected) if selected is not None else None,
            json.dumps(extra) if extra is not None else None)


def acquire_db():
    """Open and track a connection for the current request."""
    conn = connect()
    tracked = getattr(_local, 'conns', None)
    if tracked is None:
        tracked = _local.conns = []
    tracked.append(conn)
    return conn


def close_request_connections():
    tracked = getattr(_local, 'conns', None) or []
    while tracked:
        try:
            tracked.pop().close()
        except Exception:
            pass


def json_readable(raw):
    """Reject deeply nested JSON so recursive decoding cannot exhaust the stack."""
    depth = 0
    in_str = False
    esc = False
    for ch in raw:
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
        elif ch == '"':
            in_str = True
        elif ch in '{[':
            depth += 1
            if depth > 12:
                return False
        elif ch in '}]':
            depth -= 1
    return True


def is_json(payload):
    return isinstance(payload, dict)


class Reject(Exception):
    """Raised mid-request to send a clean error response."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# --------------------------------------------------------------------------- #
# Server                                                                      #
# --------------------------------------------------------------------------- #
class AxiServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = env_int('AXIA_BACKLOG', 256, 16, 4096)
    # Keep wfile unbuffered so each write reaches the socket immediately. This
    # is not what fixes the delayed-ACK stall (TCP_NODELAY below is), but it does
    # mean a response cannot be held in a userspace buffer waiting for a second
    # write that never comes.
    wbufsize = 0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.stopping = threading.Event()

    def finish_request(self, request, client_address):
        # Nagle's algorithm holds a small segment until the peer acknowledges
        # the previous one. Combined with the client's delayed ACK (which waits
        # up to 40ms before acknowledging) this server measured a flat 44ms on
        # *every* request made over a reused keep-alive connection - while the
        # same request on a fresh connection took 0.5ms. Browsers keep
        # connections alive, so every returning visitor paid it on every
        # request. Disabling Nagle on the accepted socket lets each response go
        # out at once, which is what a request/response protocol wants.
        try:
            request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except (OSError, AttributeError):
            pass
        super().finish_request(request, client_address)

    def process_request(self, request, client_address):
        # Bound total threads: refuse the connection rather than queueing forever.
        if GUARD.active >= MAX_INFLIGHT:
            GUARD.rejected += 1
            body = (b'{"error":"The server is at capacity. Please retry in a moment."}')
            head = (b'HTTP/1.1 503 Service Unavailable\r\n'
                    b'Content-Type: application/json; charset=utf-8\r\n'
                    b'Content-Length: ' + str(len(body)).encode() + b'\r\n'
                    b'Retry-After: 3\r\nCache-Control: no-store\r\n'
                    b'X-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n')
            try:
                request.settimeout(1.0)
                request.sendall(head + body)
            except OSError:
                pass
            try:
                request.close()
            except OSError:
                pass
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            try:
                request.close()
            except OSError:
                pass

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, TimeoutError, socket.timeout)):
            return
        super().handle_error(request, client_address)


def overview_counts(db):
    """The console's dashboard numbers, in three scans instead of twelve.

    Each of these used to be its own ``SELECT count(*)``: four passes over
    ``orders``, three over ``users`` and three over ``products`` to produce a
    dozen integers that a single grouped pass answers. The saving grows with
    the table, and the dashboard is the first thing the console asks for after
    every sign-in.

    The shape of the answer is unchanged: same keys, same values.
    """
    orders = {}
    for status, n in db.execute('SELECT status, count(*) FROM orders GROUP BY status'):
        orders[status] = n
    published_n = hidden_n = featured_n = 0
    for published, featured, n in db.execute(
            'SELECT published, featured, count(*) FROM products GROUP BY published, featured'):
        if published:
            published_n += n
            if featured:
                featured_n += n
        else:
            hidden_n += n
    customers = active = 0
    for role, is_active, n in db.execute(
            'SELECT role, active, count(*) FROM users GROUP BY role, active'):
        if role != 'customer':
            continue
        customers += n
        if is_active:
            active += n
    return {
        'customers': customers,
        'orders': sum(orders.values()),
        'pending': sum(orders.get(s, 0) for s in
                       ('Submitted', 'Under Review', 'Requirements Analysis')),
        'active': sum(orders.get(s, 0) for s in ('In Development', 'Testing')),
        'completed': orders.get('Delivered', 0),
        'tickets': db.execute("SELECT count(*) FROM tickets WHERE status='Open'").fetchone()[0],
        'refunds': db.execute("SELECT count(*) FROM refunds WHERE status='Under review'").fetchone()[0],
        'published': published_n,
        'hidden': hidden_n,
        'featured': featured_n,
        'customers_active': active,
        'customers_suspended': customers - active,
    }


class Handler(SimpleHTTPRequestHandler):
    server_version = 'AXIASOFT'
    sys_version = ''
    protocol_version = 'HTTP/1.1'
    timeout = SOCKET_TIMEOUT

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(PUBLIC), **kw)

    # -- logging / identity -------------------------------------------------- #
    def log_message(self, fmt, *args):
        print('%s - %s' % (self.client, fmt % args))

    def setup(self):
        self.client = normalize_ip(self.client_address[0])
        # Fallback only: handle_one_request re-stamps this for each request,
        # which is the granularity the header deadline is about.
        self._started = time.time()
        self._responded = False
        self._session_cookie = None
        self._new_csrf = None
        super().setup()

    def finish(self):
        close_request_connections()
        super().finish()

    def handle_one_request(self):
        close_request_connections()
        # The slow-header deadline is per *request*, not per connection.
        # `_started` was stamped once in setup(), so a kept-alive connection
        # older than HEADER_TIMEOUT had a deadline in the past and every later
        # request on it was answered 408 without reading a byte. That never
        # showed while connections closed after each response; once keep-alive
        # was made the HTTP/1.1 default the server began refusing the second
        # request on any connection older than ten seconds.
        self._started = time.time()
        try:
            super().handle_one_request()
            # The response is on the wire and `close_connection` is settled, so
            # this is the one place that knows both facts. A body the route did
            # not read is discarded here, before the connection is reused.
            if not self.close_connection:
                self._discard_unread_body()
        finally:
            close_request_connections()

    def _discard_unread_body(self):
        """Consume a request body this handler never read.

        A route can answer without reading the body: authentication fails, the
        rate limit trips, the method is not allowed. The bytes are still in the
        socket, and on a keep-alive connection the *next* request is parsed
        starting from them. The server log showed exactly that during a load
        test:

            {"subject":"Load test 41236",...}GET /blog/ HTTP/1.1" 400

        The fix is to read and drop whatever is left before the connection is
        reused. If the length is unknown or absurd the connection is closed
        instead - a dropped connection is honest, a desynchronised one is a
        request-smuggling primitive.
        """
        headers = getattr(self, 'headers', None)
        if headers is None:
            return
        try:
            declared = int(headers.get('Content-Length') or 0)
        except (TypeError, ValueError):
            self.close_connection = True
            return
        if declared <= 0:
            return
        if declared > MAX_BODY_BYTES:
            # Never read a body this large just to throw it away.
            self.close_connection = True
            return
        read = getattr(self, '_body_read', 0)
        left = declared - read
        if left <= 0:
            return
        try:
            # A bounded drain: the client has already sent this much or the
            # declared length is a lie, in which case the socket timeout ends it.
            while left > 0:
                chunk = self.rfile.read(min(left, 65536))
                if not chunk:
                    break
                left -= len(chunk)
        except (OSError, TimeoutError):
            self.close_connection = True

    def client_ip(self):
        try:
            return client_from_forwarded(self.headers.get('X-Forwarded-For'), self.client_address[0], TRUSTED_PROXIES)
        except Exception:
            return self.client

    # -- connection gate ----------------------------------------------------- #
    def _gate(self):
        """Best-effort in-flight accounting for every request.

        The key is resolved per request rather than from `self.client`, which is
        the socket peer fixed at setup. Behind a trusted proxy every connection
        arrives from the proxy's address, so keying on the peer put *all*
        visitors into one bucket and the 16-in-flight per-client ceiling then
        shed perfectly ordinary traffic. `client_ip()` honours X-Forwarded-For
        for a trusted peer and ignores it otherwise, so this is the same key the
        rate limiter already uses.
        """
        client = self.client_ip()
        self._gate_client = client
        if not GUARD.acquire(client):
            self._responded = True
            self._send_json({'error': 'The server is handling a high volume of requests. Please retry in a moment.'}, 503, extra={'Retry-After': '2'})
            return False
        self._gate_held = True
        return True

    def _release_gate(self):
        if getattr(self, '_gate_held', False):
            self._gate_held = False
            GUARD.release(getattr(self, '_gate_client', None) or self.client_ip())

    # -- responses ----------------------------------------------------------- #
    def _send_json(self, obj, status=200, extra=None, compress=True):
        raw = json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode()
        # API bodies were sent as-is, and the console's dashboard is 55KB of
        # JSON - mostly repeated keys and status strings, which is the easiest
        # thing there is to compress. Gzip takes it to about a tenth.
        # `separators` is the other half: the default `", "` and `": "` put a
        # space after every comma and colon in the whole document.
        encoding = ''
        if (compress and len(raw) >= COMPRESS_MIN_BYTES
                and 'gzip' in (self.headers.get('Accept-Encoding') or '')):
            candidate = gzip.compress(raw, compresslevel=6)
            if len(candidate) < len(raw):
                raw, encoding = candidate, 'gzip'
        self._responded = True
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        if encoding:
            self.send_header('Content-Encoding', encoding)
            self.send_header('Vary', 'Accept-Encoding')
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        # A HEAD response carries headers only. Writing the body anyway left
        # stray bytes on a keep-alive connection, where the next response
        # parser reads them as the start of a reply.
        if self.command == 'HEAD':
            return
        self._write_all(raw)

    def send_json(self, obj, status=200, headers=None):
        # Backwards-compatible alias used by the route handlers.
        self._send_json(obj, status, headers)

    def _write_all(self, body):
        """Write a response body, ignoring a client that has already gone.

        This does not change how many segments a response takes: `end_headers()`
        has already flushed the header block, so this is the second write. What
        made that second write cost 40ms was Nagle on the server paired with the
        client's delayed ACK - fixed by TCP_NODELAY on the accepted socket
        (AxiServer.finish_request). Measured here: 44.0ms on every request over
        a keep-alive connection before the socket change, 0.14ms after.

        This exists so every response writer shares one place that handles
        HEAD, a body that cannot be written at all, and the fact that a visitor
        closing a tab mid-response is not worth a traceback.
        """
        if body is None or self.command == 'HEAD':
            return
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            # The visitor closed the tab mid-response. Not an error worth a
            # traceback, and the request is finished either way.
            self.close_connection = True

    def body(self):
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
        except (TypeError, ValueError):
            raise Reject('Invalid request size.', 400)
        if n < 0 or n > MAX_BODY_BYTES:
            # The declared body is not read, so this connection cannot be reused.
            self.close_connection = True
            raise Reject('Request is too large.', 413)
        raw = self.rfile.read(n) if n else b'{}'
        self._body_read = len(raw)
        if not raw:
            raw = b'{}'
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            raise Reject('Request body must be UTF-8.', 400)
        if not json_readable(text):
            raise Reject('Request body is malformed.', 400)
        try:
            data = json.loads(text)
        except Exception:
            raise Reject('Invalid JSON request.', 400)
        if data is None:
            data = {}
        if not is_json(data):
            raise Reject('Request body must be a JSON object.', 400)
        return data

    def end_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'strict-origin-when-cross-origin')
        self.send_header('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=(), usb=()')
        self.send_header('Cross-Origin-Opener-Policy', 'same-origin')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'; media-src 'self'")
        if os.environ.get('AXIA_HSTS') == '1':
            self.send_header('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
        if getattr(self, '_session_cookie', None):
            self.send_header('Set-Cookie', self._session_cookie)
            self._session_cookie = None
        if getattr(self, '_new_csrf', None):
            self.send_header('X-CSRF-Token', self._new_csrf)
            self._new_csrf = None
        super().end_headers()

    # -- auth ---------------------------------------------------------------- #
    def session_token(self):
        raw = ''
        for part in self.headers.get('Cookie', '').split(';'):
            part = part.strip()
            if part.startswith('axia_session='):
                raw = part.split('=', 1)[1]
        return raw

    def auth(self):
        raw = self.session_token()
        if not raw or len(raw) > 200:
            return None
        db = acquire_db()
        row = db.execute(
            "SELECT u.*,s.csrf,s.expires_at FROM sessions s JOIN users u ON u.id=s.user_id "
            "WHERE s.token_hash=? AND s.expires_at>? AND u.active=1",
            (token_hash(raw), iso(now())),
        ).fetchone()
        return dict(row) if row else None

    def audit(self, user, action, entity, eid):
        db = acquire_db()
        db.execute('INSERT INTO audit_logs(actor_id,action,entity,entity_id,actor_role) VALUES(?,?,?,?,?)',
                   (user['id'] if user else None, action, entity, str(eid), (user or {}).get('role','')))

    def create_session(self, db, uid):
        raw = secrets.token_urlsafe(32)
        csrf = secrets.token_urlsafe(24)
        exp = iso(now() + timedelta(days=SESSION_DAYS))
        db.execute('INSERT INTO sessions(token_hash,user_id,csrf,expires_at) VALUES(?,?,?,?)',
                   (token_hash(raw), uid, csrf, exp))
        self._new_csrf = csrf
        secure = '; Secure' if os.environ.get('AXIA_COOKIE_SECURE') == '1' else ''
        self._session_cookie = ('axia_session=' + raw + '; HttpOnly; SameSite=Strict; Path=/; Max-Age='
                                + str(SESSION_DAYS * 86400) + secure)

    def check_csrf(self, user):
        if not user:
            return False
        supplied = self.headers.get('X-CSRF-Token', '')
        return bool(supplied and hmac.compare_digest(supplied, user['csrf']))

    # -- rate limiting ------------------------------------------------------- #
    def rate_key(self, bucket):
        """Choose what a limit is counted against.

        Identity-style buckets (sign-in, registration) are always per network
        address. Content buckets prefer the session, so several genuine visitors
        sharing one office NAT or mobile carrier address do not exhaust each
        other's allowance, while an anonymous flood is still bounded per address.
        """
        if bucket in PER_IP_BUCKETS:
            return 'ip:' + self.client_ip()
        token = self.session_token()
        if token and len(token) <= 200:
            return 'session:' + token_hash(token)[:32]
        return 'ip:' + self.client_ip()

    def rate(self, bucket, cost=1):
        limit = RATE_LIMITS.get(bucket, 60)
        allowed, retry, _ = RATE.hit(bucket, self.rate_key(bucket), limit, RATE_WINDOW, cost)
        if not allowed:
            self._send_json({'error': 'Too many requests. Please wait a moment and try again.'}, 429,
                            extra={'Retry-After': str(retry)})
        return allowed

    # -- header guard -------------------------------------------------------- #
    def parse_request(self):
        """Parse the request line and headers with size and time limits.

        Mirrors ``BaseHTTPRequestHandler.parse_request`` but caps the *total*
        header block, enforces a deadline across all header reads (slow-header
        / slowloris defence) and validates the Host header.
        """
        self.command = ''
        self.request_version = ''
        self.requestline = ''
        self.close_connection = True
        raw = getattr(self, 'raw_requestline', b'') or b''
        if not raw:
            return False
        if len(raw) > 8192:
            self.send_error(414, 'Request-URI or request line too long')
            return False
        self.requestline = raw.decode('iso-8859-1').rstrip('\r\n')
        words = self.requestline.split()
        if len(words) == 3:
            self.command, self.path, self.request_version = words
        elif len(words) == 2:
            self.command, self.path = words
            self.request_version = 'HTTP/0.9'
        else:
            self.send_error(400, 'Bad request syntax')
            return False
        if not self.command or not re.fullmatch(r'[A-Z]{3,10}', self.command):
            self.send_error(400, 'Bad request method')
            return False
        if not self.path.startswith('/'):
            self.send_error(400, 'Bad request target')
            return False
        deadline = getattr(self, '_started', time.time()) + HEADER_TIMEOUT
        block = []
        total = 0
        try:
            while True:
                if time.time() > deadline:
                    self.send_error(408, 'Request header timeout')
                    return False
                line = self.rfile.readline(8192)
                total += len(line)
                if total > MAX_HEADER_BYTES:
                    self.send_error(431, 'Request header fields too large')
                    return False
                if not line:
                    return False
                if line in (b'\r\n', b'\n'):
                    break
                if not line.endswith(b'\n'):
                    self.send_error(431, 'Request header line too long')
                    return False
                block.append(line)
            self.headers = http.client.parse_headers(io.BytesIO(b''.join(block)), _class=self.MessageClass)
        except (socket.timeout, TimeoutError):
            try:
                self.send_error(408, 'Request header timeout')
            except OSError:
                pass
            return False
        except Exception:
            return False
        host = self.headers.get('Host', '')
        if host and not re.fullmatch(r'[A-Za-z0-9.\-:\[\]]{1,255}', host):
            self.send_error(400, 'Bad Host header')
            return False
        conntype = self.headers.get('Connection', '').lower()
        # HTTP/1.1 keeps the connection open unless the client asks otherwise.
        # The previous rule was inverted: it only kept the connection alive when
        # the client *said* `Connection: keep-alive`, so a standards-compliant
        # client that simply omits the header - which is the normal case - got
        # a fresh TCP connection per request. That is the connection cost a
        # browser is entitled to avoid.
        if self.protocol_version >= 'HTTP/1.1':
            self.close_connection = conntype == 'close' or 'close' in conntype
        else:
            self.close_connection = 'keep-alive' not in conntype
        return True

    # -- dispatch ------------------------------------------------------------ #
    def do_GET(self):
        self._handle('GET')

    def do_HEAD(self):
        self._handle('HEAD')

    def do_POST(self):
        self._handle('POST')

    def do_PUT(self):
        self._handle('PUT')

    def do_DELETE(self):
        self._handle('DELETE')

    def do_PATCH(self):
        self._responded = True
        self._send_json({'error': 'Method not allowed'}, 405, extra={'Allow': 'GET, HEAD, POST, PUT, DELETE'})

    def do_OPTIONS(self):
        self._responded = True
        self._send_json({'error': 'Method not allowed'}, 405, extra={'Allow': 'GET, HEAD, POST, PUT, DELETE'})

    def do_TRACE(self):
        self._responded = True
        self._send_json({'error': 'Method not allowed'}, 405, extra={'Allow': 'GET, HEAD, POST, PUT, DELETE'})

    def _handle(self, method):
        # Monitoring must never be rate limited or shed: answer before any gate.
        try:
            path_only = urlparse(self.path).path
        except Exception:
            path_only = ''
        if path_only in UNMETERED_PATHS and method in ('GET', 'HEAD'):
            self._send_json({'status': 'ok', 'service': 'AXIASOFT'})
            return
        if not self._gate():
            self._release_gate()
            return
        try:
            path = urlparse(self.path).path
            if path.startswith('/api/'):
                if method in ('GET', 'HEAD'):
                    bucket = 'identity' if path == '/api/me' else 'api_read'
                else:
                    bucket = 'api_write'
                if not self.rate(bucket):
                    return
                if method in ('GET', 'HEAD'):
                    self.api_get(path, parse_qs(urlparse(self.path).query))
                else:
                    self.dispatch_write(method)
            elif method in ('GET', 'HEAD') and path in ('/blog/feed.xml', '/sitemap.xml'):
                self.serve_feed(path)
            elif method in ('GET', 'HEAD') and (path == '/blog' or path.startswith('/blog/')
                                                or path == '/en/blog' or path.startswith('/en/blog/')):
                # Articles are rendered on the server so a crawler receives the
                # full text, a real title and structured data in the first
                # response, without running JavaScript. /en/blog/ is the same
                # content in the English interface.
                self.serve_blog(path)
            elif method in ('GET', 'HEAD'):
                self.serve_static(path)
            else:
                self._responded = True
                self._send_json({'error': 'Method not allowed'}, 405, extra={'Allow': 'GET'})
        except Reject as exc:
            self._responded = True
            if exc.status >= 400 and exc.status != 405:
                self.close_connection = True
            self._send_json({'error': str(exc)}, exc.status, extra={'Connection': 'close'} if self.close_connection else None)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            if not self._responded:
                print('API error:', repr(exc))
                self._responded = True
                self._send_json({'error': 'Request could not be completed'}, 500)
        finally:
            self._release_gate()
            close_request_connections()

    def dispatch_write(self, method):
        path = urlparse(self.path).path
        if path == '/api/admin/uploads' and method == 'POST':
            return self.handle_upload()
        d = self.body()
        self.api_write(path, method, d)

    def raw_body(self, limit):
        """Read a binary request body, enforcing this route's own ceiling.

        The JSON gate uses a much smaller limit; an uploaded image is the one
        request in the API that is legitimately measured in megabytes, so it is
        read here with its own bound instead of raising the ceiling for
        everything.
        """
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
        except (TypeError, ValueError):
            raise Reject('Invalid request size.', 400)
        if n <= 0:
            raise Reject('No image was received.', 400)
        if n > limit:
            self.close_connection = True
            raise Reject('The image is larger than 5 MB.', 413)
        data = self.rfile.read(n)
        self._body_read = len(data)
        return data

    # -- static files -------------------------------------------------------- #
    def serve_feed(self, path):
        """sitemap.xml and the RSS feed, built from the published articles."""
        try:
            db = acquire_db()
        except Exception:
            return self._not_found()
        origin = (os.environ.get('AXIA_ORIGIN') or 'https://axiasoft.example').rstrip('/')
        base = (os.environ.get('AXIA_BASE_PATH') or '/').rstrip('/')
        rows = db.execute("SELECT * FROM articles WHERE status='published' "
                          "ORDER BY COALESCE(published_at, created_at) DESC, id DESC").fetchall()
        items = [blog.article_out(r) for r in rows]
        if path == '/sitemap.xml':
            payload, ctype = blog.render_sitemap(origin, base, items), 'application/xml; charset=utf-8'
        else:
            payload, ctype = blog.render_rss(origin, base, items), 'application/rss+xml; charset=utf-8'
        data = payload.encode('utf-8')
        self._responded = True
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'public, max-age=600')
        self.end_headers()
        self._write_all(data)

    def serve_blog(self, path):
        """Render /blog/ and /blog/<slug> with server-side HTML and SEO tags.

        The /en/blog/ prefix serves the identical articles with the English
        interface, and each page names the other as its hreflang alternate.
        """
        try:
            db = acquire_db()
        except Exception:
            return self.serve_static('/index.html')
        lang = 'en' if path.startswith('/en/') else 'fa'
        path = path[3:] if lang == 'en' else path
        trail = path[len('/blog'):].strip('/')
        site = database.get_settings(db)
        origin = (os.environ.get('AXIA_ORIGIN') or 'https://axiasoft.example').rstrip('/')
        base = (os.environ.get('AXIA_BASE_PATH') or '/').rstrip('/')

        if not trail:
            rows = db.execute("SELECT * FROM articles WHERE status='published' "
                              "ORDER BY COALESCE(published_at, created_at) DESC, id DESC").fetchall()
            # Every row is put into the page's language - Persian articles
            # become English on /en/blog/, and English articles become Persian
            # on /blog/. Before round 60 only the first direction existed, so
            # an English post on the Persian site was listed in English.
            items = []
            for r in rows:
                item = blog.localised(r, db, target=lang)
                item.pop('body', None)
                items.append(item)
            body = blog.render_index(items, site, lang=lang, base=base)
            fa_url, en_url = f'{origin}{base}/blog/', f'{origin}{base}/en/blog/'
            head = blog.head_tags(
                title='AXIASOFT Blog — notes on engineering and product design' if lang == 'en'
                      else 'وبلاگ AXIASOFT — یادداشت‌های مهندسی و طراحی محصول',
                description='Articles from Axiasoft on building websites, mobile applications, custom software and digital products.' if lang == 'en'
                            else 'مقاله‌های آکسیا سافت درباره طراحی وب‌سایت، اپلیکیشن موبایل، نرم‌افزار سفارشی و ساختن محصول دیجیتال.',
                canonical=en_url if lang == 'en' else fa_url,
                origin=origin, base=base, kind='blog', items=items, lang=lang,
                alt_url=fa_url if lang == 'en' else en_url)
            return self._send_html(body, head, lang=lang, base=base,
                                   default_theme=site.get('default_theme') or '')
        slug = unquote(trail)[:blog.MAX_SLUG]
        row = db.execute("SELECT * FROM articles WHERE slug=? AND status='published'", (slug,)).fetchone()
        if not row:
            # This used to serve 404.html through serve_static(), which sends it
            # as a normal 200 — so a slug that does not exist, or a draft that
            # was never published, answered "OK" with a page saying otherwise.
            # A search engine indexes that; a visitor's browser caches it; and
            # the 404 page was the one page that never actually returned 404.
            return self._not_found()
        article = blog.article_page(row, db, lang=lang)
        # The other posts, in the same language as this page, for the foot of
        # the article. Same published set, minus this one, newest first.
        siblings = db.execute(
            "SELECT * FROM articles WHERE status='published' AND id<>? "
            "ORDER BY COALESCE(published_at, created_at) DESC, id DESC LIMIT 6",
            (row['id'],)).fetchall()
        related = []
        for sibling in siblings:
            item = blog.localised(sibling, db, target=lang)
            item.pop('body', None)
            related.append(item)
        fa_url = f'{origin}{base}/blog/{article["slug"]}/'
        en_url = f'{origin}{base}/en/blog/{article["slug"]}/'
        head = blog.head_tags(
            title=f"{article['title']} — AXIASOFT",
            description=article['summary'] or blog.plain_text(article['body'], 160),
            canonical=en_url if lang == 'en' else fa_url,
            origin=origin, base=base, kind='article', article=article, lang=lang,
            alt_url=fa_url if lang == 'en' else en_url)
        body = blog.render_article(article, site, lang=lang, base=base,
                                   related=related,
                                   article_url=en_url if lang == 'en' else fa_url)
        self._send_html(body, head, lang=lang, base=base, slug=article['slug'],
                        cache='public, max-age=300',
                        default_theme=site.get('default_theme') or '')

    def _send_html(self, body, head, cache='no-cache', lang='fa', base='', slug='',
                   default_theme=''):
        # `default_theme` is the administrator's setting, passed through so the
        # article pages open on the same theme as the storefront. Absent, the
        # blog falls back to the visitor's saved choice and then the system.
        payload = blog.shell(head=head, body=body, lang=lang, base=base,
                             slug=slug, default_theme=default_theme).encode('utf-8')
        # A rendered page gets a validator too. The render already happened by
        # the time we know the bytes, so this cannot save the SQL, but it does
        # save the transfer: a returning reader re-validates and gets 304.
        # The ETag is over the final bytes, so any change to the article, the
        # settings or the shell changes it.
        etag = '"%s"' % hashlib.blake2b(payload, digest_size=12).hexdigest()
        not_modified = etag_matches(self.headers.get('If-None-Match'), etag)
        self._responded = True
        if not_modified and self.command in ('GET', 'HEAD'):
            self.send_response(304)
            self.send_header('ETag', etag)
            self.send_header('Cache-Control', cache)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.send_header('ETag', etag)
        self.send_header('Cache-Control', cache)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self._write_all(payload)

    @staticmethod
    def _static_cache_control(path, suffix):
        """How long a static file may be reused without asking.

        Fonts and brand marks never change under the same name, so they are
        immutable for a week. Images and other binary assets get a day. Text -
        the HTML, the CSS that styles it and the JavaScript that runs it - is
        revalidated every time, which is free now that it carries an ETag.
        """
        if path in IMMUTABLE_DIRS or path.startswith(IMMUTABLE_DIRS):
            return 'public, max-age=604800'
        if suffix in BIG_ASSET_TYPES:
            return 'public, max-age=86400'
        return 'no-cache'

    def serve_static(self, path):
        if not SAFE_PATH_RE.match(path) or '..' in path or '\\' in path or '\x00' in path:
            return self._not_found()
        decoded = unquote(path)
        if decoded != path and not SAFE_PATH_RE.match(decoded):
            return self._not_found()
        if path.endswith('/'):
            path += 'index.html'
        if path.startswith('/.') or '/.' in path:
            return self._not_found()
        target = (PUBLIC / path.lstrip('/')).resolve()
        try:
            target.relative_to(PUBLIC.resolve())
        except ValueError:
            return self._not_found()
        if not target.is_file():
            return self._not_found()
        if not self.rate('static'):
            return
        suffix = target.suffix.lower()
        ctype = STATIC_TYPES.get(suffix, 'application/octet-stream')
        try:
            stat = target.stat()
            etag = file_etag(stat)
            # Conditional GET. The site is served with `no-cache` so a rebuilt
            # file is picked up immediately - correct, but until now it meant
            # every visit re-downloaded every asset in full: 134KB on the home
            # page, 37KB of it a dictionary. With a validator the same visit
            # costs one 304 per file and no body at all. `no-cache` is kept:
            # it says "revalidate", which is exactly what now happens.
            not_modified = etag_matches(self.headers.get('If-None-Match'), etag)
            # Cheap case first: a 304 never needs the file, never needs gzip,
            # and never touches the compression cache.
            if not_modified and self.command in ('GET', 'HEAD'):
                self._responded = True
                self.send_response(304)
                self.send_header('ETag', etag)
                self.send_header('Cache-Control', self._static_cache_control(path, suffix))
                self.send_header('Vary', 'Accept-Encoding')
                self.end_headers()
                return
            payload, encoding = compressed_static(target, ctype,
                                                  self.headers.get('Accept-Encoding') or '')
            self._responded = True
            self.send_response(200)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(payload)))
            self.send_header('ETag', etag)
            if encoding:
                self.send_header('Content-Encoding', encoding)
                # A cache must not hand a gzipped body to a client that did not
                # ask for one, so the choice is part of the cache key.
                self.send_header('Vary', 'Accept-Encoding')
            if suffix == '.svg':
                # An SVG is a document, not just pixels: opened directly it can
                # carry script. An operator can upload one as a brand mark, so
                # it is served with a sandbox that permits rendering and nothing
                # else. The sniffing guard in uploads.py rejects the obvious
                # cases; this is the belt to that pair of braces.
                self.send_header('Content-Security-Policy',
                                 "default-src 'none'; style-src 'unsafe-inline'; img-src data:")
                self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', self._static_cache_control(path, suffix))
            self.end_headers()
            self._write_all(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except OSError:
            self._not_found()

    def _not_found(self):
        self._responded = True
        page = PUBLIC / '404.html'
        if page.is_file():
            raw = page.read_bytes()
            self.send_response(404)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self._write_all(raw)
        else:
            self._send_json({'error': 'Not found'}, 404)

    def list_directory(self, path):
        # Directory listings are never served.
        self._responded = True
        self.send_error(404)
        return None

    # ------------------------------------------------------------------ #
    # Read routes                                                         #
    # ------------------------------------------------------------------ #
    def api_get(self, p, q):
        db = acquire_db()
        user = self.auth()

        if p == '/api/xiona/vocabulary':
            # The assistant's Persian/English dictionary, for the browser.
            #
            # loadVocabulary() fetches '/data/vocabulary.js', which is where the
            # static build puts it. The server serves public/ and nothing else -
            # and must, because data/ also holds axiasoft.sqlite3 - so that path
            # was a 404 on every server install. Without the dictionary the
            # engine cannot cross languages: 'محصولات چیه؟' reads as a word the
            # site never publishes and gets refused, even though the catalog is
            # indexed a request away. The visitor sees "the AI does not answer".
            #
            # Served as JSON here, and as a static file there, so the same
            # browser code works on both builds.
            self._send_json({'pairs': agent.site_pairs() or []}); return

        if p == '/api/xiona/knowledge':
            # The page copy the assistant indexes, for the browser engine.
            #
            # The static build ships this in data/products.js. The server build
            # deliberately ships no snapshot (round 26: the server catalog must
            # stay empty), so window.AXIA_STATIC is undefined in the browser and
            # learnSite() was handed nothing but the footer. A visitor who opened
            # the panel on a fresh install got a two-chunk index and was told
            # "This site does not publish anything about that" for every
            # question - including AURION, which the same engine answers
            # correctly on the server. This is public, read-only page copy: the
            # same text the visitor can read on every page of this site.
            self._send_json({'pages': agent.site_pages(),
                             'pairs': agent.site_pairs()}); return

        if p == '/api/products':
            cat = clean((q.get('category') or [''])[0], 40)
            # Featured products lead the catalog; the administrator's explicit
            # position decides the rest, then id keeps output deterministic.
            order = 'ORDER BY featured DESC, position, id'
            if cat:
                rows = db.execute(f'SELECT * FROM products WHERE published=1 AND category=? {order}', (cat,)).fetchall()
            else:
                rows = db.execute(f'SELECT * FROM products WHERE published=1 {order}').fetchall()
            self._send_json([product_out(r) for r in rows]); return

        if p == '/api/site':
            # Public, read-only storefront settings: announcement, hero copy,
            # contact details and which sections are visible.
            self._send_json({'settings': database.get_settings(db)}); return

        if p.startswith('/api/products/'):
            slug = unquote(p.rsplit('/', 1)[-1])[:100]
            if not SLUG_RE.fullmatch(slug):
                self._send_json({'error': 'Product not found'}, 404); return
            r = db.execute('SELECT * FROM products WHERE slug=? AND published=1', (slug,)).fetchone()
            if r:
                self._send_json(product_out(r))
            else:
                self._send_json({'error': 'Product not found'}, 404)
            return

        if p == '/api/articles':
            # Public blog feed: published posts only, newest first.
            rows = db.execute("SELECT * FROM articles WHERE status='published' "
                              "ORDER BY COALESCE(published_at, created_at) DESC, id DESC").fetchall()
            self._send_json({'articles': [blog.article_out(r) for r in rows]}); return

        if p.startswith('/api/articles/'):
            slug = unquote(p.rsplit('/', 1)[-1])[:blog.MAX_SLUG]
            row = db.execute("SELECT * FROM articles WHERE slug=? AND status='published'", (slug,)).fetchone()
            if not row:
                self._send_json({'error': 'Article not found'}, 404); return
            item = blog.article_out(row, full=True)
            # The SPA reader supplies its current language. Reuse the same
            # cached/provider-backed translation as the server-rendered page.
            lang = (q.get('lang') or [''])[0].lower()
            if lang in ('fa', 'en'):
                item = blog.localised(item, db, target=lang)
            self._send_json(item); return

        if p == '/api/agent/history':
            # Reads are separate from writes here, as everywhere else in this
            # file: api_get never takes a mutation, and api_write never serves a
            # read. Signed out is 401, which the browser reads as "keep it in
            # this tab" rather than as an error.
            if not user:
                self._send_json({'error': 'Please sign in first'}, 401); return
            row = db.execute('SELECT data FROM agent_history WHERE user_id=?',
                             (user['id'],)).fetchone()
            try:
                history = json.loads(row['data']) if row else []
            except (TypeError, json.JSONDecodeError):
                history = []
            self._send_json({'history': history if isinstance(history, list) else []}); return

        if p == '/api/me':
            self._send_json({'user': public_user(user) if user else None, 'csrf': user['csrf'] if user else None}); return

        if p == '/api/orders':
            if not user:
                self._send_json({'error': 'Please sign in first'}, 401); return
            if user['role'] == 'admin' and not roles.can_user(user, 'sales'):
                self._send_json({'error': 'Your role does not include this area.', 'permission': 'sales'}, 403); return
            if user['role'] == 'admin':
                rows = db.execute('SELECT o.*,p.title product_title FROM orders o JOIN products p ON p.id=o.product_id ORDER BY o.created_at DESC LIMIT 500').fetchall()
            else:
                rows = db.execute('SELECT o.*,p.title product_title FROM orders o JOIN products p ON p.id=o.product_id WHERE o.user_id=? ORDER BY o.created_at DESC', (user['id'],)).fetchall()
            self._send_json([dict(x) for x in rows]); return

        if p == '/api/support':
            if not user:
                self._send_json({'error': 'Please sign in first'}, 401); return
            if user['role'] == 'admin' and not roles.can_user(user, 'support'):
                self._send_json({'error': 'Your role does not include this area.', 'permission': 'support'}, 403); return
            if user['role'] == 'admin':
                rows = db.execute('SELECT * FROM tickets ORDER BY created_at DESC LIMIT 500').fetchall()
            else:
                rows = db.execute('SELECT * FROM tickets WHERE user_id=? ORDER BY created_at DESC', (user['id'],)).fetchall()
            tickets = []
            for r in rows:
                item = dict(r)
                item['messages'] = [dict(m) for m in db.execute(
                    'SELECT tm.id,tm.message,tm.created_at,tm.sender_id,u.name sender,u.role sender_role '
                    'FROM ticket_messages tm LEFT JOIN users u ON u.id=tm.sender_id '
                    'WHERE tm.ticket_id=? ORDER BY tm.created_at', (r['id'],))]
                # Who wrote it. The console speaks as the studio; a message from
                # any administrator is "from the team" to the visitor, and only
                # then is it something they have not seen yet.
                for m in item['messages']:
                    m['from_team'] = m.get('sender_role') == 'admin' or m.get('sender_id') is None
                # Two unread counts, because the two sides need different
                # answers. The visitor asks "has the team replied?"; the console
                # asks "has the customer said anything new?".
                keys = r.keys()
                customer_read = r['customer_read_at'] if 'customer_read_at' in keys else None
                admin_read = r['admin_read_at'] if 'admin_read_at' in keys else None
                item['unread'] = sum(
                    1 for m in item['messages']
                    if m['from_team'] and (not customer_read or (m.get('created_at') or '') > customer_read))
                item['unread_for_team'] = sum(
                    1 for m in item['messages']
                    if not m['from_team'] and (not admin_read or (m.get('created_at') or '') > admin_read))
                tickets.append(item)
            self._send_json(tickets); return

        if p == '/api/refunds':
            if not user:
                self._send_json({'error': 'Please sign in first'}, 401); return
            if user['role'] == 'admin' and not roles.can_user(user, 'sales'):
                self._send_json({'error': 'Your role does not include this area.', 'permission': 'sales'}, 403); return
            if user['role'] == 'admin':
                rows = db.execute('SELECT r.*,o.number order_number FROM refunds r JOIN orders o ON o.id=r.order_id ORDER BY r.created_at DESC LIMIT 500').fetchall()
            else:
                rows = db.execute('SELECT r.*,o.number order_number FROM refunds r JOIN orders o ON o.id=r.order_id WHERE r.user_id=? ORDER BY r.created_at DESC', (user['id'],)).fetchall()
            self._send_json([dict(r) for r in rows]); return

        if p.startswith('/api/admin/'):
            if not user or user['role'] != 'admin':
                self._send_json({'error': 'Administrator access required'}, 403); return
            # Every admin route belongs to one permission group, and a role is
            # the set of groups it holds. Checked here, once, rather than in
            # each branch - a branch that forgets its check is the classic way
            # a new console tab ships open to every administrator.
            need = ADMIN_ROUTE_PERMISSION(p)
            overview_access = p == '/api/admin/overview' and any(roles.can_user(user, group) for group in ('activity', 'sales', 'catalog'))
            if not overview_access and not roles.can_user(user, need):
                self._send_json({'error': 'Your role does not include this area.',
                                 'permission': need}, 403); return

            if p == '/api/admin/agent':
                self._send_json(agent.status()); return

            if p == '/api/admin/articles':
                rows = db.execute('SELECT * FROM articles ORDER BY updated_at DESC, id DESC').fetchall()
                # `translations` rides along with every row so the list can mark
                # an article whose English page has gone stale without a second
                # request per article. It is one indexed lookup per row.
                out = []
                for r in rows:
                    item = blog.article_out(r)
                    item['translations'] = blog.translation_state(r, db)
                    out.append(item)
                self._send_json({'articles': out}); return

            if p.startswith('/api/admin/articles/'):
                try:
                    aid = int(p.rsplit('/', 1)[-1])
                except ValueError:
                    self._send_json({'error': 'Article not found'}, 404); return
                row = db.execute('SELECT * FROM articles WHERE id=?', (aid,)).fetchone()
                if not row:
                    self._send_json({'error': 'Article not found'}, 404); return
                item = blog.article_out(row, full=True)
                item['translations'] = blog.translation_state(row, db)
                self._send_json(item); return

            if p == '/api/admin/admins':
                # Reached only by a role holding 'admins', which is the owner. The
                # gate above this block already answered 403 for everyone else.
                rows = db.execute("SELECT * FROM users "
                                  "WHERE role='admin' ORDER BY id").fetchall()
                out = []
                for row in rows:
                    role = roles.role_of(dict(row))
                    out.append({'id': row['id'], 'name': row['name'], 'email': row['email'],
                                'admin_role': role, 'admin_role_label': roles.ROLE_LABELS.get(role, 'Unknown role'),
                                'admin_roles': roles.assigned_roles(dict(row)),
                                'extra_permissions': roles.extra_permissions(dict(row)),
                                'permissions': roles.permissions_of(dict(row)),
                                'active': row['active'], 'created_at': row['created_at'],
                                'is_owner': role == 'owner', 'is_me': row['id'] == user['id']})
                self._send_json({'admins': out,
                                 'roles': [{'id': r, 'label': roles.ROLE_LABELS[r],
                                            'summary': roles.ROLE_SUMMARIES[r],
                                            'grants': roles.ROLE_GRANTS_TEXT[r],
                                            'permissions': sorted(roles.GRANTS[r])}
                                           for r in roles.ADMIN_ROLES],
                                 'is_owner': roles.role_of(user) == 'owner',
                                 'available_permissions': [p for p in roles.PERMISSIONS if p != 'admins']}); return

            if p == '/api/admin/overview':
                counts = overview_counts(db)
                orders = db.execute('SELECT o.*,p.title product_title FROM orders o JOIN products p ON p.id=o.product_id ORDER BY o.created_at DESC LIMIT 500').fetchall() if roles.can_user(user, 'sales') else []
                products = db.execute('SELECT * FROM products ORDER BY featured DESC, position, id').fetchall() if roles.can_user(user, 'catalog') else []
                tickets = db.execute('SELECT * FROM tickets ORDER BY created_at DESC LIMIT 8').fetchall() if roles.can_user(user, 'support') else []
                self._send_json({'counts': counts, 'orders': [dict(x) for x in orders],
                                 'products': [product_out(x) for x in products],
                                 'tickets': [dict(x) for x in tickets],
                                 'settings': database.get_settings(db) if roles.can_user(user, 'content') else None,
                                 'demo': False}); return

            if p == '/api/admin/settings':
                self._send_json({'settings': database.get_settings(db)}); return

            if p == '/api/admin/database':
                # Round 62. Read-only on purpose: see server/db_console.py for
                # why switching a live engine is a restart, not a form post.
                status = db_console.status(database)
                target = clean((q.get('to') or [''])[0], 20)
                if target:
                    status['switch'] = db_console.switch_instructions(target, database.DB_ENGINE)
                self._send_json(status); return

            if p == '/api/admin/customers':
                term = clean((q.get('q') or [''])[0], 120)
                like = '%' + term.replace('%', r'\%').replace('_', r'\_') + '%'
                rows = db.execute(
                    "SELECT u.id,u.name,u.email,u.phone,u.role,u.active,u.created_at,"
                    "(SELECT count(*) FROM orders o WHERE o.user_id=u.id) order_count,"
                    "(SELECT count(*) FROM tickets t WHERE t.user_id=u.id) ticket_count "
                    "FROM users u WHERE u.role='customer' AND (?='' OR u.name LIKE ? ESCAPE '\\' OR u.email LIKE ? ESCAPE '\\' OR u.phone LIKE ? ESCAPE '\\') "
                    "ORDER BY u.created_at DESC LIMIT 500", (term, like, like, like)).fetchall()
                self._send_json({'customers': [dict(x) for x in rows], 'total': len(rows)}); return

            if p == '/api/admin/customers/detail':
                # Everything the console needs to show one customer in full.
                # Assembled in one request rather than five: the page is a
                # profile, and five round trips meant five chances to show a
                # half-loaded record.
                try:
                    cid = int((q.get('id') or ['0'])[0])
                except (TypeError, ValueError):
                    cid = 0
                row = db.execute("SELECT * FROM users WHERE id=? AND role='customer'", (cid,)).fetchone()
                if not row:
                    self._send_json({'error': 'No such customer'}, 404); return
                profile = dict(row)
                # Never hand the credential material to the browser, even to an
                # administrator: there is no screen that shows it, and a hash in
                # a JSON response is a hash in a log.
                for secret in ('password_hash', 'token', 'reset_token'):
                    profile.pop(secret, None)
                orders = [dict(x) for x in db.execute(
                    'SELECT o.*,p.title product_title FROM orders o '
                    'LEFT JOIN products p ON p.id=o.product_id '
                    'WHERE o.user_id=? ORDER BY o.created_at DESC LIMIT 200', (cid,))] if roles.can_user(user, 'sales') else []
                refunds = [dict(x) for x in db.execute(
                    'SELECT r.*,o.number order_number FROM refunds r '
                    'LEFT JOIN orders o ON o.id=r.order_id '
                    'WHERE r.user_id=? ORDER BY r.created_at DESC LIMIT 200', (cid,))] if roles.can_user(user, 'sales') else []
                tickets = []
                ticket_rows = db.execute('SELECT * FROM tickets WHERE user_id=? ORDER BY created_at DESC LIMIT 200', (cid,)) if roles.can_user(user, 'support') else []
                for t in ticket_rows:
                    item = dict(t)
                    item['messages'] = [dict(m) for m in db.execute(
                        'SELECT tm.id,tm.message,tm.created_at,tm.sender_id,u.name sender,u.role sender_role '
                        'FROM ticket_messages tm LEFT JOIN users u ON u.id=tm.sender_id '
                        'WHERE tm.ticket_id=? ORDER BY tm.created_at', (t['id'],))]
                    for m in item['messages']:
                        m['from_team'] = m.get('sender_role') == 'admin' or m.get('sender_id') is None
                    tickets.append(item)
                events = [dict(x) for x in db.execute(
                    'SELECT a.id,a.action,a.entity,a.entity_id,a.created_at,u.name actor_name '
                    'FROM audit_logs a LEFT JOIN users u ON u.id=a.actor_id '
                    'WHERE a.actor_id=? OR (a.entity=? AND a.entity_id=?) '
                    'ORDER BY a.created_at DESC,a.id DESC LIMIT 100',
                    (cid, 'user', str(cid)))] if roles.can_user(user, 'activity') else []
                self._send_json({'customer': profile, 'orders': orders, 'refunds': refunds,
                                 'tickets': tickets, 'events': events}); return

            if p == '/api/admin/audit':
                try:
                    limit = max(1, min(int((q.get('limit') or ['100'])[0]), 5000))
                except (TypeError, ValueError):
                    limit = 100
                where, params = [], []
                if (q.get('admins') or [''])[0] == '1':
                    where.append("(a.actor_role='admin' OR (a.actor_role='' AND u.role='admin'))")
                for key, op, suffix in (('from', '>=', ' 00:00:00'), ('to', '<=', ' 23:59:59')):
                    value = (q.get(key) or [''])[0]
                    if value:
                        try:
                            datetime.strptime(value, '%Y-%m-%d')
                        except ValueError:
                            self._send_json({'error': 'Invalid date'}, 400); return
                        where.append('a.created_at' + op + '?'); params.append(value + suffix)
                actor = (q.get('actor') or [''])[0]
                if actor:
                    if not actor.isdigit():
                        self._send_json({'error': 'Invalid administrator'}, 400); return
                    where.append('a.actor_id=?'); params.append(int(actor))
                sql = ('SELECT a.id,a.actor_id,a.action,a.entity,a.entity_id,a.created_at,u.name actor_name,u.email actor_email '
                       'FROM audit_logs a LEFT JOIN users u ON u.id=a.actor_id ')
                if where: sql += 'WHERE ' + ' AND '.join(where) + ' '
                sql += 'ORDER BY a.created_at DESC,a.id DESC LIMIT ?'
                rows = [dict(x) for x in db.execute(sql, (*params, limit)).fetchall()]
                if (q.get('format') or [''])[0] == 'xlsx':
                    raw = audit_export.workbook(rows)
                    self._responded = True
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
                    self.send_header('Content-Disposition', 'attachment; filename="axia-admin-activity.xlsx"')
                    self.send_header('Content-Length', str(len(raw)))
                    self.send_header('Cache-Control', 'no-store')
                    self.end_headers()
                    if self.command != 'HEAD': self._write_all(raw)
                    return
                self._send_json(rows); return

            m = re.fullmatch(r'/api/admin/orders/(\d+)/history', p)
            if m:
                rows = db.execute(
                    'SELECT h.id,h.status,h.note,h.created_at,u.name actor_name FROM order_history h '
                    'LEFT JOIN users u ON u.id=h.actor_id WHERE h.order_id=? ORDER BY h.created_at,h.id',
                    (int(m.group(1)),)).fetchall()
                self._send_json([dict(x) for x in rows]); return

        self._send_json({'error': 'Not found'}, 404)

    # ------------------------------------------------------------------ #
    # Write routes                                                        #
    # ------------------------------------------------------------------ #
    def handle_upload(self):
        """POST /api/admin/uploads — store one product cover.

        Authentication and CSRF are checked here rather than by api_write,
        because this route reads a binary body instead of JSON.
        """
        user = self.auth()
        if not user or user['role'] != 'admin':
            self._send_json({'error': 'Administrator sign-in required.'}, 403); return
        if not self.check_csrf(user):
            self._send_json({'error': 'Your session expired. Sign in again.'}, 403); return
        if not roles.can_user(user, 'catalog'):
            self._send_json({'error': 'Your role does not include this area.', 'permission': 'catalog'}, 403); return
        if not self.rate('api_write'):
            return

        ctype = (self.headers.get('Content-Type') or '').split(';')[0].strip().lower()
        try:
            if ctype == 'multipart/form-data':
                boundary = None
                for part in (self.headers.get('Content-Type') or '').split(';'):
                    if part.strip().startswith('boundary='):
                        boundary = part.split('=', 1)[1].strip().strip('"')
                if not boundary:
                    self._send_json({'error': 'Malformed upload.'}, 400); return
                body = self.raw_body(uploads.MAX_BYTES + 64 * 1024)
                data = self.multipart_file(body, boundary.encode()[:70])
                if data is None:
                    self._send_json({'error': 'No image was received.'}, 400); return
            elif ctype in ('image/png', 'image/jpeg', 'image/gif', 'image/webp',
                           'image/svg+xml'):
                # A plain binary body: the admin sends the file directly.
                data = self.raw_body(uploads.MAX_BYTES)
            else:
                self._send_json({'error': 'Send the image as a file upload.'}, 415); return
            # X-Upload-Raw asks for the bytes back untouched — that is how a
            # brand logo keeps its transparency and an SVG stays vector.
            raw = (self.headers.get('X-Upload-Raw') or '').strip() == '1'
            url = uploads.store(data, raw=raw)
        except uploads.UploadError as exc:
            self._send_json({'error': str(exc)}, 400); return
        except Reject as exc:
            self._send_json({'error': str(exc)}, exc.status); return
        except Exception:
            self._send_json({'error': 'The image could not be stored.'}, 500); return

        self.audit(user, 'upload', 'product-cover', url)
        self._send_json({'url': url, 'size': len(data)}, 201); return

    @staticmethod
    def multipart_file(body, boundary):
        """The first file part of a multipart body, or None.

        A small, deliberately literal parser: it looks only for the first file
        part and hands its bytes to the image sniffer, which is what actually
        decides whether the content is an image.
        """
        delimiter = b'--' + boundary
        start = body.find(delimiter)
        if start < 0:
            return None
        position = start
        while True:
            position = body.find(delimiter, position)
            if position < 0:
                return None
            position += len(delimiter)
            if body[position:position + 2] == b'--':
                return None
            position += 2 if body[position:position + 2] == b'\r\n' else 0
            header_end = body.find(b'\r\n\r\n', position)
            if header_end < 0:
                return None
            headers = body[position:header_end].decode('utf-8', 'replace').lower()
            content_start = header_end + 4
            next_delimiter = body.find(b'\r\n' + delimiter, content_start)
            if next_delimiter < 0:
                return None
            if 'filename=' in headers or 'content-type: image/' in headers:
                return body[content_start:next_delimiter]
            position = next_delimiter

    # ------------------------------------------------------------------ #
    def api_write(self, p, method, d):
        db = acquire_db()
        user = self.auth()

        if p == '/api/register':
            if method != 'POST':
                self._send_json({'error': 'Method not allowed'}, 405); return
            if not self.rate('register'):
                return
            name = clean(d.get('name'), 120)
            email = clean(d.get('email'), 254).lower()
            phone = clean(d.get('phone'), 40)
            pw = d.get('password')
            pw = pw if isinstance(pw, str) else ''
            if len(name) < 2 or not EMAIL_RE.fullmatch(email) or len(pw) < 12 or len(pw) > 256:
                self._send_json({'error': 'Enter your name, a valid email, and a password of at least 12 characters.'}, 400); return
            exists = db.execute('SELECT 1 FROM users WHERE email=?', (email,)).fetchone()
            if exists:
                self._send_json({'error': 'An account with that email may already exist.'}, 409); return
            ph = hash_password(pw)
            try:
                db.execute('BEGIN IMMEDIATE')
                cur = db.execute('INSERT INTO users(name,email,phone,password_hash) VALUES(?,?,?,?)', (name, email, phone, ph))
                uid = cur.lastrowid
                db.execute('COMMIT')
            except sqlite3.IntegrityError:
                self._rollback(db)
                self._send_json({'error': 'An account with that email may already exist.'}, 409); return
            except sqlite3.OperationalError:
                self._rollback(db)
                self._send_json({'error': 'The service is briefly busy. Please try again.'}, 503); return
            except Exception:
                self._rollback(db)
                raise
            self.create_session(db, uid)
            self.audit({'id': uid}, 'register', 'user', uid)
            self._send_json({'user': public_user(db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone())}, 201); return

        if p == '/api/contact':
            # The public contact form. No account is needed: someone who is
            # still deciding whether to write should not have to register
            # first. The row lands in the same tickets table the console
            # already reads, with user_id left empty, so an operator answers
            # it from the support queue like any other message.
            if method != 'POST':
                self._send_json({'error': 'Method not allowed'}, 405); return
            if not self.rate('contact'):
                return
            name = clean(d.get('name'), 120)
            email = clean(d.get('email'), 200).lower()
            message = clean(d.get('message'), 3000)
            if len(name) < 2:
                self._send_json({'error': 'Please add your name so we know who we are answering.'}, 400); return
            if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
                self._send_json({'error': 'That email address does not look complete. Please check it.'}, 400); return
            if len(message) < 20:
                self._send_json({'error': 'Please describe the project in at least 20 characters.'}, 400); return
            refno = ref('AXC')
            # The connection is autocommit (db.connect sets isolation_level=None),
            # so a bare COMMIT here raised "cannot commit - no transaction is
            # active" *after* the INSERT had already been committed on its own.
            # The row was stored, the handler answered 500, and a visitor who
            # retried left a duplicate for the operator to reconcile. The
            # transaction is stated explicitly now, so the stored row and the
            # reply cannot disagree - and a genuine write failure rolls back
            # instead of half-succeeding.
            try:
                db.execute('BEGIN IMMEDIATE')
                db.execute('INSERT INTO tickets(ref,user_id,email,subject,message) VALUES(?,?,?,?,?)',
                           (refno, None, email, f'Contact form — {name}'[:140], message))
                db.execute('COMMIT')
            except sqlite3.OperationalError:
                # Busy or locked: retrying a message that was not stored is
                # safe, so say so plainly rather than reporting a failure that
                # may have landed.
                self._rollback(db)
                self._send_json({'error': 'The service is briefly busy. Please try again.'}, 503); return
            except Exception:
                self._rollback(db)
                raise
            self._send_json({'ref': refno,
                             'message': 'Thank you. Your message is with us; we reply within two working days.'}, 201); return

        if p == '/api/login':
            if method != 'POST':
                self._send_json({'error': 'Method not allowed'}, 405); return
            if not self.rate('auth'):
                return
            email = clean(d.get('email'), 254).lower()
            pw = d.get('password')
            pw = pw if isinstance(pw, str) else ''
            locked, retry = LOGIN_LOCKOUT.is_locked(email)
            if locked:
                self._send_json({'error': 'Too many failed sign-in attempts. Please try again later.'}, 429,
                                {'Retry-After': str(retry)})
                return
            row = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
            if not row or not verify_password(pw, row['password_hash']) or not row['active']:
                LOGIN_LOCKOUT.register_failure(email)
                self._send_json({'error': 'Email or password is incorrect.'}, 401); return
            LOGIN_LOCKOUT.clear(email)
            self.create_session(db, row['id'])
            self.audit(dict(row), 'login', 'user', row['id'])
            self._send_json({'user': public_user(row)}); return

        if p == '/api/logout':
            if method != 'POST':
                self._send_json({'error': 'Method not allowed'}, 405); return
            token = self.session_token()
            if token:
                db.execute('DELETE FROM sessions WHERE token_hash=?', (token_hash(token),))
            self._session_cookie = 'axia_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0'
            self._send_json({'ok': True}); return

        # The visitor's saved conversation. Signed in, it is theirs and comes
        # back on any device; signed out there is no identity to attach it to,
        # so the browser keeps it for the tab's lifetime instead and this
        # endpoint answers 401 - which app.js reads as "use the tab copy".
        if p == '/api/agent/history':
            if not user:
                self._send_json({'error': 'Please sign in first'}, 401); return
            if method not in ('POST', 'DELETE'):
                self._send_json({'error': 'Method not allowed'}, 405); return
            if not self.check_csrf(user):
                self._send_json({'error': 'Session security check failed. Refresh and try again.'}, 403); return
            if method == 'DELETE':
                db.execute('DELETE FROM agent_history WHERE user_id=?', (user['id'],))
                self._send_json({'ok': True}); return
            turns = d.get('history')
            # Store only what the chat renders: a role and a short string. An
            # unbounded list from the browser is not something to trust.
            cleaned = []
            for turn in (turns if isinstance(turns, list) else [])[-agent.HISTORY_TURNS:]:
                if not isinstance(turn, dict):
                    continue
                text = clean(turn.get('text'), agent.MAX_QUESTION)
                if not text:
                    continue
                cleaned.append({'role': 'user' if turn.get('role') == 'user' else 'bot',
                                'text': text})
            db.execute(
                'INSERT INTO agent_history(user_id,data,updated_at) VALUES(?,?,CURRENT_TIMESTAMP) '
                'ON CONFLICT(user_id) DO UPDATE SET data=excluded.data, updated_at=CURRENT_TIMESTAMP',
                (user['id'], json.dumps(cleaned, ensure_ascii=False)))
            self._send_json({'ok': True, 'saved': len(cleaned)}); return

        # The support agent is public: a visitor can ask a question before they
        # ever create an account. It reads only the curated site facts.
        if p == '/api/agent':
            # The support agent. Unmetered enough to be usable, but it is a
            # write-shaped endpoint, so it shares the support budget.
            if method != 'POST':
                self._send_json({'error': 'Method not allowed'}, 405); return
            question = str(d.get('question') or '').strip()
            if not question:
                self._send_json({'error': 'Ask a question first.'}, 400); return
            if len(question) > agent.MAX_QUESTION:
                self._send_json({'error': 'That question is too long.'}, 400); return
            history = d.get('history') if isinstance(d.get('history'), list) else []
            # The interface language the visitor is reading, not the language
            # the question happens to be typed in.
            language = d.get('language') if d.get('language') in ('fa', 'en') else None
            result = agent.answer(question, history, language)
            self._send_json(result); return

        if not user:
            self._send_json({'error': 'Please sign in first'}, 401); return
        if not self.check_csrf(user):
            self._send_json({'error': 'Session security check failed. Refresh and try again.'}, 403); return

        # ---- customer writes -------------------------------------------- #
        if p == '/api/orders':
            if method != 'POST':
                self._send_json({'error': 'Method not allowed'}, 405); return
            try:
                product_id = int(d.get('product_id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'Select an orderable website or application product.'}, 400); return
            product = db.execute('SELECT * FROM products WHERE id=? AND published=1', (product_id,)).fetchone()
            name = clean(d.get('name'), 120)
            email = clean(d.get('email'), 254).lower()
            phone = clean(d.get('phone'), 40)
            desc = clean(d.get('description'), 3000)
            # AURION is a showcase concept and cannot be ordered. The check used
            # to compare against the display name; categories are ids now, so it
            # matches either spelling and a renamed label cannot make the concept
            # orderable by accident.
            if not product or str(product['category']).lower() == 'aurion':
                self._send_json({'error': 'Select an orderable website or application product.'}, 400); return
            if not name or not EMAIL_RE.fullmatch(email) or len(phone) < 5 or len(desc) < 15:
                self._send_json({'error': 'Please complete all required fields. Project details must be at least 15 characters.'}, 400); return
            number = 'AX-' + now().strftime('%y%m') + '-' + secrets.token_hex(3).upper()
            try:
                db.execute('BEGIN IMMEDIATE')
                cur = db.execute(
                    'INSERT INTO orders(number,user_id,product_id,name,email,phone,description,requirements,contact_method) VALUES(?,?,?,?,?,?,?,?,?)',
                    (number, user['id'], product['id'], name, email, phone, desc, clean(d.get('requirements'), 2000),
                     clean(d.get('contact_method'), 30) or 'Email'))
                oid = cur.lastrowid
                db.execute('INSERT INTO order_history(order_id,status,note,actor_id) VALUES(?,?,?,?)',
                           (oid, 'Submitted', 'Order request received', user['id']))
                db.execute('COMMIT')
            except Exception:
                self._rollback(db)
                raise
            self.audit(user, 'create', 'order', oid)
            self._send_json({'number': number, 'status': 'Submitted'}, 201); return

        if p == '/api/support':
            if method != 'POST':
                self._send_json({'error': 'Method not allowed'}, 405); return
            if not self.rate('support'):
                return
            subject = clean(d.get('subject'), 140)
            message = clean(d.get('message'), 3000)
            if len(subject) < 3 or len(message) < 10:
                self._send_json({'error': 'Please add a subject and a message of at least 10 characters.'}, 400); return
            refno = ref('AXS')
            priority = ticket_priority(d.get('priority'))
            db.execute('INSERT INTO tickets(ref,user_id,email,subject,message,priority) VALUES(?,?,?,?,?,?)',
                       (refno, user['id'], user['email'], subject, message, priority))
            self.audit(user, 'create', 'ticket', refno)
            self._send_json({'ref': refno, 'priority': priority,
                             'message': 'A support request has been created. Our team will follow up.'}, 201); return

        if p.startswith('/api/support/') and p.endswith('/messages'):
            # The visitor replying inside a conversation they already have.
            #
            # This did not exist. A visitor could open exactly one support
            # request and then had no way to say anything else - the thread was
            # one-way, with the studio able to write and the customer not. The
            # only channel left was "create another ticket", which fragments a
            # conversation into unrelated references.
            if method != 'POST':
                self._send_json({'error': 'Method not allowed'}, 405); return
            if not self.rate('support'):
                return
            try:
                tid = int(p.split('/')[3])
            except (IndexError, ValueError):
                self._send_json({'error': 'A valid ticket id is required.'}, 400); return
            row = db.execute('SELECT * FROM tickets WHERE id=?', (tid,)).fetchone()
            # 404 rather than 403 for someone else's ticket: whether a reference
            # exists is not something to confirm to a stranger.
            if not row or (row['user_id'] != user['id'] and not roles.can_user(user, 'support')):
                self._send_json({'error': 'Ticket not found'}, 404); return
            message = clean(d.get('message'), 3000)
            if len(message) < 2:
                self._send_json({'error': 'Write a message of at least 2 characters.'}, 400); return
            try:
                db.execute('BEGIN IMMEDIATE')
                db.execute('INSERT INTO ticket_messages(ticket_id,sender_id,message) VALUES(?,?,?)',
                           (tid, user['id'], message))
                # A visitor writing reopens a closed ticket: they are not done.
                if row['status'] == 'Closed':
                    db.execute("UPDATE tickets SET status='Open' WHERE id=?", (tid,))
                db.execute('COMMIT')
            except Exception:
                self._rollback(db)
                raise
            self.audit(user, 'ticket_message', 'ticket', tid)
            self._send_json({'ok': True, 'id': tid, 'status':
                             'Open' if row['status'] == 'Closed' else row['status']}, 201); return

        if p == '/api/support/read':
            # "I have seen the replies." Called when the visitor opens a
            # conversation, so the unread count is theirs to clear and nobody
            # else can clear it for them.
            if method != 'POST':
                self._send_json({'error': 'Method not allowed'}, 405); return
            try:
                tid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid ticket id is required.'}, 400); return
            row = db.execute('SELECT * FROM tickets WHERE id=?', (tid,)).fetchone()
            if not row or row['user_id'] != user['id']:
                self._send_json({'error': 'Ticket not found'}, 404); return
            db.execute('UPDATE tickets SET customer_read_at=CURRENT_TIMESTAMP WHERE id=?', (tid,))
            self._send_json({'ok': True}); return

        if p == '/api/refunds':
            if method != 'POST':
                self._send_json({'error': 'Method not allowed'}, 405); return
            try:
                order_id = int(d.get('order_id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'Choose one of your orders and provide a reason.'}, 400); return
            order = db.execute('SELECT * FROM orders WHERE id=? AND user_id=?', (order_id, user['id'])).fetchone()
            reason = clean(d.get('reason'), 2000)
            if not order or len(reason) < 5:
                self._send_json({'error': 'Choose one of your orders and provide a reason.'}, 400); return
            try:
                created = datetime.strptime(order['created_at'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
            except Exception:
                created = now() - timedelta(days=365)
            if now() - created > timedelta(days=14):
                self._send_json({'error': 'This order is outside the 14-calendar-day request window. Contact support if you believe an exception applies.'}, 400); return
            open_one = db.execute("SELECT 1 FROM refunds WHERE order_id=? AND user_id=? AND status IN ('Under review','Approved')",
                                  (order['id'], user['id'])).fetchone()
            if open_one:
                self._send_json({'error': 'A refund request is already open or approved for this order.'}, 409); return
            refno = ref('RFD')
            db.execute('INSERT INTO refunds(ref,order_id,user_id,reason) VALUES(?,?,?,?)',
                       (refno, order['id'], user['id'], reason))
            self.audit(user, 'create', 'refund', refno)
            self._send_json({'ref': refno, 'status': 'Under review'}, 201); return

        # ---- administrator writes --------------------------------------- #
        if p.startswith('/api/admin/') and user['role'] != 'admin':
            self._send_json({'error': 'Administrator access required'}, 403); return
        if p.startswith('/api/admin/'):
            need = ADMIN_ROUTE_PERMISSION(p)
            if not roles.can_user(user, need):
                self._send_json({'error': 'Your role does not include this area.', 'permission': need}, 403); return

        if p == '/api/admin/tickets/status' and method == 'PUT':
            try:
                tid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid ticket id is required.'}, 400); return
            # The <option> elements in the console used to carry no value=, so
            # the browser posted whatever text the visitor could see. On a
            # Persian console that was 'در حال انجام', and this check answered
            # "Unknown support status" - the button was broken for exactly the
            # operators who read Persian. The console now sends the canonical
            # value, and this normalises anything else that arrives in the two
            # languages the interface ships in, so an older cached console
            # keeps working instead of silently failing.
            status = ticket_status(d.get('status'))
            if status is None:
                self._send_json({'error': 'Unknown support status'}, 400); return
            cur = db.execute('UPDATE tickets SET status=? WHERE id=?', (status, tid))
            if not cur.rowcount:
                self._send_json({'error': 'Ticket not found'}, 404); return
            self.audit(user, 'ticket_status', 'ticket', tid)
            self._send_json({'ok': True}); return

        if p == '/api/admin/tickets/reply' and method == 'POST':
            try:
                tid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid ticket id is required.'}, 400); return
            message = clean(d.get('message'), 3000)
            if len(message) < 2:
                self._send_json({'error': 'Reply is too short'}, 400); return
            if not db.execute('SELECT 1 FROM tickets WHERE id=?', (tid,)).fetchone():
                self._send_json({'error': 'Ticket not found'}, 404); return
            try:
                db.execute('BEGIN IMMEDIATE')
                db.execute('INSERT INTO ticket_messages(ticket_id,sender_id,message) VALUES(?,?,?)', (tid, user['id'], message))
                db.execute("UPDATE tickets SET status='In progress' WHERE id=?", (tid,))
                db.execute('COMMIT')
            except Exception:
                self._rollback(db)
                raise
            self.audit(user, 'ticket_reply', 'ticket', tid)
            self._send_json({'ok': True}); return

        if p == '/api/admin/tickets/read' and method == 'POST':
            # The console has looked at the thread. Clears its own unread count
            # only; the visitor's stays until they open it.
            try:
                tid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid ticket id is required.'}, 400); return
            db.execute('UPDATE tickets SET admin_read_at=CURRENT_TIMESTAMP WHERE id=?', (tid,))
            self._send_json({'ok': True}); return

        if p == '/api/admin/orders/status' and method == 'PUT':
            try:
                oid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid order id is required.'}, 400); return
            status = clean(d.get('status'), 80)
            note = clean(d.get('note'), 1000)
            if status not in STATUSES:
                self._send_json({'error': 'Unknown order status'}, 400); return
            if not db.execute('SELECT 1 FROM orders WHERE id=?', (oid,)).fetchone():
                self._send_json({'error': 'Order not found'}, 404); return
            try:
                db.execute('BEGIN IMMEDIATE')
                db.execute('UPDATE orders SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?', (status, oid))
                db.execute('INSERT INTO order_history(order_id,status,note,actor_id) VALUES(?,?,?,?)', (oid, status, note, user['id']))
                db.execute('COMMIT')
            except Exception:
                self._rollback(db)
                raise
            self.audit(user, 'status_change', 'order', oid)
            self._send_json({'ok': True}); return

        if p == '/api/admin/products' and method == 'POST':
            slug = clean(d.get('slug'), 100).lower()
            title = clean(d.get('title'), 140)
            cat = clean(d.get('category'), 40)
            summary = clean(d.get('summary'), 300)
            description = clean(d.get('description'), 3000)
            status = clean(d.get('status', 'available'), 20)
            cover = clean_cover(d.get('cover'))
            features = d.get('features', [])
            technologies = d.get('technologies', [])
            github_url = clean_github_url(d.get('github_url'))
            featured = 1 if str(d.get('featured', '')).lower() in ('1', 'true', 'on') or d.get('featured') is True else 0
            try:
                position = int(d.get('position') or 0)
            except (TypeError, ValueError):
                self._send_json({'error': 'Position must be a whole number.'}, 400); return
            if (not SLUG_RE.fullmatch(slug) or not title or not CATEGORY_ID_RE.fullmatch(cat)
                    or status not in ('available', 'showcase') or not summary or not description
                    or not isinstance(features, list) or not isinstance(technologies, list)
                    or len(features) > 20 or len(technologies) > 20):
                self._send_json({'error': 'Check required product fields, category, status and feature lists.'}, 400); return
            if github_url is None:
                self._send_json({'error': 'The preview link must be a full https:// URL.'}, 400); return
            if cover is None:
                self._send_json({'error': 'The cover must be an uploaded image or a full https:// URL.'}, 400); return
            if db.execute('SELECT 1 FROM products WHERE slug=?', (slug,)).fetchone():
                self._send_json({'error': 'Slug already exists or product is invalid.'}, 409); return
            features = [clean(x, 100) for x in features if clean(x, 100)]
            technologies = [clean(x, 100) for x in technologies if clean(x, 100)]
            try:
                cur = db.execute(
                    'INSERT INTO products(slug,title,category,summary,description,cover,status,price_label,'
                    'features,technologies,github_url,published,featured,position) '
                    'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (slug, title, cat, summary, description, cover, status,
                     clean(d.get('price_label'), 80) or 'Request a quote',
                     json.dumps(features, ensure_ascii=False), json.dumps(technologies, ensure_ascii=False),
                     github_url, 1 if d.get('published', True) in (True, 1, 'true', '1') else 0,
                     featured, position))
            except sqlite3.IntegrityError:
                self._send_json({'error': 'Slug already exists or product is invalid.'}, 409); return
            except sqlite3.OperationalError:
                self._send_json({'error': 'The service is briefly busy. Please try again.'}, 503); return
            new_id = cur.lastrowid
            self.audit(user, 'create', 'product', new_id)
            self._send_json({'id': new_id}, 201); return

        if p == '/api/admin/products' and method == 'PUT':
            try:
                pid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid product id is required.'}, 400); return
            old = db.execute('SELECT * FROM products WHERE id=?', (pid,)).fetchone()
            if not old:
                self._send_json({'error': 'Product not found'}, 404); return
            slug = clean(d.get('slug', old['slug']), 100).lower()
            title = clean(d.get('title', old['title']), 140)
            summary = clean(d.get('summary', old['summary']), 300)
            description = clean(d.get('description', old['description']), 3000)
            price = clean(d.get('price_label', old['price_label']), 80)
            cat = clean(d.get('category', old['category']), 40)
            cover = clean_cover(d.get('cover', old['cover']))
            status = clean(d.get('status', old['status']), 20)
            features = d.get('features', json.loads(old['features']))
            technologies = d.get('technologies', json.loads(old['technologies']))
            github_url = clean_github_url(d.get('github_url', old['github_url']))
            if (not SLUG_RE.fullmatch(slug) or not title or not summary or not description
                    or not CATEGORY_ID_RE.fullmatch(cat) or status not in ('available', 'showcase')
                    or not isinstance(features, list) or not isinstance(technologies, list)
                    or len(features) > 20 or len(technologies) > 20):
                self._send_json({'error': 'Check required product fields, slug, category, status and feature lists.'}, 400); return
            if github_url is None:
                self._send_json({'error': 'The preview link must be a full https:// URL.'}, 400); return
            if cover is None:
                self._send_json({'error': 'The cover must be an uploaded image or a full https:// URL.'}, 400); return
            features = [clean(x, 100) for x in features if clean(x, 100)]
            technologies = [clean(x, 100) for x in technologies if clean(x, 100)]
            published = 1 if d.get('published', old['published']) in (True, 1, 'true', '1') else 0
            current_featured = old['featured'] if 'featured' in old.keys() else 0
            featured = 1 if d.get('featured', current_featured) in (True, 1, 'true', '1') else 0
            try:
                position = int(d.get('position', old['position'] if 'position' in old.keys() else 0) or 0)
            except (TypeError, ValueError):
                self._send_json({'error': 'Position must be a whole number.'}, 400); return
            try:
                db.execute(
                    'UPDATE products SET slug=?,title=?,summary=?,description=?,price_label=?,category=?,cover=?,'
                    'status=?,features=?,technologies=?,github_url=?,published=?,featured=?,position=? WHERE id=?',
                    (slug, title, summary, description, price, cat, cover, status,
                     json.dumps(features, ensure_ascii=False), json.dumps(technologies, ensure_ascii=False),
                     github_url, published, featured, position, pid))
            except sqlite3.IntegrityError:
                self._send_json({'error': 'Slug already exists or product is invalid.'}, 409); return
            except sqlite3.OperationalError:
                self._send_json({'error': 'The service is briefly busy. Please try again.'}, 503); return
            self.audit(user, 'update', 'product', pid)
            self._send_json({'ok': True}); return

        # ---- administrators ------------------------------------------------ #
        # Only the owner reaches this block: '/api/admin/admins' maps to the
        # 'admins' permission, which no other role holds.
        if p == '/api/admin/admins' and method == 'POST':
            if roles.role_of(user) != 'owner':
                self._send_json({'error': 'Only the owner can create administrators.'}, 403); return
            email = clean(d.get('email'), 254).lower()
            name = clean(d.get('name'), 120)
            password = d.get('password') or ''
            role = roles.normalise_role(d.get('admin_role'))
            if not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
                self._send_json({'error': 'A valid email address is required.'}, 400); return
            if len(name) < 2:
                self._send_json({'error': 'A name is required.'}, 400); return
            if role is None:
                self._send_json({'error': 'Choose a valid role.'}, 400); return
            if role == 'owner':
                self._send_json({'error': 'There is only one owner. Edit the existing one instead.'}, 400); return
            if len(password) < 12:
                self._send_json({'error': 'A password of at least 12 characters is required.'}, 400); return
            if db.execute('SELECT 1 FROM users WHERE email=?', (email,)).fetchone():
                self._send_json({'error': 'That email address already has an account.'}, 409); return
            try:
                assigned, extra = validate_admin_access(d, role)
            except ValueError as exc:
                self._send_json({'error': str(exc)}, 400); return
            db.execute('INSERT INTO users(name,email,password_hash,role,admin_role,admin_roles,admin_extra_permissions) VALUES(?,?,?,?,?,?,?)',
                       (name, email, hash_password(password), 'admin', role, assigned, extra))
            self.audit(user, 'admin_create', 'user', email)
            self._send_json({'ok': True, 'email': email, 'admin_role': role}, 201); return

        if p == '/api/admin/admins' and method == 'PUT':
            if roles.role_of(user) != 'owner':
                self._send_json({'error': 'Only the owner can change administrators.'}, 403); return
            try:
                uid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid administrator id is required.'}, 400); return
            row = db.execute("SELECT * FROM users WHERE id=? AND role='admin'", (uid,)).fetchone()
            if not row:
                self._send_json({'error': 'No such administrator.'}, 404); return
            current = roles.normalise_role(row['admin_role']) or 'owner'
            if current == 'owner':
                # The owner's role is not editable through the API. Demoting the
                # only account that can manage administrators would lock the
                # console out of itself, and there is no second owner to undo it.
                self._send_json({'error': 'The owner role cannot be changed here.'}, 400); return
            new_role = roles.normalise_role(d.get('admin_role'))
            if new_role is None:
                self._send_json({'error': 'Choose a valid role.'}, 400); return
            if new_role == 'owner':
                self._send_json({'error': 'There is only one owner.'}, 400); return
            try:
                assigned, extra = validate_admin_access(d, new_role)
            except ValueError as exc:
                self._send_json({'error': str(exc)}, 400); return
            db.execute('UPDATE users SET admin_role=?,admin_roles=?,admin_extra_permissions=? WHERE id=?',
                       (new_role, assigned, extra, uid))
            self.audit(user, 'admin_role', 'user', row['email'] or str(uid))
            self._send_json({'ok': True, 'admin_role': new_role}); return

        if p == '/api/admin/admins/password' and method == 'POST':
            if roles.role_of(user) != 'owner':
                self._send_json({'error': 'Only the owner can reset a password.'}, 403); return
            try:
                uid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid administrator id is required.'}, 400); return
            row = db.execute("SELECT * FROM users WHERE id=? AND role='admin'", (uid,)).fetchone()
            if not row:
                self._send_json({'error': 'No such administrator.'}, 404); return
            password = d.get('password') or ''
            if len(password) < 12:
                self._send_json({'error': 'A password of at least 12 characters is required.'}, 400); return
            db.execute('UPDATE users SET password_hash=? WHERE id=?', (hash_password(password), uid))
            # Resetting a password has to end the sessions it was protecting,
            # or the reason for the reset keeps working until the cookie melts.
            db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
            self.audit(user, 'admin_password', 'user', row['email'] or str(uid))
            self._send_json({'ok': True}); return

        if p == '/api/admin/admins' and method == 'DELETE':
            if roles.role_of(user) != 'owner':
                self._send_json({'error': 'Only the owner can remove administrators.'}, 403); return
            try:
                uid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid administrator id is required.'}, 400); return
            row = db.execute("SELECT * FROM users WHERE id=? AND role='admin'", (uid,)).fetchone()
            if not row:
                self._send_json({'error': 'No such administrator.'}, 404); return
            if uid == user['id']:
                self._send_json({'error': 'You cannot remove your own account.'}, 400); return
            role = roles.normalise_role(row['admin_role']) or 'owner'
            if role == 'owner':
                self._send_json({'error': 'The owner cannot be removed.'}, 400); return
            db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
            db.execute("UPDATE users SET role='customer', admin_role=NULL, admin_roles=NULL, admin_extra_permissions=NULL WHERE id=?", (uid,))
            self.audit(user, 'admin_remove', 'user', row['email'] or str(uid))
            self._send_json({'ok': True}); return

        if p == '/api/admin/customers/status' and method == 'PUT':
            try:
                uid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid customer id is required.'}, 400); return
            active_value = d.get('active')
            if active_value not in (True, False, 0, 1):
                self._send_json({'error': 'Choose a valid account state.'}, 400); return
            if not db.execute("SELECT 1 FROM users WHERE id=? AND role='customer'", (uid,)).fetchone():
                self._send_json({'error': 'Customer not found.'}, 404); return
            active = 1 if active_value in (True, 1) else 0
            try:
                db.execute('BEGIN IMMEDIATE')
                db.execute('UPDATE users SET active=? WHERE id=?', (active, uid))
                if not active:
                    db.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
                db.execute('COMMIT')
            except Exception:
                self._rollback(db)
                raise
            self.audit(user, 'customer_access', 'user', uid)
            self._send_json({'ok': True, 'active': bool(active)}); return

        if p == '/api/admin/articles' and method == 'POST':
            values, errors = blog.clean_article(d)
            if errors:
                self._send_json({'error': 'Some article fields need attention.', 'fields': errors}, 400); return
            if db.execute('SELECT 1 FROM articles WHERE slug=?', (values['slug'],)).fetchone():
                self._send_json({'error': 'That URL slug is already used.', 'fields': {'slug': 'Already used.'}}, 409); return
            try:
                cur = db.execute(
                    'INSERT INTO articles(slug,title,summary,body,cover,tags,status,language,published_at) '
                    'VALUES(?,?,?,?,?,?,?,?,CASE WHEN ?=\'published\' THEN CURRENT_TIMESTAMP ELSE NULL END)',
                    (values['slug'], values['title'], values['summary'], values['body'], values['cover'],
                     json.dumps(values['tags'], ensure_ascii=False), values['status'], values['language'],
                     values['status']))
            except sqlite3.IntegrityError:
                self._send_json({'error': 'That URL slug is already used.'}, 409); return
            except sqlite3.OperationalError:
                self._send_json({'error': 'The service is briefly busy. Please try again.'}, 503); return
            self.audit(user, 'create', 'article', cur.lastrowid)
            self._send_json({'id': cur.lastrowid, 'slug': values['slug']}, 201); return

        if p == '/api/admin/articles/translate' and method == 'POST':
            # Commission one translation now, from the console. Deliberately a
            # separate route from PUT: saving an article and paying a provider
            # to translate it are two decisions, and a save that quietly spent
            # money would be a bad surprise.
            try:
                aid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid article id is required.'}, 400); return
            lang = 'fa' if str(d.get('lang') or '').lower().startswith('fa') else 'en'
            row = db.execute('SELECT * FROM articles WHERE id=?', (aid,)).fetchone()
            if not row:
                self._send_json({'error': 'Article not found'}, 404); return
            result = blog.refresh_translation(row, db, lang)
            if result.get('error'):
                self._send_json({'error': result['error'], 'translations': result.get('state')},
                                503 if not blog.agent_available() else 502); return
            self.audit(user, 'translate', 'article', aid)
            self._send_json({'ok': True, 'translations': result}); return

        if p == '/api/admin/articles' and method == 'PUT':
            try:
                aid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid article id is required.'}, 400); return
            old_row = db.execute('SELECT * FROM articles WHERE id=?', (aid,)).fetchone()
            if not old_row:
                self._send_json({'error': 'Article not found'}, 404); return
            values, errors = blog.clean_article(d, aid)
            if errors:
                self._send_json({'error': 'Some article fields need attention.', 'fields': errors}, 400); return
            clash = db.execute('SELECT 1 FROM articles WHERE slug=? AND id<>?', (values['slug'], aid)).fetchone()
            if clash:
                self._send_json({'error': 'That URL slug is already used.', 'fields': {'slug': 'Already used.'}}, 409); return
            # The publish timestamp is stamped once, the first time an article
            # goes live, and kept afterwards so URLs and dates stay stable.
            published_at = old_row['published_at']
            if values['status'] == 'published' and not published_at:
                published_at = database.now_string()
            try:
                db.execute(
                    'UPDATE articles SET slug=?,title=?,summary=?,body=?,cover=?,tags=?,status=?,language=?,'
                    'published_at=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',
                    (values['slug'], values['title'], values['summary'], values['body'], values['cover'],
                     json.dumps(values['tags'], ensure_ascii=False), values['status'], values['language'],
                     published_at, aid))
            except sqlite3.IntegrityError:
                self._send_json({'error': 'That URL slug is already used.'}, 409); return
            except sqlite3.OperationalError:
                self._send_json({'error': 'The service is briefly busy. Please try again.'}, 503); return
            self.audit(user, 'update', 'article', aid)
            self._send_json({'ok': True, 'slug': values['slug']}); return

        if p == '/api/admin/articles' and method == 'DELETE':
            try:
                aid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid article id is required.'}, 400); return
            if not db.execute('SELECT 1 FROM articles WHERE id=?', (aid,)).fetchone():
                self._send_json({'error': 'Article not found'}, 404); return
            db.execute('DELETE FROM articles WHERE id=?', (aid,))
            self.audit(user, 'update', 'article_deleted', aid)
            self._send_json({'ok': True}); return

        if p == '/api/admin/settings' and method == 'PUT':
            updated, errors = database.save_settings(db, d)
            if errors:
                self._send_json({'error': 'Some settings were not saved.', 'fields': errors}, 400); return
            self.audit(user, 'settings', 'settings', 'site')
            self._send_json({'ok': True, 'settings': updated}); return

        if p == '/api/admin/products' and method == 'DELETE':
            try:
                pid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid product id is required.'}, 400); return
            cur = db.execute('UPDATE products SET published=0 WHERE id=?', (pid,))
            if not cur.rowcount:
                self._send_json({'error': 'Product not found'}, 404); return
            self.audit(user, 'unpublish', 'product', pid)
            self._send_json({'ok': True, 'note': 'Product unpublished; order history is preserved.'}); return

        if p == '/api/admin/refunds/decision' and method == 'PUT':
            status = d.get('status')
            if status not in ('Approved', 'Rejected'):
                self._send_json({'error': 'Decision must be Approved or Rejected.'}, 400); return
            try:
                rid = int(d.get('id'))
            except (TypeError, ValueError):
                self._send_json({'error': 'A valid refund id is required.'}, 400); return
            if not db.execute('SELECT 1 FROM refunds WHERE id=?', (rid,)).fetchone():
                self._send_json({'error': 'Refund request not found.'}, 404); return
            db.execute('UPDATE refunds SET status=?,admin_note=?,transaction_ref=? WHERE id=?',
                       (status, clean(d.get('note'), 1000), clean(d.get('transaction_ref'), 120), rid))
            self.audit(user, 'refund_decision', 'refund', rid)
            self._send_json({'ok': True, 'note': 'Approval records a decision only; it does not move funds.'}); return

        self._send_json({'error': 'Not found'}, 404)

    @staticmethod
    def _rollback(db):
        try:
            db.execute('ROLLBACK')
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# Entry point                                                                 #
# --------------------------------------------------------------------------- #
def bootstrap_admin():
    """Optionally seed an administrator from the environment (never a default password)."""
    email = os.environ.get('AXIA_ADMIN_EMAIL')
    password = os.environ.get('AXIA_ADMIN_PASSWORD')
    if not (email and password):
        return
    if len(password) < 12:
        print('AXIA_ADMIN_PASSWORD is shorter than 12 characters; seeded admin skipped.')
        return
    with database.connection() as conn:
        if conn.execute('SELECT 1 FROM users WHERE email=?', (email.lower(),)).fetchone():
            return
        conn.execute('INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)',
                     ('AXIASOFT Admin', email.lower(), hash_password(password), 'admin'))
        print('Initial admin account created from environment.')


def housekeeping():
    """Periodic bounded maintenance: expired sessions, trimmed audit log."""
    while True:
        try:
            time.sleep(3600)
            with database.connection() as conn:
                database.prune_sessions(conn)
                database.prune_admin_audit(conn)
        except Exception as exc:
            print('housekeeping error:', repr(exc))


def graceful_shutdown(server, signame):
    """Stop accepting work, let in-flight requests finish, release the port."""
    print('%s received: finishing in-flight requests.' % signame)
    server.stopping.set()
    threading.Thread(target=server.shutdown, daemon=True).start()


def _report_assistant():
    """Say at startup whether a model is wired up, and prove it if one is.

    An operator running this in Termux has no console. The old behaviour was to
    print nothing and let them find out by asking the assistant and reading a
    reply that looked the same whether a model answered it or the local index
    did. A failing key is silent too - it is only recorded in status(), which
    is behind the admin login.

    So: print which mode is on, and when a key is present, make one real call
    now. The call result is what `model_state` reports, so the console agrees
    with what was just printed.
    """
    try:
        state = agent.status()
    except Exception as exc:               # never stop the server over this
        print('assistant: status unavailable (%s)' % type(exc).__name__)
        return
    if state.get('provider') != 'model':
        print('assistant: on-site retrieval only - no AXIA_AGENT_KEY. '
              'Put one in .env to let a model answer.')
        return
    print('assistant: model configured (%s at %s)'
          % (state.get('model'), state.get('model_base')))
    print('assistant: checking the key with one call...', flush=True)
    result = agent.answer('Reply with the single word: ready', language='en')
    if result.get('source') == 'model':
        print('assistant: model OK - it answers. Persian in, Persian out.')
    else:
        print('assistant: model FAILED (%s). The site still answers from its own '
              'pages, but not conversationally. Check AXIA_AGENT_KEY, '
              'AXIA_AGENT_MODEL (%s) and the network.'
              % (result.get('detail') or 'no detail', state.get('model')))


def main():
    init()
    bootstrap_admin()
    with database.connection() as conn:
        database.prune_admin_audit(conn)
    threading.Thread(target=housekeeping, daemon=True).start()
    port = int(os.environ.get('PORT', '8000'))
    host = os.environ.get('AXIA_HOST', '0.0.0.0')
    server = AxiServer((host, port), Handler)

    for signame in ('SIGTERM', 'SIGINT'):
        signal_name = getattr(signal, signame, None)
        if signal_name is None:
            continue
        try:
            signal.signal(signal_name, lambda *_, name=signame: graceful_shutdown(server, name))
        except (ValueError, OSError):
            pass

    print('AXIASOFT listening on %s:%s (max in-flight %d, %d per client)'
          % (host, port, MAX_INFLIGHT, MAX_INFLIGHT_PER_CLIENT))
    _report_assistant()
    try:
        server.serve_forever(poll_interval=0.4)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            server.server_close()
        finally:
            print('Shutdown complete.')


if __name__ == '__main__':
    main()
