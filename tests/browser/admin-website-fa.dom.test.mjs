import {readFileSync} from 'node:fs';
import {JSDOM} from 'jsdom';
import test from 'node:test';
import assert from 'node:assert/strict';
const read=p=>readFileSync('public/'+p,'utf8');
const delay=(ms=80)=>new Promise(r=>setTimeout(r,ms));
test('website settings tabs use private Persian preview and preserve authored values',async()=>{
 const dom=new JSDOM(read('admin/index.html'),{url:'https://example.test/admin/?admin_fa_preview=1#site',runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window;w.localStorage.setItem('axia-lang','fa');w.matchMedia=()=>({matches:false,addEventListener(){},removeEventListener(){},addListener(){},removeListener(){}});w.scrollTo=()=>{};
 const settings={default_theme:'dark',occasion:'none',occasion_strength:'subtle',hero_subtitle:'Nowruz',brands:[{id:'test',name:'Test Brand',nameFa:'',tagline:'',taglineFa:''}],faq:[]};
 w.fetch=async url=>{let body={};url=String(url);if(url.includes('/api/me'))body={user:{id:1,name:'Owner',role:'admin',permissions:['content','activity']},csrf:'c'};else if(url.includes('/api/admin/settings'))body={settings};return {ok:true,status:200,headers:{get:()=>null},json:async()=>body}};
 for(const file of ['i18n.js','icons.js','brands.js','admin/admin.js'])w.eval(read(file));
 await delay(250);let root=w.document.querySelector('#pageContent');assert.ok(root.querySelector('[data-site-tab="appearance"]'));
 root.querySelector('[data-site-tab="appearance"]').click();await delay();assert.match(root.textContent,/بدون مناسبت/);assert.match(root.textContent,/چهارشنبه‌سوری/);assert.doesNotMatch(root.textContent,/No occasion|Chaharshanbe Suri/);
 root.querySelector('[data-site-tab="hero"]').click();await delay();assert.equal(root.querySelector('[name="hero_subtitle"]').value,'Nowruz');
 root.querySelector('[data-site-tab="danger"]').click();await delay();assert.match(root.textContent,/بستن سایت/);assert.match(root.textContent,/توقف فرم تماس/);assert.doesNotMatch(root.textContent,/Close the site|Pause the contact form/);
 assert.equal(root.querySelector('[name="announcement_tone"]').placeholder,'info, promo, warning');
 root.querySelector('[data-site-tab="brands"]').click();await delay();assert.match(root.textContent,/Test Brand/);w.close();
});
