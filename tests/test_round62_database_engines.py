"""Round 62, part 3: more than one database engine.

The platform shipped on SQLite and only SQLite: 118 raw statements, an
`isolation_level=None` connection, and PRAGMA calls in the schema. "Support all
databases" is therefore a layer, not a setting, and this module tests the layer
rather than the wish.

What is proved here, in order of how much it matters:

  1. The default path is unchanged. Every existing deployment is on SQLite and
     every test in the suite runs against it; if this module broke that, the
     other 1100 tests would say so first.
  2. The dialect differences are real and are translated, not assumed away:
     placeholders, UPSERT spelling, last-insert-id, DDL.
  3. An engine whose driver is missing is reported as unavailable with the
     install line, not as a traceback three screens deep.
  4. A live MySQL-protocol server, when one is running, is driven end to end:
     connect, create the schema, insert, upsert, introspect, count. That is the
     only test here that talks to a socket, and it skips itself when the server
     is not up rather than pretending to have passed.
"""
import os
import re
import socket
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'server'))

import db_drivers  # noqa: E402


def mysql_test_server():
    """(host, port) of the optional live MySQL-protocol server, or None."""
    port = int(os.environ.get('AXIA_TEST_MYSQL_PORT') or 0)
    if not port:
        return None
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.4):
            return ('127.0.0.1', port)
    except OSError:
        return None


class TheSqlitePathIsUnchanged(unittest.TestCase):
    """The engine every existing installation runs on must not have moved."""

    def test_sqlite_is_still_the_default(self):
        code = ('import db;print(db.DB_ENGINE)')
        out = subprocess.run([sys.executable, '-c', code], cwd=str(ROOT / 'server'),
                             capture_output=True, text=True,
                             env={**os.environ, 'AXIA_DB_URL': ''})
        self.assertEqual(out.stdout.strip(), 'sqlite', out.stderr)

    def test_a_bare_path_still_means_sqlite(self):
        engine, params = db_drivers.parse_url('/var/lib/axia/db.sqlite3')
        self.assertEqual(engine, 'sqlite')
        self.assertEqual(params['path'], '/var/lib/axia/db.sqlite3')

    def test_the_old_env_var_still_works(self):
        """AXIA_DB predates this round and is in every deployment note."""
        code = 'import db;print(db.DB_ENGINE, db.DB_PATH.name)'
        out = subprocess.run([sys.executable, '-c', code], cwd=str(ROOT / 'server'),
                             capture_output=True, text=True,
                             env={**os.environ, 'AXIA_DB_URL': '',
                                  'AXIA_DB': '/tmp/round62_env_check.sqlite3'})
        self.assertEqual(out.stdout.strip(), 'sqlite round62_env_check.sqlite3', out.stderr)

    def test_a_full_url_selects_the_engine(self):
        engine, params = db_drivers.parse_url(
            'postgresql://axia:s3cret@db.host:5433/shop')
        self.assertEqual(engine, 'postgresql')
        self.assertEqual(params['host'], 'db.host')
        self.assertEqual(params['port'], 5433)
        self.assertEqual(params['database'], 'shop')
        self.assertEqual(params['user'], 'axia')
        self.assertEqual(params['password'], 's3cret')

    def test_the_mysql_scheme_is_understood(self):
        engine, params = db_drivers.parse_url('mysql://u:p@127.0.0.1:3306/axiasoft')
        self.assertEqual(engine, 'mysql')
        self.assertEqual(params['port'], 3306)

    def test_an_unknown_scheme_is_refused_with_a_message(self):
        with self.assertRaises(db_drivers.DBError) as ctx:
            db_drivers.parse_url('mongodb://host/db')
        self.assertIn('mongodb', str(ctx.exception))

    def test_a_password_is_redacted(self):
        url = 'postgresql://axia:hunter2@db.host/shop'
        redacted = db_drivers.redact(url)
        self.assertNotIn('hunter2', redacted)
        self.assertIn('axia', redacted)
        self.assertIn('db.host', redacted)


