import { readFileSync } from 'node:fs';
import { JSDOM } from 'jsdom';
import assert from 'node:assert/strict';
import test from 'node:test';
const js = readFileSync('public/admin/admin.js', 'utf8');
const start = js.indexOf('function editorInlineHTML(');
const end = js.indexOf('/* ---- editor behaviour', start);
const dom = new JSDOM('', {runScripts:'outside-only'});
dom.window.eval(js.slice(start, end));
test('formatted paragraphs, headings, links, tasks, images and separators survive editing', () => {
  const md = '## A **bold** heading\n\nText with **bold**, *italic*, ~~strike~~, `code` and [a link](https://example.com).\n\n- [x] Done\n- [ ] Todo\n\n![Photo](/uploads/covers/a.jpg)\n\n---';
  const root = dom.window.document.createElement('div');
  root.innerHTML = dom.window.markdownToEditorHTML(md);
  assert.ok(root.querySelector('strong'));
  assert.ok(root.querySelector('a'));
  assert.equal(root.querySelectorAll('input[type=checkbox]').length, 2);
  assert.ok(root.querySelector('img'));
  assert.equal(dom.window.editorHTMLToMarkdown(root), md);
});
test('untrusted HTML and unsafe link schemes are not rendered', () => {
  const html = dom.window.markdownToEditorHTML('<script>alert(1)</script> [x](javascript:alert)');
  assert.ok(!html.includes('<script>'));
  assert.ok(!html.includes('<a '));
});
test('validated layout survives editor save and reopen', () => {
  const md=':::axia right 65 140\n## Heading\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n:::';
  const root=dom.window.document.createElement('div');
  root.innerHTML=dom.window.markdownToEditorHTML(md);
  const layout=root.querySelector('.axia-layout');
  assert.equal(layout.dataset.width,'65');
  assert.ok(layout.querySelector('table'));
  const saved=dom.window.editorHTMLToMarkdown(root);
  assert.equal(saved,md);
  root.innerHTML=dom.window.markdownToEditorHTML(saved);
  assert.equal(root.querySelector('.axia-layout').dataset.align,'right');
});
test('embedded media is previewed with safe attributes and preserved', () => {
  dom.window.eval(`function esc(v){return String(v).replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))} function T(v){return v}`);
  const source='<iframe src="https://www.youtube.com/embed/123" onload="alert(1)"></iframe>';
  const root=dom.window.document.createElement('div');root.innerHTML=dom.window.markdownToEditorHTML(source);
  assert.ok(root.querySelector('iframe'));assert.equal(root.querySelector('iframe').getAttribute('onload'),null);
  assert.equal(dom.window.editorHTMLToMarkdown(root),source);
});
