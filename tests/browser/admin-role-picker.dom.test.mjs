import {JSDOM} from 'jsdom';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
const read=p=>readFileSync('public/'+p,'utf8');
const roles=[{id:'owner',label:'Owner',summary:'Full control, including who else is an administrator.',permissions:['admins']},{id:'support',label:'Support agent',summary:'Support conversations and the customer record they need.',permissions:['support','customers','activity']},{id:'sales',label:'Sales agent',summary:'Project requests, refunds and the product catalog.',permissions:['sales']},{id:'content',label:'Content editor',summary:'Website text, products and articles.',permissions:['content']},{id:'analyst',label:'Analyst',summary:'Reads the reports. Cannot change anything.',permissions:['activity']}];
async function boot(lang){
 const dom=new JSDOM(read('admin/index.html'),{url:'https://example.test/admin/#admins',runScripts:'outside-only',pretendToBeVisual:true});const w=dom.window;w.localStorage.setItem('axia-lang',lang);w.matchMedia=()=>({matches:false,addEventListener(){},removeEventListener(){}});w.scrollTo=()=>{};
 let selected='support', writes=[];w.fetch=async (url,opts={})=>{url=String(url);let body={};if(url.includes('/api/me'))body={user:{id:1,name:'Owner',role:'admin',admin_role:'owner',permissions:['admins']},csrf:'c'};else if(url.includes('/api/admin/admins')){if(opts.method==='PUT'){const data=JSON.parse(opts.body);writes.push(data);selected=data.admin_role}body={is_owner:true,roles,admins:[{id:1,name:'Owner',email:'owner@example.test',is_owner:true,is_me:true,active:true,admin_role:'owner'},{id:2,name:'Manager',email:'m@example.test',active:true,admin_role:selected}]}}return {ok:true,status:200,headers:{get:()=>null},json:async()=>body}};
 for(const f of ['i18n.js','icons.js','admin/admin.js'])w.eval(read(f));await new Promise(r=>setTimeout(r,200));return {w,writes};
}
test('Persian role menu escapes table, translates choices and saves selection',async()=>{
 const {w,writes}=await boot('fa');const doc=w.document;
 const btn=doc.querySelector('[data-role-picker][data-id="2"] [data-picker-btn]');assert.ok(btn);btn.click();
 let list=doc.querySelector('.role-picker-portal');assert.ok(list);assert.equal(list.parentElement,doc.body);assert.equal(btn.getAttribute('aria-expanded'),'true');
 assert.match(list.textContent,/کارشناس پشتیبانی/);assert.match(list.textContent,/کارشناس فروش/);assert.match(list.textContent,/مدیر محتوا/);assert.match(list.textContent,/تحلیلگر/);assert.doesNotMatch(list.textContent,/Sales agent|Content editor/);
 list.querySelector('[data-value="sales"]').click();await new Promise(r=>setTimeout(r,100));assert.equal(writes.length,1);assert.equal(writes[0].id,2);assert.equal(writes[0].admin_role,'sales');assert.equal(doc.querySelector('.role-picker-portal'),null);
 doc.querySelector('[data-act="admin-new"]').click();doc.querySelector('#adm-role').click();list=doc.querySelector('.role-picker-portal');assert.match(list.textContent,/گفت‌وگوهای پشتیبانی/);assert.doesNotMatch(list.textContent,/Support conversations/);
 doc.dispatchEvent(new w.KeyboardEvent('keydown',{key:'Escape',bubbles:true}));assert.equal(doc.querySelector('.role-picker-portal'),null);w.close();
});
test('English role menu and scrolling behavior stay intact',async()=>{
 const {w}=await boot('en');const doc=w.document;doc.querySelector('[data-role-picker][data-id="2"] [data-picker-btn]').click();
 assert.match(doc.querySelector('.role-picker-portal').textContent,/Sales agent/);
 doc.querySelector('.table-wrap').dispatchEvent(new w.Event('scroll',{bubbles:false}));assert.equal(doc.querySelector('.role-picker-portal'),null);w.close();
});
