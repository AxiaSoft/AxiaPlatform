import {readFileSync} from 'node:fs';
import {JSDOM} from 'jsdom';
import assert from 'node:assert/strict';
import test from 'node:test';
const js=readFileSync('public/app.js','utf8');
const dom=new JSDOM('',{runScripts:'outside-only'});
dom.window.eval(`const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));\n`+js.slice(js.indexOf('const MD_SAFE_URL='),js.indexOf('function blogDate(')));
test('static renderer applies bounded layout without executing content',()=>{
 const source=':::axia right 65 140\n## Heading\n\n![Picture](/a.png)\n\n<script>alert(1)</script>\n:::';
 const root=dom.window.document.createElement('div');root.innerHTML=dom.window.blogMarkdown(source);
 const layout=root.querySelector('.axia-layout');
 assert.ok(layout);assert.equal(layout.style.width,'65%');assert.equal(layout.style.textAlign,'right');
 assert.equal(layout.style.fontSize,'140%');assert.ok(layout.querySelector('img'));assert.equal(root.querySelector('script'),null);
 assert.ok(!dom.window.blogMarkdown(':::axia left 101 100\nText\n:::').includes('class="axia-layout"'));
});
