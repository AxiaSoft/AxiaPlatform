"""The offline console export must be a real, formula-safe Excel workbook."""
import json
import shutil
import subprocess
import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('node'), 'node is required')
class LocalExcelTest(unittest.TestCase):
    def test_workbook_is_valid_and_values_are_inline_strings(self):
        script = r'''
const fs=require('fs'),vm=require('vm');
const c={window:{},Blob,TextEncoder};vm.createContext(c);
vm.runInContext(fs.readFileSync('public/admin/xlsx.js','utf8'),c);
c.window.AXIA_XLSX(['name','text'],[['=1+1','ایران & world']]).arrayBuffer()
 .then(v=>process.stdout.write(Buffer.from(v)));
'''
        data = subprocess.check_output(['node', '-e', script], cwd=ROOT)
        with zipfile.ZipFile(BytesIO(data)) as archive:
            self.assertIsNone(archive.testzip())
            for name in archive.namelist():
                ElementTree.fromstring(archive.read(name))
            sheet = archive.read('xl/worksheets/sheet1.xml').decode()
            self.assertIn('=1+1', sheet)
            self.assertIn('ایران &amp; world', sheet)
            self.assertNotIn('<f>', sheet)
            self.assertIn('t="inlineStr"', sheet)

    def test_console_loads_export_before_admin(self):
        html = (ROOT / 'public/admin/index.html').read_text()
        self.assertLess(html.index('/admin/xlsx.js'), html.index('/admin/admin.js'))
