import {readFileSync} from 'node:fs';
import {JSDOM} from 'jsdom';
import test from 'node:test';
import assert from 'node:assert/strict';
const effects=readFileSync('public/effects.js','utf8');
const css=readFileSync('public/admin/admin.css','utf8');
async function boot({admin=true,query='',keys={}}={}){
 const dom=new JSDOM(`<!doctype html><html><body ${admin?'data-fx="admin"':''}><div id="${admin?'adminApp':'app'}"><div class="stat-card"></div><button class="btn">Test</button></div></body></html>`,{url:`https://example.test/${admin?'admin/':''}${query}`,runScripts:'outside-only',pretendToBeVisual:true});
 const w=dom.window;for(const [k,v] of Object.entries(keys))w.localStorage.setItem(k,v);
 w.matchMedia=(query)=>({matches:query.includes('hover: hover'),addEventListener(){},removeEventListener(){}});w.IntersectionObserver=class{observe(){}unobserve(){}disconnect(){}};w.requestAnimationFrame=()=>1;
 w.HTMLCanvasElement.prototype.getContext=()=>({setTransform(){},clearRect(){},beginPath(){},arc(){},fill(){},stroke(){},moveTo(){},lineTo(){}});
 w.eval(effects);await new Promise(r=>setTimeout(r,20));return w;
}
test('the personal preview link removes ambient admin effects but keeps animations',async()=>{
 const w=await boot({query:'?admin_fa_preview=1'});assert.equal(w.document.documentElement.dataset.adminQuietEffects,'true');
 assert.equal(w.document.querySelector('.aurora-field,#fx-canvas,.fx-spotlight'),null);
 assert.ok(w.document.querySelector('.scroll-progress'));assert.ok(w.document.querySelector('.stat-card.reveal'));
 const button=w.document.querySelector('button');button.getBoundingClientRect=()=>({width:100,height:30,left:0,top:0});button.dispatchEvent(new w.MouseEvent('pointerdown',{bubbles:true,button:0,clientX:5,clientY:5}));assert.ok(button.querySelector('.fx-ripple'));
 assert.match(css,/data-admin-quiet-effects="true"[^\n]+background:var\(--bg\)/);w.close();
});
test('saved preview, prior quiet preference and unrelated public visitors',async()=>{
 for(const keys of [{'axia-admin-fa-preview':'1'},{'axia-admin-quiet-effects':'1'}]){const w=await boot({keys});assert.equal(w.document.documentElement.dataset.adminQuietEffects,'true');assert.equal(w.document.querySelector('.aurora-field'),null);w.close()}
 for(const opt of [{},{admin:false,keys:{'axia-admin-fa-preview':'1'}},{admin:false,query:'?admin_fa_preview=1'}]){const w=await boot(opt);assert.ok(w.document.querySelector('.aurora-field'));assert.ok(w.document.querySelector('.fx-spotlight'));w.close()}
});
