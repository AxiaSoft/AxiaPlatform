import {readFileSync} from 'node:fs';
import {JSDOM} from 'jsdom';
import test from 'node:test';
import assert from 'node:assert/strict';

const js=readFileSync('public/demo-backend.js','utf8');
test('demo write failures are reported rather than claiming success',async()=>{
 const dom=new JSDOM('<body></body>',{url:'https://example.test/',runScripts:'outside-only'});
 const w=dom.window;w.fetch=()=>Promise.reject(new Error('network'));w.AXIA_STATIC={products:[],articles:[]};
 w.eval(js);
 await w.fetch('/api/login',{method:'POST',body:JSON.stringify({email:'demo',password:'demo'})});
 const original=w.Storage.prototype.setItem;
 w.Storage.prototype.setItem=function(key,value){if(String(key).startsWith('axia-demo-')&&!String(key).includes('session'))throw new Error('quota');return original.call(this,key,value)};
 for(const [path,method,body] of [
  ['/api/admin/settings','PUT',{}],
  ['/api/admin/articles','POST',{title:'New article',body:'Text',status:'published'}],
  ['/api/admin/products','POST',{slug:'new',title:'Product'}]
 ]){
  const result=await w.fetch(path,{method,body:JSON.stringify(body)});
  assert.equal(result.status,507,path);
  assert.match((await result.json()).error,/changes were not saved/);
 }
});
test('demo accepts appearance, maintenance and FAQ edits and keeps them local',async()=>{
 const dom=new JSDOM('<body></body>',{url:'https://example.test/',runScripts:'outside-only'});
 const w=dom.window;w.fetch=()=>Promise.reject(new Error('network'));w.AXIA_STATIC={products:[],articles:[],settings:{}};
 w.eval(readFileSync('public/brands.js','utf8'));w.eval(js);
 await w.fetch('/api/login',{method:'POST',body:JSON.stringify({email:'demo',password:'demo'})});
 const patch={occasion:'nowruz',occasion_strength:'full',maintenance_mode:true,pause_contact:true,pause_checkout:false,maintenance_message:'Test',show_banner_again:'4',faq:[{q:'Question?',a:'Answer'}]};
 let r=await w.fetch('/api/admin/settings',{method:'PUT',body:JSON.stringify(patch)});
 assert.equal(r.status,200);const saved=JSON.parse(w.localStorage.getItem('axia-demo-settings-v1'));
 assert.equal(saved.occasion,'nowruz');assert.equal(saved.show_banner_again,4);assert.equal(saved.faq[0].a,'Answer');
 r=await w.fetch('/api/admin/settings',{method:'PUT',body:JSON.stringify({occasion:'unknown'})});assert.equal(r.status,400);
 const image='data:image/png;base64,aGVsbG8=';
 const brand={id:'example',name:'Example',accent:'#123456',accentSoft:'#abcdef',mark:image,logo:image};
 assert.equal(w.AXIA_BRANDS_VALIDATE([brand]).ok,false);
 r=await w.fetch('/api/admin/settings',{method:'PUT',body:JSON.stringify({brands:[brand]})});assert.equal(r.status,200);
 assert.equal(JSON.parse(w.localStorage.getItem('axia-demo-settings-v1')).brands[0].mark,image);
});
