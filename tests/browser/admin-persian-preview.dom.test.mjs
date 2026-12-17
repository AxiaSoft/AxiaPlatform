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
 el.innerHTML='<p>Database</p><p class="cell-sub">Customer ID 12</p><div class="modal-head"><p>Approved request REF-1</p></div><button aria-label="Switch language">Nowruz</button><input value="Nowruz" placeholder="Write a clear, helpful response…">';
 await tick();assert.match(el.textContent,/پایگاه داده/);assert.match(el.textContent,/شناسهٔ مشتری 12/);assert.match(el.textContent,/درخواست تأییدشده REF-1/);assert.match(el.textContent,/نوروز/);
 assert.equal(el.querySelector('button').getAttribute('aria-label'),'تغییر زبان');assert.match(el.querySelector('input').placeholder,/پاسخی روشن/);assert.equal(el.querySelector('input').value,'Nowruz');w.close();
});
test('preview is opt-in, confined to admin, and never translates English mode',async()=>{
 for(const options of [{},{preview:true,admin:false},{preview:true,lang:'en'}]){
  const w=setup(options);const el=w.document.querySelector('#app');el.innerHTML='<p>Database</p><p>Nowruz</p>';await tick();assert.equal(el.textContent,'DatabaseNowruz');w.close();
 }
});

test('private preview leaves authored article, support and record text intact',async()=>{
 const w=setup({preview:true});const el=w.document.querySelector('#app');
 el.innerHTML='<div contenteditable="true">Nowruz</div><textarea>Nowruz</textarea><div class="thread"><div class="message">Database</div></div><span class="cell-main">Nowruz</span><p>Nowruz</p>';
 await tick();assert.equal(el.querySelector('[contenteditable]').textContent,'Nowruz');assert.equal(el.querySelector('textarea').value,'Nowruz');assert.equal(el.querySelector('.message').textContent,'Database');assert.equal(el.querySelector('.cell-main').textContent,'Nowruz');assert.equal(el.querySelector('p').textContent,'نوروز');w.close();
});

test('private preview localizes confirmations and validation without rewriting user names',async()=>{
 const w=setup({preview:true});const el=w.document.querySelector('#app');
 el.innerHTML='<div class="modal"><div class="modal-head"><h2>Suspend Sample Customer?</h2></div><div class="modal-body"><p>“My Draft” comes off the site immediately: its page, its sitemap entry and its RSS item all go. This cannot be undone.</p></div><button>Confirm</button></div>';
 await tick();assert.match(el.querySelector('h2').textContent,/Sample Customer/);assert.match(el.querySelector('h2').textContent,/تعلیق شود/);assert.match(el.querySelector('.modal-body p').textContent,/«My Draft»/);assert.match(el.querySelector('.modal-body p').textContent,/برگشت‌پذیر نیست/);assert.equal(el.querySelector('button').textContent,'تأیید');
 assert.equal(w.AXIA_T('Email or password is incorrect.'),'ایمیل یا گذرواژه نادرست است.');w.close();
});

test('an explicit admin preview link enables only this origin and console',async()=>{
 for(const admin of [true,false]){
  const dom=new JSDOM(`<!doctype html><html><body ${admin?'data-fx="admin"':''}><main></main></body></html>`,{url:`https://example.test/${admin?'admin/':''}?admin_fa_preview=1`,runScripts:'outside-only'});
  const w=dom.window;w.localStorage.setItem('axia-lang','fa');w.eval(script);
  w.document.querySelector('main').innerHTML='<p>No occasion</p>';await tick();
  assert.equal(w.localStorage.getItem('axia-admin-fa-preview'),admin?'1':null);
  assert.equal(w.document.querySelector('p').textContent,admin?'بدون مناسبت':'No occasion');w.close();
 }
});

test('the personal preview link opens in Persian even if the website language is English',()=>{
 for(const [path,expected] of [['/admin/?admin_fa_preview=1','fa'],['/?admin_fa_preview=1','en'],['/admin/?admin_fa_preview=1&lang=en','en']]){
  const admin=path.startsWith('/admin/');const dom=new JSDOM(`<!doctype html><html><body ${admin?'data-fx="admin"':''}><main></main></body></html>`,{url:'https://example.test'+path,runScripts:'outside-only'});
  const w=dom.window;w.localStorage.setItem('axia-lang','en');w.eval(script);assert.equal(w.document.documentElement.lang,expected);assert.equal(w.localStorage.getItem('axia-lang'),'en');w.close();
 }
});
