import { JSDOM } from 'jsdom';
import fs from 'fs';
const dom = new JSDOM('<!doctype html><html><head></head><body><div id="root"></div></body></html>',
  { runScripts: 'outside-only', url: 'https://x.test/admin/' });
const win = dom.window;
win.matchMedia = () => ({ matches: false, addEventListener(){}, removeEventListener(){} });
win.scrollTo = () => {};
win.localStorage.setItem('axia-theme','dark');
win.fetch = async () => ({ ok: true, status: 200, headers:{get:()=>null}, json: async () => ({}) });
const out = []; const ck = (n, ok, x='') => out.push(`${ok?'PASS':'FAIL'}  ${n}${x?'  ('+x+')':''}`);
let fatal = null;
try { win.eval(fs.readFileSync('public/admin/admin.js', 'utf8')); }
catch (e) { fatal = e.message; }
ck('admin.js evaluates without a syntax/reference error at load', !fatal, fatal || 'ok');

// The article editor markup, rendered directly.
const fn = win.eval('typeof openArticle === "function" ? openArticle.toString() : null');
ck('openArticle exists', !!fn);
// Build the editor HTML by calling the internal renderer if reachable.
let html = null;
try { html = win.eval('(typeof articleFormHTML==="function") ? articleFormHTML({title:"T",slug:"s",body:"![a](/u/a.webp)"}) : null'); } catch (e) {}
if (!html) {
  // fall back: exercise the two converters that carry images
  const toEditor = win.eval('typeof markdownToEditorHTML==="function" ? markdownToEditorHTML("![a diagram](/u/x.webp)") : null');
  ck('markdownToEditorHTML keeps an image visible', !!toEditor && toEditor.includes('<figure'), toEditor || 'unreachable');
  const back = win.eval('typeof editorHTMLToMarkdown==="function" ? (function(){var d=document.createElement("div");d.innerHTML=markdownToEditorHTML("![a diagram](/u/x.webp)\\n\\n| x | y |\\n| --- | --- |\\n| 1 | 2 |");return editorHTMLToMarkdown(d)})() : null');
  ck('an image survives the editor round trip', !!back && back.includes('![a diagram](/u/x.webp)'), (back||'').slice(0,60));
  ck('a table survives the editor round trip', !!back && back.includes('| x | y |'), (back||'').split('\n').filter(l=>l.includes('|'))[0] || 'none');
}
console.log(out.join('\n'));
const f = out.filter(x => x.startsWith('FAIL')).length;
console.log(`\n${out.length-f} passed, ${f} failed`);
