"""What the console's Database panel reads and writes.

Two questions an operator has, and this module answers both without pretending
to more than it can:

  * "What am I running on, and is it healthy?" - engine, version, size, row
    counts per table, and whether every table the code expects is present.
  * "Can I switch engines?" - which engines this server can actually reach, and
    what it would take to move.

The second one is deliberately not a dropdown that rewrites the live
connection. Changing the database a running process is using means a new
configuration, a schema, and a copy of the data; doing that from a form would
either lose the data or produce a half-migrated database, and a shop should not
be able to do that by mis-clicking a select box. So the panel reports the state
and writes the copy-pasteable command; the switch itself is a restart with a new
AXIA_DB_URL, and `server/db_move.py` is the copy.
"""
from __future__ import annotations

import db_drivers


def _table_names(db):
    """Every table in the current schema, on whichever engine."""
    engine = db.engine
    if engine == 'sqlite':
        rows = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        return [r[0] for r in rows]
    if engine == 'postgresql':
        rows = db.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='public' AND table_type='BASE TABLE' "
            "ORDER BY table_name").fetchall()
        return [r[0] for r in rows]
    rows = db.execute('SHOW TABLES').fetchall()
    return sorted(r[0] for r in rows)


def row_counts(db, tables):
    """Row count per table, and the total.

    A count(*) per table is a full scan; on a small installation that is
    nothing, and on a large one it is the number an operator opened this page
    to see. A table that fails to count (a half-created schema) reports None
    rather than hiding the failure behind a zero.
    """
    counts = {}
    for table in tables:
        try:
            counts[table] = int(db.execute('SELECT count(*) FROM %s' % table).fetchone()[0])
        except Exception:  # noqa: BLE001
            counts[table] = None
    return counts


def expected_tables():
    """The tables the server's own code reads.

    Listed here rather than imported from the schema text so this module can be
    read on its own, and so a missing table is a visible list on the panel
    instead of an exception on the first request that touches it.
    """
    return [
        'users', 'sessions', 'products', 'orders', 'order_history', 'tickets',
        'refunds', 'ticket_messages', 'audit_logs', 'site_settings', 'articles',
        'article_translations', 'agent_history',
    ]


def status(database):
    """The whole panel in one JSON document."""
    import db as db_mod

    engines = []
    for name in db_drivers.ENGINES:
        info = db_drivers.describe(name)
        info['current'] = (name == db_mod.DB_ENGINE)
        engines.append(info)

    doc = {
        'engine': db_mod.DB_ENGINE,
        'engine_label': db_drivers.ENGINES[db_mod.DB_ENGINE]['label'],
        'dialect': db_mod.DIALECT.name,
        'url': db_drivers.redact(db_mod.DB_URL) if db_mod.DB_URL else '',
        'file_based': db_mod.DB_ENGINE == 'sqlite',
        'path': str(db_mod.DB_PATH) if db_mod.DB_PATH else None,
        'engines': engines,
        'ok': False,
        'tables': [],
        'counts': {},
        'missing': [],
        'size_bytes': None,
        'version': None,
        'error': '',
    }

    try:
        with db_mod.connection() as db:
            doc['version'] = _version(db)
            tables = _table_names(db)
            doc['tables'] = tables
            doc['counts'] = row_counts(db, tables)
            doc['missing'] = [t for t in expected_tables() if t not in tables]
            doc['ok'] = not doc['missing'] and all(
                v is not None for v in doc['counts'].values())
    except Exception as exc:  # noqa: BLE001 - the panel's job is to show this
        doc['error'] = str(exc)
        return doc

    if db_mod.DB_PATH is not None:
        try:
            doc['size_bytes'] = db_mod.DB_PATH.stat().st_size
        except OSError:
            doc['size_bytes'] = None
    return doc


def _version(db):
    """The engine's own version string."""
    engine = db.engine
    try:
        if engine == 'sqlite':
            return 'SQLite ' + str(db.execute('SELECT sqlite_version() AS v').fetchone()[0])
        if engine == 'postgresql':
            return 'PostgreSQL ' + str(db.execute('SELECT version() AS v').fetchone()[0]).split()[1]
        return 'MySQL ' + str(db.execute('SELECT VERSION() AS v').fetchone()[0])
    except Exception:  # noqa: BLE001
        return None


def switch_instructions(engine, database):
    """What an operator does to move this installation to another engine.

    Returned as text for the panel to show, not executed. Two of the three
    steps are ones a shop has to decide (where its database lives, who owns the
    user); only the copy is mechanical, and that is `db_move.py`.
    """
    if engine == database:
        return {'already': True, 'engine': engine, 'steps': []}
    spec = db_drivers.ENGINES.get(engine)
    if not spec:
        return {'already': False, 'engine': engine,
                'steps': ['Unknown engine: %s' % engine]}
    if engine == 'sqlite':
        url = 'sqlite:///data/axiasoft.sqlite3'
    elif engine == 'postgresql':
        url = 'postgresql://axia:PASSWORD@127.0.0.1:5432/axiasoft'
    elif engine == 'mysql':
        url = 'mysql://axia:PASSWORD@127.0.0.1:3306/axiasoft'
    else:
        url = ''
    steps = []
    if spec['package']:
        steps.append('1. On the server: %s' % ('pip install %s' % spec['package']))
    steps.append('2. Create an empty database and a user that can write to it.')
    steps.append('3. Copy the data: python3 server/db_move.py --to "%s"' % url)
    steps.append('4. Start the server with AXIA_DB_URL="%s"' % url)
    if spec['package']:
        steps.append('   (the schema is created automatically on first start)')
    return {'already': False, 'engine': engine, 'steps': steps, 'url': url,
            'ready': db_drivers.available(engine)}
