import {readFileSync,existsSync} from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
const css=readFileSync('public/styles.css','utf8');
const themes={nowruz:['sabzeh','sib','sir','serkeh','senjed','somagh','samanu'],ramadan:['zoolbia','bamieh'],halloween:['duo']};
test('scatter images are independent, transparent PNGs and theme specific',()=>{
 for(const [theme,items] of Object.entries(themes)){
  assert.ok(css.includes(`html[data-occasion="${theme}"] body::before`));
  assert.ok(css.includes(`--occasion-art:url("occasion/${theme}.png")`),'main artwork retained');
  for(const item of items){
   const path=`occasion/scatter/${theme}-${item}.png`;
   assert.ok(existsSync(`public/${path}`),path);assert.ok(css.includes(`url("${path}")`));
   const png=readFileSync(`public/${path}`);assert.equal(png[25],6,`${path} has alpha channel`);
  }
 }
 assert.match(css,/body::before\{[\s\S]*?pointer-events:none/);
});
