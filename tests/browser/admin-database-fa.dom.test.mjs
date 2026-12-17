import {readFileSync} from 'node:fs';
import {JSDOM} from 'jsdom';
import test from 'node:test';
import assert from 'node:assert/strict';
const read=p=>readFileSync('public/'+p,'utf8');
const wait=(ms=90)=>new Promise(resolve=>setTimeout(resolve,ms));
const status={ok:false,engine_label:'SQLite',version:'SQLite 3.42',file_based:true,path:'/data/My Database.sqlite',size_bytes:4096,tables:['users','orders'],counts:{users:7,orders:null},missing:['audit_logs'],engines:[
 {id:'sqlite',label:'SQLite',current:true,ready:true,note:'A file on this server. No service to run, nothing to install.'},
 {id:'postgresql',label:'PostgreSQL',current:false,ready:false,note:'A server. Needs a database, a user and psycopg installed.',install:'pip install psycopg'},
 {id:'mysql',label:'MySQL / MariaDB',current:false,ready:true,note:'A server. Needs a database, a user and PyMySQL installed.'}],
 switch:{engine:'postgresql',steps:['1. On the server: pip install psycopg','2. Create an empty database and a user that can write to it.','3. Copy the data: python3 server/db_move.py --to "postgresql://example"','4. Start the server with AXIA_DB_URL="postgresql://example"','   (the schema is created automatically on first start)']}};
async function boot({preview=true,error=false}={}){
 const dom=new JSDOM(read('admin/index.html'),{url:`https://example.test/admin/${preview?'?admin_fa_preview=1':''}#database`,runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window;w.localStorage.setItem('axia-lang',preview?'en':'fa');w.matchMedia=()=>({matches:false,addEventListener(){},removeEventListener(){},addListener(){},removeListener(){}});w.scrollTo=()=>{};
 w.fetch=async url=>{url=String(url);let body={};let ok=true;if(url.includes('/api/me'))body={user:{id:1,name:'Database',email:'user@example.test',role:'admin',permissions:['database','activity','content','catalog','sales','support','customers','admins']},csrf:'c'};else if(url.includes('/api/admin/database')){if(error){ok=false;body={error:'The browser demo has no connected database.'}}else body=status}else if(url.includes('/api/admin/overview'))body={counts:{},orders:[],products:[],settings:{}};else if(url.includes('/api/admin/audit'))body=[];return {ok,status:ok?200:501,headers:{get:()=>null},json:async()=>body}};
 for(const f of ['i18n.js','icons.js','brands.js','admin/admin.js'])w.eval(read(f));await wait(300);return w;
}
test('database navigation, labels, warnings and migration hints are Persian in personal preview',async()=>{
 const w=await boot();const nav=w.document.querySelector('[data-page=database]');assert.equal(nav.getAttribute('aria-label'),'پایگاه داده');assert.equal(nav.title,'پایگاه داده');assert.match(nav.textContent,/پایگاه داده/);
 assert.equal(w.document.querySelector('.crumb strong').textContent,'پایگاه داده');const root=w.document.querySelector('#pageContent');
 assert.equal(root.querySelector('h1').textContent,'پایگاه داده');for(const text of ['زیرساخت','نیاز به بررسی','ناخوانا','در حال استفاده','در دسترس','نصب نشده','جدول‌ها','موتورهای پشتیبانی‌شده','این جدول‌ها وجود ندارند','بررسی دوباره'])assert.ok(root.textContent.includes(text),text);
 assert.equal(root.querySelector('.db-stat code').textContent,'/data/My Database.sqlite');assert.deepEqual([...root.querySelectorAll('.cell-main')].map(n=>n.textContent),['users','orders']);assert.match(root.textContent,/audit_logs/);assert.match(root.textContent,/pip install psycopg/);assert.match(root.textContent,/۲\. یک پایگاه داده/);assert.match(root.textContent,/python3 server\/db_move.py/);
 const menu=[...w.document.querySelectorAll('.nav-list [data-page]')];assert.equal(menu.length,11);for(const b of menu){assert.ok(/[\u0600-\u06ff]/.test(b.textContent),b.dataset.page);assert.ok(/[\u0600-\u06ff]/.test(b.title),b.dataset.page)}
 assert.equal(w.document.querySelector('.user-min strong').textContent,'Database');assert.equal(w.document.querySelector('.user-min small').textContent,'user@example.test');w.close();
});
test('database errors are displayed instead of an endless loading skeleton',async()=>{
 const w=await boot({error:true});const root=w.document.querySelector('#pageContent');assert.match(root.querySelector('[role=alert]').textContent,/نسخهٔ نمایشی مرورگر به پایگاه داده‌ای متصل نیست/);assert.equal(root.querySelector('.skeleton'),null);w.close();
});
test('preview translations remain private and do not change the ordinary Persian console',async()=>{
 const w=await boot({preview:false});assert.equal(w.document.querySelector('[data-page=database]').getAttribute('aria-label'),'Database');assert.equal(w.document.querySelector('#pageContent h1').textContent,'Database');w.close();
});
