import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
from blog import render_markdown


class ArticleLayoutTest(unittest.TestCase):
    def test_layout_renders_safe_size_and_sanitized_content(self):
        source = ':::axia right 65 140\n## Heading\n\n![Example](/img.png)\n\n<script>alert(1)</script>\n:::'
        result = render_markdown(source)
        self.assertIn('width:65%;margin:0 0 0 auto;text-align:right;font-size:140%', result)
        self.assertIn('<h3', result)
        self.assertIn('<img', result)
        self.assertNotIn('<script>', result)

    def test_invalid_values_are_not_treated_as_css(self):
        for source in (':::axia left 101 100\nText\n:::', ':::axia left 50 201\nText\n:::',
                       ':::axia left 1;evil 100\nText\n:::'):
            self.assertNotIn('class="axia-layout"', render_markdown(source))