class TheDialectsSayDifferentThings(unittest.TestCase):
    """The three statements that actually differ between the engines."""

    def test_placeholders(self):
        self.assertEqual(db_drivers.DIALECTS['sqlite'].placeholder, '?')
        self.assertEqual(db_drivers.DIALECTS['mysql'].placeholder, '?')
        # PostgreSQL's driver only wants %s, even though the SQL is written
        # with ? like the others.
        self.assertEqual(db_drivers.DIALECTS['postgresql'].placeholder, '%s')
        self.assertTrue(db_drivers.DIALECTS['postgresql'].needs_qmark_rewrite)
        self.assertTrue(db_drivers.DIALECTS['mysql'].needs_qmark_rewrite)

    def test_each_engine_has_its_own_upsert_spelling(self):
        cols = ('id', 'data')
        sqlite = db_drivers.DIALECTS['sqlite'].upsert('t', 'id', cols)
        pg = db_drivers.DIALECTS['postgresql'].upsert('t', 'id', cols)
        my = db_drivers.DIALECTS['mysql'].upsert('t', 'id', cols)
        self.assertIn('ON CONFLICT(id) DO UPDATE SET', sqlite)
        self.assertIn('excluded.data', sqlite)
        self.assertIn('ON CONFLICT(id) DO UPDATE SET', pg)
        self.assertIn('ON DUPLICATE KEY UPDATE', my)
        self.assertIn('VALUES(data)', my)
        self.assertNotIn('ON CONFLICT', my)

    def test_the_placeholders_in_an_upsert_match_the_engine(self):
        cols = ('id', 'a', 'b')
        self.assertEqual(db_drivers.DIALECTS['sqlite'].upsert('t', 'id', cols).count('?'), 3)
        self.assertEqual(db_drivers.DIALECTS['postgresql'].upsert('t', 'id', cols).count('%s'), 3)


class TheSchemaIsTranslatedNotDuplicated(unittest.TestCase):
    """One DDL, three engines. Three copies would drift."""

    def setUp(self):
        code = 'import db;print(db.SCHEMA)'
        self.schema = subprocess.run(
            [sys.executable, '-c', code], cwd=str(ROOT / 'server'),
            capture_output=True, text=True,
            env={**os.environ, 'AXIA_DB_URL': ''}).stdout

    def test_sqlite_gets_its_own_ddl_untouched(self):
        self.assertEqual(db_drivers.translate_schema(self.schema, 'sqlite'), self.schema)

    def test_postgresql_gets_a_serial_primary_key(self):
        out = db_drivers.translate_schema(self.schema, 'postgresql')
        self.assertNotIn('INTEGER PRIMARY KEY', out)
        self.assertIn('BIGSERIAL PRIMARY KEY', out)

    def test_mysql_gets_auto_increment(self):
        out = db_drivers.translate_schema(self.schema, 'mysql')
        self.assertIn('INTEGER PRIMARY KEY AUTO_INCREMENT', out)

    def test_pragmas_are_dropped_for_engines_that_have_none(self):
        for engine in ('mysql', 'postgresql'):
            out = db_drivers.translate_schema(self.schema, engine)
            self.assertNotIn('PRAGMA', out.upper(),
                             f'{engine} would choke on a PRAGMA')

    def test_collate_nocase_is_dropped(self):
        """SQLite-only. MySQL's default collation is already case-insensitive
        and PostgreSQL compares with LOWER() where it matters."""
        for engine in ('mysql', 'postgresql'):
            self.assertNotIn('COLLATE NOCASE',
                             db_drivers.translate_schema(self.schema, engine))

    def test_every_table_survives_the_translation(self):
        tables = set(re.findall(r'CREATE TABLE IF NOT EXISTS (\w+)', self.schema))
        self.assertGreaterEqual(len(tables), 13)
        for engine in ('mysql', 'postgresql'):
            out = set(re.findall(r'CREATE TABLE IF NOT EXISTS (\w+)',
                                 db_drivers.translate_schema(self.schema, engine)))
            self.assertEqual(out, tables, f'{engine} lost a table in translation')

    def test_every_create_statement_survives(self):
        """A translator that silently drops a statement is a translator that
        silently drops a table.

        PRAGMAs are expected to go - they are SQLite's session settings and the
        other engines have their own - so the count that matters is the
        CREATEs, not the total.
        """
        def creates(sql):
            return [s.strip() for s in sql.split(';') if s.strip().upper().startswith('CREATE')]

        base = creates(self.schema)
        self.assertGreaterEqual(len(base), 19, 'the schema lost statements before translation')
        for engine in ('mysql', 'postgresql'):
            out = creates(db_drivers.translate_schema(self.schema, engine))
            self.assertEqual(len(out), len(base),
                             f'{engine} has a different number of CREATE statements')


