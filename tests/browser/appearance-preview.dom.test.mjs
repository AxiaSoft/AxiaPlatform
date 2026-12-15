import {readFileSync} from 'node:fs';
import {JSDOM} from 'jsdom';
import assert from 'node:assert/strict';
import test from 'node:test';
const read=p=>readFileSync(p,'utf8');
const delay=ms=>new Promise(r=>setTimeout(r,ms));
function browser(html,url){
 const dom=new JSDOM(html,{url,runScripts:'outside-only',pretendToBeVisual:true});const w=dom.window;
 w.fetch=async()=>({ok:true,status:200,headers:{get:()=>null},json:async()=>({})});
 w.matchMedia=()=>({matches:false,addEventListener(){},removeEventListener(){},addListener(){},removeListener(){}});
 w.scrollTo=()=>{};w.HTMLCanvasElement.prototype.getContext=()=>null;return w;
}
test('appearance chosen in the demo panel is saved and rendered by the storefront',async()=>{
 const admin=browser(read('admin/index.html'),'https://example.test/AxiaPlatform/admin/#site');
 for(const file of ['data/products.js','data/settings.js','i18n.js','icons.js','brands.js','demo-backend.js'])admin.eval(read(file));
 await admin.fetch('/api/login',{method:'POST',body:JSON.stringify({email:'demo',password:'demo'})});
 admin.localStorage.setItem('axia-theme','dark');admin.eval(read('admin/admin.js'));await delay(300);
 admin.document.querySelector('[data-site-tab="appearance"]').click();
 let form=admin.document.querySelector('.site-tab-body form');assert.ok(form);
 // Change both pickers before clicking a chip: clicking must not discard them.
 form.querySelector('[name="default_theme"]').closest('[data-picker]').querySelector('[data-value="light"]').click();
 form.querySelector('[name="occasion_strength"]').closest('[data-picker]').querySelector('[data-value="full"]').click();
 form.querySelector('[data-id="yalda"][data-act="occasion-pick"]').click();
 form=admin.document.querySelector('.site-tab-body form');
 assert.equal(form.querySelector('[name="default_theme"]').value,'light');
 assert.equal(form.querySelector('[name="occasion_strength"]').value,'full');
 assert.equal(form.querySelector('[name="occasion"]').value,'yalda');
 form.dispatchEvent(new admin.Event('submit',{bubbles:true,cancelable:true}));await delay(100);
 const saved=JSON.parse(admin.localStorage.getItem('axia-demo-settings-v1'));
 assert.equal(saved.occasion,'yalda');assert.equal(saved.occasion_strength,'full');assert.equal(saved.default_theme,'light');
 assert.equal(admin.localStorage.getItem('axia-theme'),null);
 const site=browser(read('index.html'),'https://example.test/AxiaPlatform/#/');
 site.localStorage.setItem('axia-demo-settings-v1',JSON.stringify(saved));
 for(const file of ['static-config.js','data/settings.js','data/products.js','brands.js','i18n.js','icons.js','static-adapter.js','app.js'])site.eval(read(file));
 await delay(250);
 assert.equal(site.document.documentElement.dataset.occasion,'yalda');
 assert.equal(site.document.documentElement.dataset.theme,'light');
 assert.equal(site.document.documentElement.style.getPropertyValue('--blue'),'#d1495b');
 assert.match(site.document.documentElement.style.getPropertyValue('--bg'),/color-mix/);
 admin.close();site.close();
});
