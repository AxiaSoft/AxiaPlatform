"""A cover belongs to cards and metadata, not the reading hero."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'server'))
import blog


class CoverVisibilityTest(unittest.TestCase):
    def test_cover_on_card_not_reading_page_body_images_remain(self):
        article = {'slug':'sample', 'title':'Sample', 'summary':'Summary',
                   'cover':'/uploads/cover-example.jpg', 'body':'Text',
                   'html':'<p><img src="/uploads/in-body.jpg" alt="example"></p>',
                   'language':'en', 'tags':[]}
        index = blog.render_index([article], lang='en')
        page = blog.render_article(article, lang='en')
        self.assertIn('/uploads/cover-example.jpg', index)
        self.assertNotIn('/uploads/cover-example.jpg', page)
        self.assertNotIn('blog-article-cover', page)
        self.assertIn('/uploads/in-body.jpg', page)
