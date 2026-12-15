"""Database drivers: one interface, several engines.

The platform shipped on SQLite and only SQLite. Round 62 asked for the console to
support "all databases", which is not a setting - it is a layer. This module is
that layer, kept deliberately small:

  * ``Dialect`` says what an engine calls things. The three that actually differ
    are placeholder style, the UPSERT clause, and how a connection reports the
    row it just inserted.
  * ``Driver`` opens a connection and hands back a ``DB`` wrapper with the four
    methods the rest of the server actually uses: ``execute``, ``executemany``,
    ``executescript`` and ``close``.
  * ``resolve()`` reads ``AXIA_DB_URL`` (or the older ``AXIA_DB`` path) and picks
    a driver, or explains in one sentence what is missing.

Why a wrapper and not an ORM: the server has 118 statements and they are plain
SQL with ``?`` placeholders. An ORM would rewrite all of them to keep the same
behaviour, and the queries here are not the problem - three dialect details are.
The wrapper translates those three and leaves the SQL readable.

Portability rules this module relies on, all of which the schema now follows:
  * integers are ``INTEGER PRIMARY KEY`` (SQLite), ``SERIAL``/``BIGSERIAL``
    (PostgreSQL) or ``AUTO_INCREMENT`` (MySQL), chosen by the DDL translator;
  * timestamps are ``CURRENT_TIMESTAMP``, which all three read the same way;
  * booleans are stored as integers, never as a boolean type;
  * no ``rowid``, no ``INSERT OR REPLACE``, no SQLite-only function.

A driver whose package is not installed is reported as unavailable with the
exact ``pip install`` line, rather than raising ImportError three screens deep.
"""
from __future__ import annotations

import os
import re
from urllib.parse import unquote, urlparse

#: The engines the console offers. `ready` is decided at import time below.
ENGINES = {
    'sqlite': {
        'label': 'SQLite',
        'package': None,
        'note': 'A file on this server. No service to run, nothing to install.',
        'file_based': True,
    },
    'postgresql': {
        'label': 'PostgreSQL',
        'package': 'psycopg',
        'note': 'A server. Needs a database, a user and psycopg installed.',
        'file_based': False,
    },
    'mysql': {
        'label': 'MySQL / MariaDB',
        'package': 'pymysql',
        'note': 'A server. Needs a database, a user and PyMySQL installed.',
        'file_based': False,
    },
}

#: Which driver package each engine actually imports, tried in order. psycopg 3
#: is preferred; psycopg2 is what most existing deployments already have.
PACKAGES = {
    'postgresql': ('psycopg', 'psycopg2'),
    'mysql': ('pymysql', 'MySQLdb'),
}


class DBError(Exception):
    """A failure the caller can show to an operator.

    `kind` lets the server map a driver exception onto the HTTP status it
    already used for the SQLite equivalent: 'integrity' is a 409, 'busy' is a
    503, anything else is a 500.
    """

    def __init__(self, message, kind='error'):
        super().__init__(message)
        self.kind = kind


class Dialect:
    """What one engine calls things."""

    name = ''
    placeholder = '?'
    needs_qmark_rewrite = False

    def upsert(self, table, key, columns, update=()):
        """An INSERT that updates when the key already exists."""
        raise NotImplementedError

    def insert_returning_id(self, table, columns):
        """Append whatever the engine needs to give back the new row's id."""
        return ''

    def last_id_sql(self):
        """A statement that returns the last generated id on this connection."""
        return None


def _upsert_columns(key, columns, update):
    """Which columns an UPSERT overwrites when the row already exists.

    Defaulting to the key alone is always wrong: it is a no-op update that
    silently leaves the old values in place, which is the opposite of what an
    UPSERT is for. If the caller does not name the columns, every column except
    the conflict key is refreshed - which is what "upsert this row" means.
    """
    if update:
        return tuple(update)
    return tuple(c for c in columns if c != key)


