import {readFileSync} from 'node:fs';
import {JSDOM} from 'jsdom';
import assert from 'node:assert/strict';
import test from 'node:test';
const js=readFileSync('public/app.js','utf8');
const code=js.slice(js.indexOf('function syncDemoBlogPage()'),js.indexOf('/* The routes. Both are async:'));
function boot(path,rows){
 const dom=new JSDOM('<main class="blog-main">old</main>',{url:'https://example.test/AxiaPlatform/'+path,runScripts:'outside-only'});
 const w=dom.window;w.AXIA_STATIC={base:'/AxiaPlatform/'};w.rows=rows;
 w.eval(`let blogPosts=null;const demoBlogPosts=()=>window.rows,blogCopy=()=>({not_found:'Not found',not_found_hint:'missing',back:'Back'}),esc=s=>s;const blogIndex=()=>'<a href="#/blog/new">'+blogPosts[0].title+'</a>',blogArticle=a=>'<div class="blog-article">'+a.title+'</div>',withArticleHtml=a=>a;`+code);
 return w;
}
test('static pages show local published edits rather than stale generated content',()=>{
 const rows=[{slug:'existing',title:'Updated title'}];
 const detail=boot('blog/existing/',rows);detail.syncDemoBlogPage();
 assert.match(detail.document.querySelector('main').textContent,/Updated title/);
 const index=boot('blog/',rows);index.syncDemoBlogPage();
 assert.equal(index.document.querySelector('a').getAttribute('href'),'/AxiaPlatform/#/blog/new');
 const removed=boot('blog/deleted/',rows);removed.syncDemoBlogPage();
 assert.match(removed.document.querySelector('main').textContent,/Not found/);
});
test('reading route omits cover but retains authored body images',()=>{
 const dom=new JSDOM('',{url:'https://example.test/',runScripts:'outside-only'});const w=dom.window;
 const fn=js.slice(js.indexOf('function blogArticle(a)'),js.indexOf('/* Static pre-rendered blog pages'));
 w.eval(`const blogCopy=()=>({feed:'Blog',min_read:'minutes',back:'Back'}),blogDate=()=>'',ICON=()=>'',esc=v=>String(v??'');`+fn);
 const html=w.blogArticle({title:'Title',slug:'x',cover:'/cover.jpg',html:'<p><img src="/body.jpg"></p>'});
 assert.ok(!html.includes('/cover.jpg'));assert.ok(html.includes('/body.jpg'));
});
