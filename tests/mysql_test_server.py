"""A real MySQL-protocol server backed by DuckDB, for testing the MySQL driver.

There is no MySQL binary in this sandbox, but the thing the driver has to be
correct against is the *wire protocol and the client library* - whether PyMySQL
can connect, whether `ON DUPLICATE KEY UPDATE` comes back as the right shape,
whether `autocommit=True` behaves. mysql-mimic speaks that protocol for real and
hands each statement to DuckDB, which understands enough SQL to run the schema.

This is a test harness, not a database. It exists so the MySQL path is exercised
by an actual socket and an actual driver at least once, instead of being shipped
on the strength of reading the docs.
"""
from __future__ import annotations

import asyncio
import sys

import duckdb
from mysql_mimic import MysqlServer, Session


class DuckSession(Session):
    """One connection to one DuckDB database."""

    def __init__(self, db_path: str, variables=None):
        super().__init__(variables)
        self._db = duckdb.connect(db_path, read_only=False)

    async def handle_query(self, sql: str, attrs=None):
        # PyMySQL opens every connection with a session handshake
        # (SET NAMES, SET AUTOCOMMIT, ...). Those are client housekeeping, not
        # statements about our schema, and DuckDB has no reason to parse them.
        head = sql.strip().split()[0].upper() if sql.strip() else ''
        if head in ('SET', 'USE', 'SELECT @@'):
            return [], []
        # DuckDB is the engine behind this harness, not MySQL: it spells
        # identity columns differently. The translation under test is the
        # driver's, so only the harness's own dialect is adjusted here.
        sql = sql.replace('INTEGER PRIMARY KEY AUTO_INCREMENT',
                          'INTEGER PRIMARY KEY')
        # DuckDB refuses CASCADE on a foreign key. MySQL accepts it and this is
        # the harness's limitation, not the schema's.
        sql = sql.replace(' ON DELETE CASCADE', '')
        # MySQL's UPSERT spelling is `ON DUPLICATE KEY UPDATE col=VALUES(col)`;
        # DuckDB only knows PostgreSQL's `ON CONFLICT (key) DO UPDATE SET
        # col=excluded.col`. Rewriting it here keeps the driver's MySQL output
        # under test while letting the harness run it.
        import re as _re
        m = _re.search(r'ON DUPLICATE KEY UPDATE\s+(.+)$', sql, _re.S | _re.I)
        if m:
            sets = m.group(1)
            plain = _re.sub(r'VALUES\((\w+)\)', r'excluded.\1', sets)
            table = _re.search(r'INSERT INTO (\w+)', sql, _re.I).group(1)
            # The conflict target is the table's primary key, not the first
            # column the SET clause happens to mention.
            pk = self._db.execute(
                "SELECT constraint_column_names FROM duckdb_constraints() "
                "WHERE table_name = ? AND constraint_type = 'PRIMARY KEY'",
                (table,)).fetchone()
            cols = pk[0] if pk else ['id']
            if isinstance(cols, str):
                cols = cols.strip('[]').replace("'", '').split(',')
            key = str(cols[0]).strip()
            sql = sql[:m.start()] + 'ON CONFLICT (%s) DO UPDATE SET %s' % (key, plain)
        # `SHOW COLUMNS FROM t` is how the driver introspects a MySQL table;
        # DuckDB answers it with its own information_schema instead.
        if sql.strip().upper().startswith('SHOW COLUMNS FROM'):
            table = sql.strip().split()[-1].strip('`')
            cur = self._db.execute(
                "SELECT column_name AS Field, data_type AS Type FROM "
                "information_schema.columns WHERE table_name = ?", (table,))
            rows = cur.fetchall()
            return rows, ['Field', 'Type']
        # The protocol wants (rows, column names), not just rows - without the
        # names the client has nothing to key its dict row on.
        cur = self._db.execute(sql)
        rows = cur.fetchall()
        names = [d[0] for d in (cur.description or [])]
        return rows, names

    async def close(self):
        # The server awaits this on disconnect; returning None made every
        # closed connection raise 'object NoneType can't be used in await'.
        try:
            self._db.close()
        except Exception:
            pass


class DuckServer(MysqlServer):
    def __init__(self, db_path: str, **kw):
        self._db_path = db_path
        # mysql-mimic calls the factory per connection.
        super().__init__(session_factory=lambda: DuckSession(self._db_path), **kw)


async def main(port: int, db_path: str):
    server = DuckServer(db_path)
    await server.start_server(port=port)
    print(f'listening on {port}', flush=True)
    await server.serve_forever()


if __name__ == '__main__':
    asyncio.run(main(int(sys.argv[1]), sys.argv[2]))
