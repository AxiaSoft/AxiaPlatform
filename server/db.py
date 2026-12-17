"""SQLite persistence layer for the AXIASOFT development platform.

Connection policy
-----------------
The development server is multi-threaded, so the connection factory is tuned for
concurrent readers plus short serialised writers:

* ``isolation_level=None`` (autocommit). Every statement commits immediately, so a
  connection can never sit on an uncommitted write transaction. This is what keeps
  a single failed write from wedging the whole database for every other request.
* ``busy_timeout`` makes concurrent writers wait briefly instead of failing.
* WAL journaling lets readers proceed while a writer is active.
* ``transaction()`` is provided for the few operations that must be atomic.

Callers should still close connections promptly; ``connect()`` is usable as a
context manager and ``Handler.finish()`` closes anything a request opened.
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

import db_drivers

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = ROOT / 'data' / 'axiasoft.sqlite3'

#: Which engine this process talks to, and how to reach it.
#:
#: AXIA_DB_URL is the full form - sqlite:///path, postgresql://user:pass@host/db,
#: mysql://user:pass@host/db - and is what the console's database panel writes
#: instructions for. AXIA_DB (a bare path) is kept because every existing
#: deployment and every test uses it.
DB_URL = os.environ.get('AXIA_DB_URL') or ''
if DB_URL:
    ENGINE, CONNECT = db_drivers.parse_url(DB_URL)
else:
    ENGINE = os.environ.get('AXIA_DB_ENGINE') or 'sqlite'
    CONNECT = {'path': os.environ.get('AXIA_DB') or str(DEFAULT_DB_PATH)}

DB_ENGINE = ENGINE
DIALECT = db_drivers.DIALECTS[ENGINE]
# The sqlite3 default is five seconds; the other engines call it a connect
# timeout, which is the same idea.
DB_TIMEOUT = float(os.environ.get('AXIA_DB_TIMEOUT') or 5.0)

#: Kept for everything that still asks for the file (backups, the static build,
#: the console's size readout). Meaningless for a server-backed engine, where it
#: is None rather than a lie.
DB_PATH = Path(CONNECT['path']) if ENGINE == 'sqlite' else None
if DB_PATH is not None and not DB_PATH.is_absolute():
    DB_PATH = ROOT / DB_PATH

SCHEMA = '''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE NOCASE, phone TEXT DEFAULT '', password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'customer' CHECK(role IN ('customer','admin')), active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, csrf TEXT NOT NULL, expires_at TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, slug TEXT UNIQUE NOT NULL, title TEXT NOT NULL, category TEXT NOT NULL, summary TEXT NOT NULL, description TEXT NOT NULL, cover TEXT NOT NULL DEFAULT '', features TEXT NOT NULL DEFAULT '[]', technologies TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'available', price_label TEXT NOT NULL DEFAULT 'Request a quote', github_url TEXT NOT NULL DEFAULT '', published INTEGER NOT NULL DEFAULT 1, featured INTEGER NOT NULL DEFAULT 0, position INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL, user_id INTEGER NOT NULL REFERENCES users(id), product_id INTEGER NOT NULL REFERENCES products(id), name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT NOT NULL, description TEXT NOT NULL, requirements TEXT NOT NULL DEFAULT '', contact_method TEXT NOT NULL DEFAULT 'Email', status TEXT NOT NULL DEFAULT 'Submitted', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS order_history(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE, status TEXT NOT NULL, note TEXT DEFAULT '', actor_id INTEGER REFERENCES users(id), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY, ref TEXT UNIQUE NOT NULL, user_id INTEGER REFERENCES users(id), email TEXT NOT NULL, subject TEXT NOT NULL, message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Open', priority TEXT NOT NULL DEFAULT 'Normal', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS refunds(id INTEGER PRIMARY KEY, ref TEXT UNIQUE NOT NULL, order_id INTEGER NOT NULL REFERENCES orders(id), user_id INTEGER NOT NULL REFERENCES users(id), reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Under review', admin_note TEXT DEFAULT '', transaction_ref TEXT DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS ticket_messages(id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id) ON DELETE CASCADE, sender_id INTEGER REFERENCES users(id), message TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY, actor_id INTEGER REFERENCES users(id), action TEXT NOT NULL, entity TEXT NOT NULL, entity_id TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS site_settings(id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS articles(id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL, summary TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '', cover TEXT NOT NULL DEFAULT '', tags TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','published')), language TEXT NOT NULL DEFAULT 'fa' CHECK(language IN ('fa','en')), published_at TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category,published);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_articles_status ON articles(status, published_at DESC);
-- Machine translations of an article, cached so a published post is translated
-- once rather than on every request. A row is keyed to the article's
-- updated_at, so editing the source invalidates the English version.
-- The visitor's conversation with Xiona, one row per account.
-- Kept as a JSON array of {role, text} rather than a row per turn: nothing
-- queries inside it, the whole thing is read and replaced, and a single row
-- makes "the last N turns" one write instead of a delete-and-insert.
CREATE TABLE IF NOT EXISTS agent_history(user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, data TEXT NOT NULL DEFAULT '[]', updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS article_translations(article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE, lang TEXT NOT NULL, title TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '', source_hash TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(article_id, lang));
'''

# The shipped catalog is intentionally empty: products are created from the admin
# console, each pointing at its own GitHub preview link.
SEED_PRODUCTS = []


def columns(db, table):
    """The column names of a table, on whichever engine is configured.

    PRAGMA table_info is SQLite's. PostgreSQL answers the same question from
    information_schema, and MySQL from SHOW COLUMNS; all three end up as a set
    of names, which is all migrate() needs.
    """
    if ENGINE == 'sqlite':
        return {row[1] for row in db.execute('PRAGMA table_info(%s)' % table).fetchall()}
    if ENGINE == 'postgresql':
        rows = db.execute(
            'SELECT column_name FROM information_schema.columns '
            'WHERE table_name = ?', (table,)).fetchall()
        return {row[0] for row in rows}
    rows = db.execute('SHOW COLUMNS FROM %s' % table).fetchall()
    return {row[0] for row in rows}


def migrate(db):
    """Add columns introduced after a database was first created.

    ``CREATE TABLE IF NOT EXISTS`` never alters an existing table, so a database
    created before a column existed would raise on every product query. Adding
    the columns here keeps old installations working.
    """
    cols = columns(db, 'products')
    if 'github_url' not in cols:
        db.execute("ALTER TABLE products ADD COLUMN github_url TEXT NOT NULL DEFAULT ''")
    if 'featured' not in cols:
        db.execute('ALTER TABLE products ADD COLUMN featured INTEGER NOT NULL DEFAULT 0')
    if 'position' not in cols:
        db.execute('ALTER TABLE products ADD COLUMN position INTEGER NOT NULL DEFAULT 0')

    # What kind of administrator this account is. `role` stays the two-value
    # column it always was ('customer' | 'admin') so no existing database needs
    # its CHECK constraint rebuilt; the kind of admin lives here, and a NULL
    # reads as 'owner' - which is what every pre-existing admin was.
    user_cols = columns(db, 'users')
    if 'admin_role' not in user_cols:
        db.execute("ALTER TABLE users ADD COLUMN admin_role TEXT DEFAULT NULL")

    if 'admin_roles' not in user_cols:
        db.execute('ALTER TABLE users ADD COLUMN admin_roles TEXT')
    if 'admin_extra_permissions' not in user_cols:
        db.execute('ALTER TABLE users ADD COLUMN admin_extra_permissions TEXT')

    audit_cols = columns(db, 'audit_logs')
    if 'actor_role' not in audit_cols:
        db.execute("ALTER TABLE audit_logs ADD COLUMN actor_role TEXT NOT NULL DEFAULT ''")

    # When the visitor last opened each conversation. Without it there is no way
    # to answer "has the team replied?" - every reply looked the same as no
    # reply, which is the report that started this.
    ticket_cols = columns(db, 'tickets')
    if 'customer_read_at' not in ticket_cols:
        db.execute('ALTER TABLE tickets ADD COLUMN customer_read_at TEXT')
    if 'admin_read_at' not in ticket_cols:
        db.execute('ALTER TABLE tickets ADD COLUMN admin_read_at TEXT')



def connect():
    """Open a hardened, autocommit connection to the configured engine.

    SQLite keeps its tuning here - WAL, foreign keys, a busy timeout - because
    those are the three things that make it survive a multi-threaded server.
    The server engines get the equivalent: autocommit, and a connect timeout
    that fails a broken database quickly instead of hanging a request.
    """
    if ENGINE == 'sqlite':
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(str(DB_PATH), timeout=DB_TIMEOUT, isolation_level=None)
        raw.row_factory = sqlite3.Row
        raw.execute('PRAGMA foreign_keys=ON')
        raw.execute('PRAGMA busy_timeout=%d' % int(DB_TIMEOUT * 1000))
    elif ENGINE == 'postgresql':
        module = db_drivers._import_any('postgresql')
        if module is None:
            raise db_drivers.DBError(
                'PostgreSQL needs psycopg: pip install psycopg', 'unavailable')
        raw = module.connect(host=CONNECT['host'], port=CONNECT['port'],
                             user=CONNECT['user'], password=CONNECT['password'],
                             dbname=CONNECT['database'],
                             connect_timeout=int(DB_TIMEOUT),
                             autocommit=True)
    elif ENGINE == 'mysql':
        module = db_drivers._import_any('mysql')
        if module is None:
            raise db_drivers.DBError(
                'MySQL needs PyMySQL: pip install pymysql', 'unavailable')
        # PyMySQL exposes a DB-API connection that autocommits when asked.
        raw = module.connect(host=CONNECT['host'], port=CONNECT['port'],
                             user=CONNECT['user'], password=CONNECT['password'],
                             database=CONNECT['database'],
                             connect_timeout=int(DB_TIMEOUT),
                             autocommit=True)
    else:
        raise db_drivers.DBError('Unknown database engine: %r' % ENGINE, 'unavailable')
    return db_drivers.DB(raw, DIALECT, ENGINE)


@contextmanager
def connection():
    """Context manager that always closes the connection, even on error."""
    db = connect()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def transaction():
    """Atomic multi-statement block: BEGIN IMMEDIATE ... COMMIT / ROLLBACK."""
    db = connect()
    try:
        db.execute('BEGIN IMMEDIATE')
        try:
            yield db
        except Exception:
            db.execute('ROLLBACK')
            raise
        db.execute('COMMIT')
    finally:
        db.close()


def init():
    """Create the schema and seed the showcase catalog. Safe to run repeatedly."""
    with connection() as db:
        if ENGINE == 'sqlite':
            # WAL and the busy timeout are SQLite's alone: the first lets a
            # reader work while a writer holds the file, the second is how long
            # a writer waits instead of failing. The server engines have their
            # own equivalents and do not want these statements.
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript(SCHEMA)
        else:
            # The DDL is written once in SQLite's spelling and translated here.
            db.executescript(db_drivers.translate_schema(SCHEMA, ENGINE))
        migrate(db)
        if db.execute('SELECT count(*) FROM products').fetchone()[0] == 0:
            db.executemany(
                'INSERT INTO products(slug,title,category,summary,description,cover,features,technologies,status,price_label) VALUES(?,?,?,?,?,?,?,?,?,?)',
                SEED_PRODUCTS,
            )


def get_settings(db):
    """Return the stored storefront settings document (complete, with defaults)."""
    import site_settings
    row = db.execute('SELECT data FROM site_settings WHERE id=1').fetchone()
    try:
        stored = json.loads(row['data']) if row else {}
    except (TypeError, ValueError):
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    return site_settings.merge(stored)


def save_settings(db, payload):
    """Persist a partial settings document over the current one."""
    import site_settings
    current = get_settings(db)
    cleaned, errors = site_settings.clean_settings(payload)
    if errors:
        return current, errors
    current.update(cleaned)
    label = json.dumps(current, ensure_ascii=False)
    db.execute(
        'INSERT INTO site_settings(id, data) VALUES(1, ?) '
        'ON CONFLICT(id) DO UPDATE SET data=excluded.data, updated_at=CURRENT_TIMESTAMP',
        (label,))
    return current, {}


def prune_sessions(db, now_iso=None):
    """Delete expired session rows. Returns the number of rows removed."""
    from datetime import datetime, timezone
    now_iso = now_iso or datetime.now(timezone.utc).isoformat(timespec='seconds')
    return db.execute('DELETE FROM sessions WHERE expires_at<=?', (now_iso,)).rowcount


def prune_audit(db, keep=20000):
    """Keep the audit log bounded so it cannot grow without limit."""
    return db.execute(
        'DELETE FROM audit_logs WHERE id NOT IN (SELECT id FROM audit_logs ORDER BY id DESC LIMIT ?)',
        (int(keep),),
    ).rowcount


def prune_admin_audit(db, current=None):
    """Rolling 30-day retention for administrative events, in UTC."""
    from datetime import datetime, timedelta, timezone
    current = current or datetime.now(timezone.utc)
    cutoff = (current - timedelta(days=30)).strftime('%Y-%m-%d %H:%M:%S')
    return db.execute("DELETE FROM audit_logs WHERE created_at<? AND (actor_role='admin' OR (actor_role='' AND actor_id IN (SELECT id FROM users WHERE role='admin')))", (cutoff,)).rowcount


if __name__ == '__main__':
    init()
    print(DB_PATH)

def now_string():
    """UTC timestamp in the same shape SQLite's CURRENT_TIMESTAMP produces."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
