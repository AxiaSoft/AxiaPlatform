import { JSDOM } from 'jsdom';
import fs from 'fs';
import { execFileSync } from 'child_process';
const dom = new JSDOM('<!doctype html><html><body></body></html>', { runScripts: 'outside-only' });
const win = dom.window;
win.matchMedia = () => ({ matches: false, addEventListener(){}, removeEventListener(){} });
win.scrollTo = () => {}; win.HTMLCanvasElement.prototype.getContext = () => null;
win.fetch = async () => ({ ok: true, json: async () => ({}) });
for (const f of ['i18n.js','icons.js','brands.js','app.js'])
  try { win.eval(fs.readFileSync('dist/' + f, 'utf8')); } catch (e) {}

const samples = {
  image: '![a](/u/a.webp)',
  'image+text': 'before ![a](/u/a.webp) after',
  table: '| a | b |\n|:--|--:|\n| 1 | 2 |',
  'nested list': '- one\n  - two\n- three',
  tasks: '- [x] done\n- [ ] todo',
  code: '```js\nconst a=1;\n```',
  quote: '> hi',
  strike: '~~x~~',
  autolink: 'go https://x.test/p now',
  'heading': '## Title',
  'unsafe': '![x](javascript:alert(1))',
  raw: '<figure><img src="/u/a.png"></figure>',
};
const esc = s => JSON.stringify(s);
const py = Object.keys(samples);
const script = `
import json,sys
sys.path.insert(0,'server')
from blog import render_markdown
data=json.load(sys.stdin)
print(json.dumps({k:render_markdown(v) for k,v in data.items()},ensure_ascii=False))
`;
const serverOut = JSON.parse(execFileSync('python3', ['-c', script], { input: JSON.stringify(samples), encoding: 'utf8' }));
let agree = 0, differ = [];
for (const [name, body] of Object.entries(samples)) {
  const js = win.eval(`blogMarkdown(${JSON.stringify(body)})`);
  const norm = s => s.replace(/\s+/g, ' ').trim();
  if (norm(js) === norm(serverOut[name])) agree++;
  else differ.push({ name, js, py: serverOut[name] });
}
console.log(`renderers agree on ${agree}/${Object.keys(samples).length}`);
for (const d of differ) {
  console.log(`\n--- ${d.name}`);
  console.log('  js:', d.js);
  console.log('  py:', d.py);
}
