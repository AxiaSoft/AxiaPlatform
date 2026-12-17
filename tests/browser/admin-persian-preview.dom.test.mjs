import {readFileSync} from 'node:fs';
import {JSDOM} from 'jsdom';
import test from 'node:test';
import assert from 'node:assert/strict';
const script=readFileSync('public/i18n.js','utf8');
const tick=()=>new Promise(r=>setTimeout(r,20));
function setup({preview=false,lang='fa',admin=true}={}){
 const dom=new JSDOM(`<!doctype html><html><body ${admin?'data-fx="admin"':''}><main id="app"></main></body></html>`,{url:admin?'https://example.test/admin/':'https://example.test/',runScripts:'outside-only'});
 const w=dom.window;w.localStorage.setItem('axia-lang',lang);if(preview)w.localStorage.setItem('axia-admin-fa-preview','1');w.eval(script);return w;
}
test('private Persian console preview translates dynamic text and attributes',async()=>{
 const w=setup({preview:true});const el=w.document.querySelector('#app');
 el.innerHTML='<p>Database</p><p>Customer ID 12</p><p>Approved request REF-1</p><button aria-label="Switch language">Nowruz</button><input value="Nowruz" placeholder="Write a clear, helpful response…">';
 await tick();assert.match(el.textContent,/پایگاه داده/);assert.match(el.textContent,/شناسهٔ مشتری 12/);assert.match(el.textContent,/درخواست تأییدشده REF-1/);assert.match(el.textContent,/نوروز/);
 assert.equal(el.querySelector('button').getAttribute('aria-label'),'تغییر زبان');assert.match(el.querySelector('input').placeholder,/پاسخی روشن/);assert.equal(el.querySelector('input').value,'Nowruz');w.close();
});
test('preview is opt-in, confined to admin, and never translates English mode',async()=>{
 for(const options of [{},{preview:true,admin:false},{preview:true,lang:'en'}]){
  const w=setup(options);const el=w.document.querySelector('#app');el.innerHTML='<p>Database</p><p>Nowruz</p>';await tick();assert.equal(el.textContent,'DatabaseNowruz');w.close();
 }
});