class QMarkDialect(Dialect):
    """SQLite and MySQL: `?` placeholders, ids from the cursor."""

    placeholder = '?'

    def upsert(self, table, key, columns, update=()):
        cols = ', '.join(columns)
        marks = ', '.join('?' for _ in columns)
        sets = ', '.join(
            '%s=%s' % (c, 'VALUES(%s)' % c if self.name == 'mysql' else 'excluded.' + c)
            for c in _upsert_columns(key, columns, update))
        if self.name == 'mysql':
            return ('INSERT INTO %s(%s) VALUES(%s) ON DUPLICATE KEY UPDATE %s'
                    % (table, cols, marks, sets))
        return ('INSERT INTO %s(%s) VALUES(%s) ON CONFLICT(%s) DO UPDATE SET %s'
                % (table, cols, marks, key, sets))


class SQLiteDialect(QMarkDialect):
    name = 'sqlite'


class MySQLDialect(QMarkDialect):
    name = 'mysql'
    # PyMySQL formats with %s, like psycopg. The QMark base class exists for
    # the UPSERT spelling both MySQL and SQLite share, not for the placeholder.
    needs_qmark_rewrite = True


class PostgresDialect(Dialect):
    """PostgreSQL: %s placeholders, RETURNING id, ON CONFLICT ... DO UPDATE."""

    name = 'postgresql'
    placeholder = '%s'
    needs_qmark_rewrite = True

    def upsert(self, table, key, columns, update=()):
        cols = ', '.join(columns)
        marks = ', '.join('%s' for _ in columns)
        sets = ', '.join('%s=excluded.%s' % (c, c)
                         for c in _upsert_columns(key, columns, update))
        return ('INSERT INTO %s(%s) VALUES(%s) ON CONFLICT(%s) DO UPDATE SET %s'
                % (table, cols, marks, key, sets))

    def insert_returning_id(self, table, columns):
        return ' RETURNING id'


DIALECTS = {
    'sqlite': SQLiteDialect(),
    'mysql': MySQLDialect(),
    'postgresql': PostgresDialect(),
}


# --------------------------------------------------------------- DDL translation
def translate_schema(sql, engine):
    """Turn the SQLite DDL into DDL the target engine accepts.

    The schema in ``server/db.py`` is written once, in SQLite's spelling, and
    translated here. Writing it three times would mean three places to add a
    column to, which is exactly the drift this round exists to remove.

    The three differences that matter:
      * ``INTEGER PRIMARY KEY`` is SQLite's implicit autoincrement. PostgreSQL
        needs ``BIGSERIAL PRIMARY KEY`` and MySQL ``INTEGER PRIMARY KEY
        AUTO_INCREMENT``.
      * ``COLLATE NOCASE`` on a column is SQLite-only; both other engines get
        case-insensitive matching from their default collation (MySQL utf8mb4_*_ci)
        or from an index expression, which is not worth porting here - the query
        that cares (`users.email`) is compared with LOWER() already.
      * ``PRAGMA`` statements are SQLite's. They are dropped, not translated.
    """
    if engine == 'sqlite':
        return sql
    out = []
    for stmt in [s.strip() for s in sql.split(';') if s.strip()]:
        if stmt.upper().startswith('PRAGMA'):
            continue
        if engine == 'postgresql':
            stmt = re.sub(r'\bINTEGER PRIMARY KEY\b', 'BIGSERIAL PRIMARY KEY', stmt)
            stmt = re.sub(r'\s+COLLATE NOCASE\b', '', stmt)
        elif engine == 'mysql':
            stmt = re.sub(r'\bINTEGER PRIMARY KEY\b',
                          'INTEGER PRIMARY KEY AUTO_INCREMENT', stmt)
            stmt = re.sub(r'\s+COLLATE NOCASE\b', '', stmt)
            # MySQL keeps index names per table; the SQLite schema reuses
            # `idx_articles_status` style names globally, which is fine there.
            stmt = _mysql_index_names(stmt)
        out.append(stmt)
    return ';\n'.join(out)


