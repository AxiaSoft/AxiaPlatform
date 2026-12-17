import {JSDOM} from 'jsdom';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
const read=p=>readFileSync('public/'+p,'utf8');
const settle=()=>new Promise(r=>setTimeout(r,100));
async function boot(categories){
 const d=new JSDOM(read('admin/index.html'),{url:'https://example.test/admin/#products',runScripts:'outside-only',pretendToBeVisual:true});
 const w=d.window;w.matchMedia=()=>({matches:false,addEventListener(){},removeEventListener(){}});w.scrollTo=()=>{};
 const product={id:1,title:'Test item',slug:'test-item',summary:'Hello',description:'Test',category:'websites',features:[],technologies:[],published:true};
 w.fetch=async url=>{let data={};url=String(url);if(url.includes('/api/me'))data={user:{id:1,name:'Admin',role:'admin',admin_role:'owner',permissions:['catalog']},csrf:'c'};else if(url.includes('/api/admin/overview'))data={products:[product],orders:[],tickets:[],counts:{}};else if(url.includes('/api/admin/settings'))data={settings:{categories}};return {ok:true,status:200,headers:{get:()=>null},json:async()=>data}};
 w.eval(read('admin/admin.js'));await settle();return w;
}
function click(w,selector){const node=w.document.querySelector(selector);assert.ok(node,selector);node.click()}
function assertEditor(w){assert.ok(w.document.querySelector('[data-form="product"]'));assert.doesNotMatch(w.document.querySelector('#pageContent').textContent,/\[object Promise\]/)}
test('product editor rerenders as HTML, never as a Promise',async()=>{
 const w=await boot([{id:'websites',name:'Websites'}]);
 click(w,'[data-act="new-product"]');await settle();assertEditor(w);
 click(w,'[data-act="refresh"]');await settle();assertEditor(w);
 w.pickerStatusFilter('All');assertEditor(w);
 click(w,'[data-act="product-cancel"]');await settle();
 click(w,'[data-act="edit-product"][data-id="1"]');await settle();assertEditor(w);
 click(w,'[data-act="refresh"]');await settle();assertEditor(w);assert.equal(w.document.querySelector('#pf-title').value,'Test item');
 w.close();
});
test('missing category prompt remains usable after rerender',async()=>{
 const w=await boot([]);click(w,'[data-act="new-product"]');await settle();
 assert.ok(w.document.querySelector('[data-act="goto-categories"]'));click(w,'[data-act="refresh"]');await settle();
 assert.ok(w.document.querySelector('[data-act="goto-categories"]'));assert.doesNotMatch(w.document.querySelector('#pageContent').textContent,/\[object Promise\]/);
 w.HTMLElement.prototype.scrollIntoView=()=>{};click(w,'[data-act="goto-categories"]');await settle();assert.ok(w.document.querySelector('#categoriesPanel'));w.close();
});
