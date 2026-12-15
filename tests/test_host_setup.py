import tempfile
import hashlib
import re
import unittest
from unittest.mock import patch
from pathlib import Path
from tools import setup_host
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import db_drivers

class HostSetupTests(unittest.TestCase):
    def test_credentials_are_encoded_and_parse_back(self):
        url = setup_host.server_url('mysql', 'localhost', 3306, 'db name', 'u@ser', 'pass:@word')
        engine, config = db_drivers.parse_url(url)
        self.assertEqual(engine, 'mysql')
        self.assertEqual((config['database'], config['user'], config['password']), ('db name', 'u@ser', 'pass:@word'))

    def test_sqlite_configuration_is_private_and_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            config = Path(d) / '.env'
            with patch.object(setup_host, 'CONFIG', config), patch('builtins.input', side_effect=['sqlite', str(Path(d) / 'db.sqlite3'), '8000']):
                self.assertEqual(setup_host.main(), 0)
                self.assertEqual(config.stat().st_mode & 0o777, 0o600)
                before = config.read_text()
                self.assertEqual(setup_host.main(), 1)
                self.assertEqual(config.read_text(), before)

    def test_public_database_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(setup_host, 'CONFIG', Path(d) / '.env'), patch('builtins.input', side_effect=['sqlite', 'public/unsafe.sqlite3']):
                self.assertEqual(setup_host.main(), 1)

class PublishedBlogAssets(unittest.TestCase):
    def test_blog_uses_the_published_app_hash(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / 'blog/index.html').read_text()
        digest = hashlib.sha256((root / 'app.js').read_bytes()).hexdigest()[:8]
        self.assertIn('app.js?v=site-' + digest, html)
