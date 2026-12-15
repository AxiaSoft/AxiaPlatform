import unittest
from pathlib import Path
from server import blog

ROOT = Path(__file__).resolve().parents[1]

class RequestedChanges(unittest.TestCase):
    def test_no_automatic_graphics_downgrade(self):
        app = (ROOT / 'public/app.js').read_text()
        effects = (ROOT / 'public/effects.js').read_text()
        css = (ROOT / 'public/styles.css').read_text()
        self.assertNotIn('detectLowPower', app)
        self.assertNotIn('watchFrameRate', app)
        self.assertNotIn('data-perf="low"', css)
        self.assertNotIn('dataset.perf', effects)
        self.assertIn('reduced.matches', effects)  # OS accessibility preference remains

    def test_server_cards_include_cover_tags_and_footer(self):
        item = dict(slug='story', title='Headline', summary='Subtitle', tags=['News'], published_at='2025-01-02', author='Author')
        card = blog.render_index([item])
        self.assertIn('blog-cover-art', card)
        self.assertLess(card.index('blog-card-cover'), card.index('Headline'))
        self.assertLess(card.index('Subtitle'), card.index('blog-tags'))
        self.assertLess(card.index('blog-tags'), card.index('blog-card-meta'))
        self.assertIn('Author', card)
        self.assertIn('2025/01/02', card)
        item['cover'] = '/uploads/covers/test.jpg'
        self.assertIn('<img class="blog-card-cover"', blog.render_index([item]))
