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
