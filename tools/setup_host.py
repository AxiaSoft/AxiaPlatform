#!/usr/bin/env python3
"""Interactive, local-only host setup; no credentials are sent to third parties."""
import getpass
import os
from pathlib import Path
import shlex
import subprocess
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / '.env'


def server_url(engine, host, port, database, user, password):
    if engine not in ('mysql', 'postgresql'):
        raise ValueError('Unsupported database engine')
    if not host or any(c in host for c in '/@?#'):
        raise ValueError('Invalid database host')
    if not database or not user:
        raise ValueError('Database and user are required')
    port = int(port)
    if not 1 <= port <= 65535:
        raise ValueError('Invalid port')
    return f'{engine}://{quote(user, safe="")}:{quote(password, safe="")}@{host}:{port}/{quote(database, safe="")}'


def main():
    print('AXIA host setup. Requires a host that can run a persistent Python 3 process.')
    print('Supported: SQLite, MySQL/MariaDB, PostgreSQL. Other engines are not supported.')
    if CONFIG.exists():
        print('.env already exists; it will not be overwritten. Back it up and remove it to reconfigure.')
        return 1
    engine = input('Database [sqlite/mysql/postgresql] (sqlite): ').strip().lower() or 'sqlite'
    if engine == 'sqlite':
        path = input('SQLite file (data/axiasoft.sqlite3): ').strip() or 'data/axiasoft.sqlite3'
        # Keep private databases outside the HTTP document root.
        if (ROOT / path).resolve().is_relative_to((ROOT / 'public').resolve()):
            print('The database cannot be inside public/.'); return 1
        url = str((ROOT / path).resolve())
    elif engine in ('mysql', 'postgresql'):
        host = input('Database host (localhost): ').strip() or 'localhost'
        default_port = '3306' if engine == 'mysql' else '5432'
        port = input(f'Port ({default_port}): ').strip() or default_port
        name = input('Database name: ').strip()
        user = input('Database user: ').strip()
        password = getpass.getpass('Database password (not echoed): ')
        try:
            url = server_url(engine, host, port, name, user, password)
        except ValueError as exc:
            print('Invalid configuration:', exc); return 1
    else:
        print('Unsupported database. Choose sqlite, mysql or postgresql.'); return 1
    if engine != 'sqlite':
        env = dict(os.environ, AXIA_DB_URL=url)
        test = subprocess.run([sys.executable, '-c',
            'import sys;sys.path.insert(0,"server");import db; c=db.connect(); c.execute("SELECT 1"); c.close()'],
            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if test.returncode:
            print('Connection failed. Check host, credentials, database, permissions and the required Python driver (pymysql or psycopg). No configuration was written.')
            return 1
    port = input('Application port (8000): ').strip() or '8000'
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        print('Invalid application port.'); return 1
    lines = f'export AXIA_DB_URL={shlex.quote(url)}\nexport PORT={int(port)}\n'
    fd = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as out:
        out.write(lines)
    print('Configuration saved privately in .env. Run ./run_host.sh; then provision the owner as documented.')
    print('Back up data before migrating. Database engine changes require a restart and data migration.')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