class AMissingDriverIsExplained(unittest.TestCase):
    """An engine nobody installed is a sentence, not an ImportError."""

    def test_engines_are_described_in_full(self):
        for engine in db_drivers.ENGINES:
            info = db_drivers.describe(engine)
            for key in ('id', 'label', 'ready', 'note', 'install'):
                self.assertIn(key, info)
            self.assertIsInstance(info['ready'], bool)

    def test_sqlite_is_always_ready(self):
        self.assertTrue(db_drivers.describe('sqlite')['ready'])
        self.assertIsNone(db_drivers.describe('sqlite')['install'],
                          'SQLite is in the standard library')

    def test_a_server_engine_names_its_install_line(self):
        for engine in ('postgresql', 'mysql'):
            info = db_drivers.describe(engine)
            self.assertTrue(info['install'].startswith('pip install '),
                            f'{engine} does not say how to install it')

    def test_availability_is_answered_without_importing(self):
        """The panel asks on every page load; asking must not raise."""
        for engine in db_drivers.ENGINES:
            self.assertIn(db_drivers.available(engine), (True, False))


class TheConsoleCanSayWhatItRunsOn(unittest.TestCase):
    """The panel's payload, produced for real against a temporary database."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path('/tmp/round62_db_console.sqlite3')
        if cls.tmp.exists():
            cls.tmp.unlink()
        code = ('import db,db_console,json;db.init();d=db_console.status(db);'
                'print(json.dumps(d))')
        cls.out = subprocess.run(
            [sys.executable, '-c', code], cwd=str(ROOT / 'server'),
            capture_output=True, text=True,
            env={**os.environ, 'AXIA_DB_URL': '', 'AXIA_DB': str(cls.tmp)})
        import json
        cls.status = json.loads(cls.out.stdout) if cls.out.returncode == 0 else {}

    def test_the_probe_ran(self):
        self.assertTrue(self.status, self.out.stderr)

    def test_it_names_the_engine(self):
        self.assertEqual(self.status['engine'], 'sqlite')
        self.assertEqual(self.status['engine_label'], 'SQLite')
        self.assertIn('SQLite', self.status['version'])

    def test_it_lists_every_table_with_a_count(self):
        self.assertEqual(self.status['missing'], [],
                         'the schema did not create every table it promises')
        self.assertEqual(len(self.status['tables']), 13)
        for table in self.status['tables']:
            self.assertIsNotNone(self.status['counts'][table],
                                 f'{table} could not be counted')

    def test_it_reports_the_file_size(self):
        self.assertTrue(self.status['file_based'])
        self.assertGreater(self.status['size_bytes'] or 0, 0)

    def test_it_says_whether_every_engine_is_reachable(self):
        ids = {e['id'] for e in self.status['engines']}
        self.assertEqual(ids, set(db_drivers.ENGINES))
        current = [e for e in self.status['engines'] if e['current']]
        self.assertEqual(len(current), 1, 'exactly one engine can be in use')
        self.assertEqual(current[0]['id'], 'sqlite')

    def test_moving_engines_is_written_out_not_offered_as_a_button(self):
        code = ('import db_console,json;print(json.dumps('
                'db_console.switch_instructions("postgresql","sqlite")))')
        out = subprocess.run([sys.executable, '-c', code], cwd=str(ROOT / 'server'),
                             capture_output=True, text=True,
                             env={**os.environ, 'AXIA_DB_URL': ''})
        import json
        doc = json.loads(out.stdout)
        self.assertFalse(doc['already'])
        text = ' '.join(doc['steps'])
        self.assertIn('db_move.py', text, 'the copy step is the whole point')
        self.assertIn('AXIA_DB_URL', text, 'the restart step is the other half')

    def test_asking_for_the_engine_already_in_use_says_so(self):
        code = ('import db_console,json;print(json.dumps('
                'db_console.switch_instructions("sqlite","sqlite")))')
        out = subprocess.run([sys.executable, '-c', code], cwd=str(ROOT / 'server'),
                             capture_output=True, text=True,
                             env={**os.environ, 'AXIA_DB_URL': ''})
        import json
        self.assertTrue(json.loads(out.stdout)['already'])


class PostgresFindsTheRowItJustInserted(unittest.TestCase):
    """sqlite3 and PyMySQL fill ``cursor.lastrowid`` after an INSERT; psycopg
    does not, and has no equivalent - the id has to be asked for with RETURNING.

    The server's own SQL never says RETURNING, so the driver adds it. These
    tests use a stand-in cursor with psycopg's shape (no lastrowid, description
    only on statements that return rows) because there is no PostgreSQL server
    in this sandbox; what they pin down is the rewrite rule, which is where the
    bugs would be. A wrong rule here means every new product, order and article
    is created with the id of nothing.
    """

    class Cursor:
        def __init__(self):
            self.description = None
            self.rowcount = 0
            self.lastrowid = None
            self.seen = []
            self._rows = []

        def execute(self, sql, params=()):
            self.seen.append(sql)
            if 'RETURNING' in sql.upper():
                self.description = [('id',)]
                self.rowcount = 1
                self._rows = [(42,)]
            else:
                self.description = None
                self.rowcount = 1
                self._rows = []

        def fetchall(self):
            return self._rows

        def fetchone(self):
            return self._rows[0] if self._rows else None

    class Conn:
        def __init__(self):
            self.cur = PostgresFindsTheRowItJustInserted.Cursor()

        def cursor(self):
            return self.cur

    def setUp(self):
        self.conn = self.Conn()
        self.db = db_drivers.DB(self.conn, db_drivers.DIALECTS['postgresql'], 'postgresql')

    def sent(self):
        return self.conn.cur.seen[-1]

    def test_the_insert_asks_for_the_id(self):
        self.db.execute("INSERT INTO products(title) VALUES(?)", ('x',))
        self.assertIn('RETURNING id', self.sent())

    def test_the_id_is_read_back_as_lastrowid(self):
        result = self.db.execute("INSERT INTO products(title) VALUES(?)", ('x',))
        self.assertEqual(result.lastrowid, 42)

    def test_the_caller_gets_no_rows_like_sqlite3(self):
        """``INSERT`` on sqlite3 leaves the cursor with nothing to fetch. A
        caller that started seeing one row here would be running a different
        code path on PostgreSQL than on SQLite."""
        result = self.db.execute("INSERT INTO products(title) VALUES(?)", ('x',))
        self.assertEqual(result.fetchall(), [])

    def test_a_statement_that_already_returns_is_left_alone(self):
        self.db.execute("INSERT INTO t(a) VALUES(?) RETURNING id", (1,))
        self.assertEqual(self.sent().upper().count('RETURNING'), 1)

    def test_a_multi_row_insert_is_left_alone(self):
        """Two rows produce two ids; ``lastrowid`` is one number, and putting a
        list there would hand the server the wrong type."""
        self.db.execute("INSERT INTO t(a) VALUES(?), (?)", (1, 2))
        self.assertNotIn('RETURNING', self.sent().upper())

    def test_insert_select_is_left_alone(self):
        self.db.execute("INSERT INTO t(a) SELECT a FROM u", ())
        self.assertNotIn('RETURNING', self.sent().upper())

    def test_a_select_is_not_touched(self):
        self.db.execute("SELECT * FROM t WHERE id=?", (1,))
        self.assertEqual(self.sent(), 'SELECT * FROM t WHERE id=%s')

    def test_sqlite_never_gets_returning(self):
        """The rewrite is PostgreSQL's alone. SQLite would accept RETURNING,
        but adding it there would change a path that already works."""
        import sqlite3
        raw = sqlite3.connect(':memory:')
        raw.execute('CREATE TABLE t(id INTEGER PRIMARY KEY, a TEXT)')
        db = db_drivers.DB(raw, db_drivers.DIALECTS['sqlite'], 'sqlite')
        result = db.execute("INSERT INTO t(a) VALUES(?)", ('x',))
        self.assertEqual(result.lastrowid, 1)
        self.assertFalse(db._returning_id)
        raw.close()


LIVE = mysql_test_server()


@unittest.skipUnless(LIVE, 'no MySQL-protocol test server on AXIA_TEST_MYSQL_PORT')
class AgainstALiveMysqlServer(unittest.TestCase):
    """The MySQL path, over a socket, with the real client library.

    This is the only test here that proves the driver rather than describing
    it. It is skipped when no server is running, which is the honest outcome:
    a green tick without a server would be a lie.
    """

    @classmethod
    def setUpClass(cls):
        host, port = LIVE
        cls.url = 'mysql://root:@%s:%d/testdb' % (host, port)
        cls.env = {**os.environ, 'AXIA_DB_URL': cls.url}

    def run_py(self, body):
        out = subprocess.run([sys.executable, '-c', body], cwd=str(ROOT / 'server'),
                             capture_output=True, text=True, env=self.env,
                             timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-1500:])
        return out.stdout

    def test_it_connects_and_answers_a_query(self):
        out = self.run_py(
            "import db;c=db.connect();print(c.execute('SELECT 1 AS one').fetchone()['one']);c.close()")
        self.assertEqual(out.strip(), '1')

    def test_the_engine_and_dialect_are_mysql(self):
        out = self.run_py('import db;print(db.DB_ENGINE, db.DIALECT.name)')
        self.assertEqual(out.strip(), 'mysql mysql')

    def test_the_whole_schema_is_created(self):
        self.run_py('import db;db.init()')
        out = self.run_py(
            "import db;c=db.connect();"
            "rows=c.execute(\"SELECT table_name FROM information_schema.tables "
            "WHERE table_schema='main'\").fetchall();"
            "print(len(rows));c.close()")
        self.assertGreaterEqual(int(out.strip()), 13)

    def test_rows_read_by_name_and_by_position(self):
        out = self.run_py(
            "import db;c=db.connect();r=c.execute('SELECT 7 AS n').fetchone();"
            "print(r['n'], r[0]);c.close()")
        self.assertEqual(out.split(), ['7', '7'])

    def test_insert_then_read_back_with_parameters(self):
        self.run_py(
            "import db;db.init();c=db.connect();"
            "c.execute('DELETE FROM products WHERE slug=?',('live-test',));"
            "c.execute('INSERT INTO products(id,slug,title,category,summary,description)"
            " VALUES(?,?,?,?,?,?)',(9001,'live-test','T','websites','s','d'));c.close()")
        out = self.run_py(
            "import db;c=db.connect();"
            "r=c.execute('SELECT title FROM products WHERE slug=?',('live-test',)).fetchone();"
            "print(r['title']);c.close()")
        self.assertEqual(out.strip(), 'T')

    def test_the_servers_own_upsert_is_translated(self):
        """db.save_settings writes SQLite's ON CONFLICT spelling; on MySQL that
        has to become ON DUPLICATE KEY UPDATE without anyone rewriting the
        query."""
        self.run_py("import db;db.init()")
        out = self.run_py(
            "import db;c=db.connect();"
            "c.execute('DELETE FROM site_settings');"
            "sql=('INSERT INTO site_settings(id,data) VALUES(1,?) "
            "ON CONFLICT(id) DO UPDATE SET data=excluded.data');"
            "c.execute(sql,('first',));c.execute(sql,('second',));"
            "n=c.execute('SELECT count(*) AS n FROM site_settings').fetchone()['n'];"
            "v=c.execute('SELECT data FROM site_settings').fetchone()['data'];"
            "print(n, v);c.close()")
        self.assertEqual(out.split(), ['1', 'second'])

    def test_column_introspection_works(self):
        out = self.run_py(
            "import db;c=db.connect();print(sorted(db.columns(c,'products'))[0]);c.close()")
        self.assertTrue(out.strip())

    def test_a_percent_sign_in_a_parameter_is_not_mangled(self):
        """The placeholder rewrite escapes % for the driver; a value containing
        one must still round-trip."""
        self.run_py(
            "import db;c=db.connect();"
            "c.execute('DELETE FROM products WHERE slug=?',('pct-test',));"
            "c.execute('INSERT INTO products(id,slug,title,category,summary,description)"
            " VALUES(?,?,?,?,?,?)',(9002,'pct-test','100% pure','websites','s','d'));c.close()")
        out = self.run_py(
            "import db;c=db.connect();"
            "r=c.execute('SELECT title FROM products WHERE slug=?',('pct-test',)).fetchone();"
            "print(r['title']);c.close()")
        self.assertEqual(out.strip(), '100% pure')

    def test_the_console_reads_a_server_engine_too(self):
        out = self.run_py(
            "import db,db_console;db.init();d=db_console.status(db);"
            "print(d['engine'], d['ok'], len(d['tables']))")
        parts = out.split()
        self.assertEqual(parts[0], 'mysql')
        self.assertEqual(parts[1], 'True')
        self.assertGreaterEqual(int(parts[2]), 13)


class TheMoveToolExistsAndRefusesToGuess(unittest.TestCase):
    """Moving data between engines is a tool with a dry run, not a magic button."""

    def setUp(self):
        self.tool = ROOT / 'server' / 'db_move.py'
        self.source = (ROOT / 'server' / 'db_move.py').read_text(encoding='utf-8')

    def test_it_is_there_and_runnable(self):
        self.assertTrue(self.tool.exists())
        out = subprocess.run([sys.executable, str(self.tool), '--help'],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0)
        self.assertIn('--dry-run', out.stdout)

    def test_it_has_a_dry_run(self):
        self.assertIn('--dry-run', self.source)
        self.assertIn('would be copied', self.source)

    def test_it_will_not_silently_double_a_table(self):
        self.assertIn('--force', self.source)
        self.assertIn('skipped', self.source)

    def test_children_are_written_after_parents(self):
        """Foreign keys are enforced by the target engine; a row cannot be
        inserted before the row it points at."""
        order_start = self.source.index('INSERT_ORDER = [')
        order = self.source[order_start:self.source.index(']', order_start)]
        self.assertLess(order.index("'users'"), order.index("'orders'"))
        self.assertLess(order.index("'products'"), order.index("'orders'"))
        self.assertLess(order.index("'orders'"), order.index("'order_history'"))
        self.assertLess(order.index("'tickets'"), order.index("'ticket_messages'"))


if __name__ == '__main__':
    unittest.main()