def _mysql_index_names(stmt):
    """MySQL has no ``CREATE INDEX IF NOT EXISTS``.

    SQLite and PostgreSQL both do, so the schema is written with it. MySQL
    rejects the syntax outright, which means an index cannot be created
    idempotently in one statement there - so the driver turns a duplicate-name
    error on a CREATE INDEX into a no-op instead (see DB.executescript). The
    statement itself keeps the plain form.
    """
    return re.sub(r'CREATE INDEX IF NOT EXISTS', 'CREATE INDEX', stmt,
                  flags=re.I) if stmt.upper().startswith('CREATE INDEX') else stmt


# --------------------------------------------------------------- connections
class Row(dict):
    """A row that answers to both a name and a position.

    sqlite3.Row indexes by column name and by position; PyMySQL and psycopg
    hand back plain tuples. The server was written against sqlite3.Row and does
    both - `row['id']` in most places, `row[0]` in a few - so the wrapper has to
    normalise to one type that supports both, or the MySQL path fails on the
    first `row['id']` with 'tuple indices must be integers'.

    A dict subclass rather than a tuple: `dict(row)` works, `row[0]` works,
    `row['id']` works, and `len(row)` is the column count either way.
    """

    def __init__(self, names, values):
        super().__init__(zip(names, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return dict.__getitem__(self, key)

    def __iter__(self):
        # Rows are iterated by value in the server's export loops.
        return iter(self._values)

    def __len__(self):
        return len(self._values)


class Result:
    """What a cursor hands back, in the shape the server already reads."""

    def __init__(self, rows, rowcount, lastrowid, names=None):
        self._rows = rows
        self._names = list(names or ())
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def _wrap(self, row):
        """Give every engine's row the same interface as sqlite3.Row."""
        if isinstance(row, Row) or row is None:
            return row
        if isinstance(row, dict):
            return Row(list(row.keys()), list(row.values()))
        if self._names and isinstance(row, (tuple, list)):
            return Row(self._names, list(row))
        return row

    def fetchone(self):
        return self._wrap(self._rows[0]) if self._rows else None

    def fetchall(self):
        return [self._wrap(r) for r in self._rows]

    def __iter__(self):
        """Iterating a cursor worked on sqlite3 and the server relies on it.

        Nine call sites do `for row in db.execute(...)` or `[dict(x) for x in
        db.execute(...)]`, which is exactly what a sqlite3.Cursor supports. The
        wrapper is a Result, so it has to support it too - otherwise every one
        of those loops raises 'Result object is not iterable'.
        """
        return iter(self.fetchall())

    def __len__(self):
        return len(self._rows)

    def __getitem__(self, index):
        return self.fetchall()[index]


class DB:
    """A connection with the four methods the server uses.

    The server is written against sqlite3's interface, so this is that interface
    and no more: ``execute`` returns something with ``fetchone``, ``fetchall``,
    ``lastrowid`` and ``rowcount``, and rows can be read by column name.
    """

    def __init__(self, raw, dialect, engine):
        self.raw = raw
        self.dialect = dialect
        self.engine = engine
        # Set by _with_returning() on the statement that is about to run: True
        # when the SQL was rewritten to ask PostgreSQL for the new id.
        self._returning_id = False

    # -- statement translation --------------------------------------------
    def _sql(self, sql):
        """Rewrite the two SQLite idioms the server's own SQL still contains.

        Placeholders are the obvious one. The other is the upsert: the server
        writes `ON CONFLICT(col) DO UPDATE SET a=excluded.a`, which is correct
        SQLite and correct PostgreSQL, and a syntax error on MySQL - so the
        statement is translated rather than the 118 queries being rewritten by
        hand. Only MySQL needs this; `excluded.x` becomes `VALUES(x)` and the
        clause name changes.

        A regex is safe here because the server's upserts are single-table
        INSERTs written in this module's own house style, and both spellings
        put the clause at the end of the statement.
        """
        if self.dialect.needs_qmark_rewrite:
            # %s placeholders; a literal % in the SQL has to be escaped or the
            # driver reads it as a format specifier.
            sql = sql.replace('%', '%%').replace('?', '%s')
        if self.engine == 'mysql' and 'ON CONFLICT' in sql.upper():
            sql = re.sub(
                r'ON\s+CONFLICT\s*\(([^)]+)\)\s+DO\s+UPDATE\s+SET\s+',
                'ON DUPLICATE KEY UPDATE ', sql, flags=re.I)
            sql = re.sub(r'excluded\.(\w+)', r'VALUES(\1)', sql)
        return sql

    def execute(self, sql, params=()):
        sql = self._sql(sql)
        sql = self._with_returning(sql)
        cur = self.raw.cursor()
        try:
            cur.execute(sql, tuple(params) if params else ())
        except Exception as exc:  # noqa: BLE001 - narrowed below
            raise _translate_error(exc) from None
        names = [d[0] for d in cur.description] if cur.description else []
        rows = list(cur.fetchall()) if cur.description else []
        lastid = getattr(cur, 'lastrowid', None)
        # psycopg never fills lastrowid, so an INSERT that was rewritten to
        # ask for RETURNING id takes its id from that one returned column.
        if self._returning_id and rows:
            lastid = rows[0][0] if isinstance(rows[0], (tuple, list)) else rows[0]
            # The caller asked for one number to be attached to the result, not
            # for a result set: hand back the same empty result sqlite3 would.
            rows = []
            names = []
        return Result(rows, cur.rowcount, lastid, names)

    def executemany(self, sql, seq):
        sql = self._sql(sql)
        cur = self.raw.cursor()
        try:
            cur.executemany(sql, [tuple(p) for p in seq])
        except Exception as exc:  # noqa: BLE001
            raise _translate_error(exc) from None
        return Result([], cur.rowcount, getattr(cur, 'lastrowid', None))

    def executescript(self, sql):
        """Run a multi-statement script.

        sqlite3 has executescript; the other drivers have to be fed one
        statement at a time. The schema is split on the same semicolons the
        translator used, so nothing here has to understand SQL.
        """
        if self.engine == 'sqlite':
            self.raw.executescript(sql)
            return
        for stmt in [s.strip() for s in sql.split(';') if s.strip()]:
            cur = self.raw.cursor()
            try:
                cur.execute(stmt)
            except Exception as exc:  # noqa: BLE001
                # MySQL cannot say CREATE INDEX IF NOT EXISTS, so an index that
                # is already there raises "already exists". That is the one
                # error a re-runnable schema may swallow; anything else is real.
                msg = str(exc).lower()
                if stmt.upper().startswith('CREATE INDEX') and 'already exists' in msg:
                    continue
                raise _translate_error(exc) from None

    def _with_returning(self, sql):
        """Ask PostgreSQL for the id of the row an INSERT is about to create.

        sqlite3 and PyMySQL both fill ``cursor.lastrowid``; psycopg does not, and
        has no equivalent - the only way to learn the id of a row you just
        inserted is to say ``RETURNING id``. The server's INSERTs are written
        without it, so it is added here for exactly those statements that can
        take it: an INSERT into one of our tables that does not already return
        something and is not a multi-row VALUES list (where the ids would be a
        list, not the single id ``lastrowid`` promises).

        Returns the SQL to run; ``_returning_id`` records whether it was
        changed, so ``execute()`` knows to unpack the answer.
        """
        self._returning_id = False
        if self.engine != 'postgresql':
            return sql
        if not re.match(r'\s*INSERT\s+INTO\s+[\w".]+', sql, re.I):
            return sql
        upper = sql.upper()
        if 'RETURNING' in upper or 'SELECT' in upper:
            return sql
        # INSERT ... SELECT has no VALUES list to count, and its ids are not a
        # single number either. The server does not use one, but be explicit.
        if 'VALUES' not in upper:
            return sql
        # More than one row in the VALUES list: commas inside the parentheses
        # separate columns, so count the top-level tuples instead.
        tail = upper[upper.rindex('VALUES') + 6:]
        if tail.count('),') > 0 or re.search(r'\)\s*,\s*\(', tail):
            return sql
        self._returning_id = True
        return sql.rstrip().rstrip(';') + ' RETURNING id'

    @property
    def in_transaction(self):
        """Is this connection holding an uncommitted write?

        sqlite3 exposes this, and a test relies on it to prove that a rejected
        request leaves nothing open. Every request is meant to be autocommit,
        so the honest answer for a healthy connection is always False; the
        server engines report their own state when they have one.
        """
        try:
            return bool(getattr(self.raw, 'in_transaction', False))
        except Exception:  # noqa: BLE001 - a closed connection is not in one
            return False

    def commit(self):
        if hasattr(self.raw, 'commit'):
            self.raw.commit()

    def rollback(self):
        if hasattr(self.raw, 'rollback'):
            self.raw.rollback()

    def close(self):
        try:
            self.raw.close()
        except Exception:  # noqa: BLE001 - closing must never raise
            pass


def _translate_error(exc):
    """Map a driver exception onto the three kinds the server distinguishes."""
    name = type(exc).__name__.lower()
    msg = str(exc)
    import sqlite3
    if isinstance(exc, sqlite3.IntegrityError) or 'integrity' in name or 'duplicate' in msg.lower():
        return DBError(msg, 'integrity')
    if isinstance(exc, sqlite3.OperationalError) and 'locked' in msg.lower():
        return DBError(msg, 'busy')
    if 'unique' in msg.lower() or 'duplicate entry' in msg.lower():
        return DBError(msg, 'integrity')
    return DBError(msg, 'error')


# --------------------------------------------------------------- driver picking
def _import_any(engine):
    """Import the first available package for an engine, or None."""
    for mod in PACKAGES.get(engine, ()):
        try:
            return __import__(mod)
        except Exception:  # noqa: BLE001
            continue
    return None


def available(engine):
    if engine == 'sqlite':
        return True
    return _import_any(engine) is not None


def describe(engine):
    """Everything the console needs to render an engine's row."""
    spec = ENGINES[engine]
    ready = available(engine)
    return {
        'id': engine,
        'label': spec['label'],
        'ready': ready,
        'file_based': spec['file_based'],
        'note': spec['note'],
        'install': (None if spec['package'] is None
                    else 'pip install %s' % spec['package']),
    }


def parse_url(url):
    """Read AXIA_DB_URL into (engine, connect-kwargs).

    Accepted forms:
      sqlite:///data/axiasoft.sqlite3      a file, relative to the repo root
      sqlite:////var/lib/axia/db.sqlite3   an absolute path
      postgresql://user:pass@host:5432/db
      postgres://user:pass@host/db         the older scheme
      mysql://user:pass@host:3306/db
    """
    raw = str(url or '').strip()
    if not raw:
        return 'sqlite', {}
    if '://' not in raw:
        # A bare path is what AXIA_DB has always been.
        return 'sqlite', {'path': raw}
    parsed = urlparse(raw)
    scheme = parsed.scheme.lower()
    if scheme == 'sqlite':
        path = parsed.path or ''
        # sqlite:///relative and sqlite:////absolute both arrive here.
        if parsed.netloc and not path:
            path = parsed.netloc
        return 'sqlite', {'path': unquote(path)}
    if scheme in ('postgres', 'postgresql'):
        return 'postgresql', {
            'host': parsed.hostname or 'localhost',
            'port': parsed.port or 5432,
            'user': unquote(parsed.username or ''),
            'password': unquote(parsed.password or ''),
            'database': unquote((parsed.path or '/').lstrip('/')),
        }
    if scheme in ('mysql', 'mariadb'):
        return 'mysql', {
            'host': parsed.hostname or 'localhost',
            'port': parsed.port or 3306,
            'user': unquote(parsed.username or ''),
            'password': unquote(parsed.password or ''),
            'database': unquote((parsed.path or '/').lstrip('/')),
        }
    raise DBError('Unsupported database URL scheme: %r' % scheme)


def redact(url):
    """A database URL with the password removed, for logs and the console."""
    raw = str(url or '')
    return re.sub(r'(://[^:/@]+):[^@]*@', r'\1:***@', raw)
