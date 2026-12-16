import {readFileSync,existsSync} from 'node:fs';
import {JSDOM} from 'jsdom';
import assert from 'node:assert/strict';
import test from 'node:test';
const js=readFileSync('public/app.js','utf8');
const css=readFileSync('public/styles.css','utf8');
const dom=new JSDOM('',{runScripts:'outside-only',url:'https://example.test/AxiaPlatform/'}),w=dom.window;
w.eval(js.slice(js.indexOf('const OCCASION_PALETTES='),js.indexOf('window.AXIA_OCCASIONS=')+'window.AXIA_OCCASIONS=Object.keys(OCCASION_PALETTES);'.length));
test('every occasion has local artwork and changes the whole page in both intensities',()=>{
 const root=w.document.documentElement;
 for(const theme of w.AXIA_OCCASIONS.filter(x=>x!=='none')){
  assert.ok(existsSync(`public/occasion/${theme}.svg`),theme);
  assert.ok(css.includes(`url("occasion/${theme}.svg")`),theme);
  for(const strength of ['subtle','full']){
   root.dataset.theme='dark';w.applyOccasion(theme,strength);
   assert.equal(root.dataset.occasion,theme);assert.equal(root.dataset.occasionStrength,strength);
   assert.ok(root.style.getPropertyValue('--bg'),`${theme} ${strength} background`);
   root.dataset.theme='light';w.applyOccasion(theme,strength);
   assert.match(root.style.getPropertyValue('--bg'),/color-mix/,`${theme} light background`);
  }
 }
 w.applyOccasion('none','full');
 assert.equal(root.hasAttribute('data-occasion'),false);
 assert.equal(root.hasAttribute('data-occasion-strength'),false);
 assert.equal(root.style.getPropertyValue('--bg'),'');
});
test('generated occasion images use an alpha channel and replace the pattern',()=>{
 const names=[...w.AXIA_OCCASIONS].filter(x=>x!=='none');
 for(const theme of names){
  const png=readFileSync(`public/occasion/${theme}.png`);
  assert.deepEqual([...png.subarray(0,8)],[137,80,78,71,13,10,26,10]);
  assert.equal(png[25],6,`${theme}: expected RGBA PNG`);
  const svg=css.lastIndexOf(`html[data-occasion="${theme}"]{--occasion-art:url("occasion/${theme}.svg")}`);
  const replacement=css.lastIndexOf(`html[data-occasion="${theme}"]{--occasion-art:url("occasion/${theme}.png${theme === "sizdah_bedar" ? "?v=2" : ""}")}`);
  assert.ok(replacement>svg,`${theme}: image must override the old art`);
 }
});

test('independent scatter is stable, bounded and removed when disabled',()=>{
 w.innerWidth=1440;w.innerHeight=900;w.applyOccasion('nowruz','full');
 const layer=w.document.querySelector('.occasion-scatter');
 assert.equal(layer.children.length,8);
 assert.ok([...layer.children].some(el=>el.src.endsWith("/nowruz-sekeh.png")));
 const first=[...layer.children].map(el=>[el.style.left,el.style.top,el.style.getPropertyValue('--angle')]);
 assert.ok([...layer.children].every(el=>el.src.includes('/AxiaPlatform/occasion/scatter/')));
 assert.ok([...layer.children].every(el=>el.style.getPropertyValue('--duration')));
 for(const el of layer.children){if(el.hidden)continue; const x=parseFloat(el.style.left),y=parseFloat(el.style.top);assert.ok(x<1440-43.2-650-16 || y<108 || y>1099);}
 w.applyOccasion('none','full');assert.equal(w.document.querySelector('.occasion-scatter'),null);
 w.applyOccasion('nowruz','full');
 const second=[...w.document.querySelector('.occasion-scatter').children].map(el=>[el.style.left,el.style.top,el.style.getPropertyValue('--angle')]);
 assert.deepEqual(first,second);
 w.dispatchEvent(new w.Event("resize"));
 assert.deepEqual([...w.document.querySelector('.occasion-scatter').children].map(el=>[el.style.left,el.style.top,el.style.getPropertyValue('--angle')]), first);
 w.applyOccasion('none','full');
});
test('occasion palette also drives secondary interface surfaces and effects',()=>{
 const fxCss=readFileSync('public/effects.css','utf8');
 const fxJs=readFileSync('public/effects.js','utf8');
 assert.match(css,/--surface2:color-mix\(in srgb,var\(--bg\)/);
 assert.match(css,/\.chat-launcher\{background:linear-gradient\(140deg,var\(--blue\)/);
 assert.match(fxCss,/\.aurora-field\{background:radial-gradient\([^;]+var\(--blueglow\)/);
 assert.match(fxCss,/\.scroll-progress\{background:linear-gradient\(90deg,var\(--blue\),var\(--blue2\)\)/);
 assert.match(fxJs,/root\.style\.getPropertyValue\('--blue'\)/);
});
