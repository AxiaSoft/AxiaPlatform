import { JSDOM } from 'jsdom';
import fs from 'fs';
const dom = new JSDOM('<!doctype html><html><body></body></html>', { runScripts: 'outside-only' });
const win = dom.window;
// minimal globals the file expects
win.matchMedia = () => ({ matches: false, addEventListener(){}, removeEventListener(){} });
win.scrollTo = () => {};
win.HTMLCanvasElement.prototype.getContext = () => null;
win.fetch = async () => ({ ok: true, json: async () => ({}) });
for (const f of ['i18n.js','icons.js','brands.js','app.js']) {
  try { win.eval(fs.readFileSync('dist/' + f, 'utf8')); } catch (e) { /* boot may fail; functions still defined */ }
}
const src = JSON.parse(fs.readFileSync('data/articles.json', 'utf8'));
const out = []; const ck = (n, ok, x='') => out.push(`${ok?'PASS':'FAIL'}  ${n}${x?'  ('+x+')':''}`);
for (const a of src) {
  const html = win.eval(`blogMarkdown(${JSON.stringify(a.body)})`);
  const d = new win.DOMParser().parseFromString('<div>'+html+'</div>', 'text/html');
  const tag = n => d.querySelectorAll(n).length;
  console.log(`--- ${a.slug} len=${html.length}`);
  for (const n of ['img','table','figure','figcaption','ul','ol','li','h2','h3','pre','code','blockquote','input[type=checkbox]'])
    if (tag(n)) console.log(`    ${n.padEnd(20)} ${tag(n)}`);
  for (const [label, ok] of [
    ['images render', tag('img') > 0],
    ['tables render', tag('table') > 0],
    ['tables are wrapped', d.querySelectorAll('.blog-table-wrap').length === tag('table')],
    ['no literal pipe text', !/>\s*\|/.test(html)],
    ['no stray bang before a link', !/!<a /.test(html)],
  ]) ck(`${a.slug}: ${label}`, ok);
}
console.log('\n' + out.join('\n'));
const f = out.filter(x => x.startsWith('FAIL')).length;
console.log(`\n${out.length-f} passed, ${f} failed`);
