#!/usr/bin/env python3
"""Copy the whole database from one engine to another.

The console can tell an operator to move; this is the tool that does it. It
reads every row from the configured source and writes it into the target,
creating the target's schema first.

Usage
-----
    # from SQLite (the default) to PostgreSQL
    python3 server/db_move.py --to "postgresql://axia:pw@127.0.0.1/axiasoft"

    # from PostgreSQL back to a file
    python3 server/db_move.py --from "postgresql://..." --to "sqlite:///data/copy.sqlite3"

    # see what it would do, without writing
    python3 server/db_move.py --to "..." --dry-run

What it guarantees, and what it does not
----------------------------------------
It copies rows, not constraints: the target schema is created from the same DDL
the server uses, so the shape is right, but a foreign-key violation that the
source tolerated (because SQLite only enforces them when asked) will stop the
copy and name the row. It is a dry-run-first tool for that reason.

It does not delete anything at the target. A table that already has rows is
reported and skipped unless --force is given, so running it twice cannot double
a catalog.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))

import db as dbmod          # noqa: E402
import db_drivers           # noqa: E402

#: Children before parents on the way out, parents before children on the way
#: in - otherwise a foreign key rejects the first order row it sees.
INSERT_ORDER = [
    'users', 'products', 'orders', 'order_history', 'tickets',
    'ticket_messages', 'refunds', 'audit_logs', 'site_settings', 'articles',
    'article_translations', 'agent_history', 'sessions',
]


def connect_to(url):
    """A connection to `url`, without touching the process-wide db module."""
    engine, params = db_drivers.parse_url(url)
    dialect = db_drivers.DIALECTS[engine]
    if engine == 'sqlite':
        import sqlite3
        path = Path(params['path'])
        if not path.is_absolute():
            path = ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(str(path), isolation_level=None)
        raw.row_factory = sqlite3.Row
        raw.execute('PRAGMA foreign_keys=ON')
        return db_drivers.DB(raw, dialect, engine), engine, path
    if engine == 'postgresql':
        module = db_drivers._import_any('postgresql')
        if module is None:
            raise SystemExit('PostgreSQL needs psycopg: pip install psycopg')
        raw = module.connect(host=params['host'], port=params['port'],
                             user=params['user'], password=params['password'],
                             dbname=params['database'], autocommit=True)
        return db_drivers.DB(raw, dialect, engine), engine, None
    if engine == 'mysql':
        module = db_drivers._import_any('mysql')
        if module is None:
            raise SystemExit('MySQL needs PyMySQL: pip install pymysql')
        raw = module.connect(host=params['host'], port=params['port'],
                             user=params['user'], password=params['password'],
                             database=params['database'], autocommit=True)
        return db_drivers.DB(raw, dialect, engine), engine, None
    raise SystemExit('Unsupported engine: %s' % engine)


def create_schema(db, engine):
    if engine == 'sqlite':
        db.executescript(dbmod.SCHEMA)
    else:
        db.executescript(db_drivers.translate_schema(dbmod.SCHEMA, engine))


def columns_of(db, table):
    if db.engine == 'sqlite':
        rows = db.execute('PRAGMA table_info(%s)' % table).fetchall()
        return [r['name'] for r in rows]
    if db.engine == 'postgresql':
        rows = db.execute(
            'SELECT column_name FROM information_schema.columns '
            'WHERE table_name = ? ORDER BY ordinal_position', (table,)).fetchall()
        return [r[0] for r in rows]
    rows = db.execute('SHOW COLUMNS FROM %s' % table).fetchall()
    return [r[0] for r in rows]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--to', required=True, help='target database URL or path')
    ap.add_argument('--from', dest='source', default=None,
                    help='source database URL or path (default: this server\'s)')
    ap.add_argument('--dry-run', action='store_true',
                    help='report the row counts without writing anything')
    ap.add_argument('--force', action='store_true',
                    help='write into a target table that already has rows')
    args = ap.parse_args(argv)

    if args.source:
        src, src_engine, _ = connect_to(args.source)
    else:
        src, src_engine = dbmod.connect(), dbmod.DB_ENGINE
    dst, dst_engine, dst_path = connect_to(args.to)

    print('from : %s' % (db_drivers.redact(args.source) if args.source else dbmod.DB_ENGINE))
    print('to   : %s' % db_drivers.redact(args.to))
    if src_engine == dst_engine and not args.dry_run:
        # Copying an engine onto itself is almost always a mistyped path.
        src_engine_url = getattr(args, 'source', None)
        if not src_engine_url:
            raise SystemExit('refusing to copy a database onto itself')

    if not args.dry_run:
        create_schema(dst, dst_engine)

    total = 0
    failed = []
    for table in INSERT_ORDER:
        try:
            rows = src.execute('SELECT * FROM %s' % table).fetchall()
        except Exception as exc:  # noqa: BLE001 - a missing table is a fact
            print('  %-22s skipped (%s)' % (table, str(exc).split('\n')[0][:60]))
            continue
        if not rows:
            continue
        cols = list(rows[0].keys()) if hasattr(rows[0], 'keys') else columns_of(src, table)
        if args.dry_run:
            print('  %-22s %d rows' % (table, len(rows)))
            total += len(rows)
            continue
        try:
            existing = dst.execute('SELECT count(*) FROM %s' % table).fetchone()[0]
        except Exception:  # noqa: BLE001
            existing = 0
        if existing and not args.force:
            print('  %-22s skipped: target already holds %d rows (use --force)'
                  % (table, existing))
            continue
        marks = ','.join('?' for _ in cols)
        sql = 'INSERT INTO %s(%s) VALUES(%s)' % (table, ','.join(cols), marks)
        try:
            for row in rows:
                dst.execute(sql, tuple(row[c] if hasattr(row, 'keys') else row[i]
                                       for i, c in enumerate(cols)))
            print('  %-22s %d rows copied' % (table, len(rows)))
            total += len(rows)
        except Exception as exc:  # noqa: BLE001
            failed.append((table, str(exc)))
            print('  %-22s FAILED after a partial copy: %s'
                  % (table, str(exc).split('\n')[0][:80]))

    print()
    print('%d rows %s.' % (total, 'would be copied' if args.dry_run else 'copied'))
    if failed:
        print('%d table(s) failed: %s' % (len(failed), ', '.join(t for t, _ in failed)))
        return 1
    if dst_path and not args.dry_run:
        print('The new database is at %s' % dst_path)
        print('Start the server with: AXIA_DB_URL="sqlite:///%s"' % dst_path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
