import io
import sqlite3
import sys
import unittest
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import audit_export
import db

class ActivityRetention(unittest.TestCase):
    def test_older_admin_events_only_are_removed(self):
        conn = sqlite3.connect(':memory:')
        conn.executescript('''CREATE TABLE users (id INTEGER, role TEXT);
        CREATE TABLE audit_logs (id INTEGER, actor_id INTEGER, actor_role TEXT, created_at TEXT);
        INSERT INTO users VALUES (1,'admin'),(2,'customer');
        INSERT INTO audit_logs VALUES (1,1,'admin','2026-01-01 00:00:00'),
           (2,1,'admin','2026-02-25 00:00:00'),(3,2,'customer','2026-01-01 00:00:00'),
           (4,2,'admin','2026-01-01 00:00:00');''')
        db.prune_admin_audit(conn, datetime(2026, 3, 1, tzinfo=timezone.utc))
        self.assertEqual(conn.execute('SELECT id FROM audit_logs ORDER BY id').fetchall(), [(2,), (3,)])

    def test_excel_is_a_real_workbook_and_values_are_text(self):
        data = audit_export.workbook([{'actor_name': '=evil()', 'entity_id': 'a&b', 'action': 'update'}])
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            sheet = z.read('xl/worksheets/sheet1.xml')
            ElementTree.fromstring(sheet)
            self.assertIn(b'=evil()', sheet)
            self.assertIn(b'a&amp;b', sheet)
            self.assertNotIn(b'<f>', sheet)
