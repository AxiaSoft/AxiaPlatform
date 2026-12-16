import {readFileSync,existsSync} from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
const css=readFileSync('public/styles.css','utf8');
const themes={nowruz:['nowruz-sabzeh','nowruz-sib','nowruz-sir','nowruz-serkeh','nowruz-senjed','nowruz-somagh','nowruz-samanu','nowruz-sekeh'],ramadan:['ramadan-zoolbia','ramadan-bamieh'],halloween:['halloween-duo'],yalda:['yalda-watermelon'],eid_fitr:['eid-dates'],eid_ghadir:['eid-dates'],eid_mubarak:['eid-dates'],chaharshanbe_suri:['chaharshanbe-sparkler'],sizdah_bedar:['sizdah-picnic'],muharram:['muharram-tea'],new_year:['new-year-confetti'],christmas:['christmas-cookie'],valentine:['valentine-rose'],diwali:['diwali-sweets'],lunar_new_year:['lunar-red-envelope']};
test('scatter images are independent, transparent PNGs and theme specific',()=>{
 for(const [theme,items] of Object.entries(themes)){
  assert.ok(css.includes(`html[data-occasion="${theme}"] body::before`));
  assert.ok(css.includes(`--occasion-art:url("occasion/${theme}.png?v=3")`),'main artwork retained');
  for(const item of items){
   const path=`occasion/scatter/${item}.png`;
   assert.ok(existsSync(`public/${path}`),path);assert.ok(css.includes(`url("${path}${item === "sizdah-picnic" ? "?v=2" : ""}")`));
   const png=readFileSync(`public/${path}`);assert.equal(png[25],6,`${path} has alpha channel`);
  }
 }
 assert.match(css,/body::before\{[\s\S]*?pointer-events:none/);
});
test('scatter is clipped away from the large artwork and respects reduced motion',()=>{
 assert.match(css,/clip-path:polygon\(0 0,100% 0,100% var\(--art-top\)/);
 assert.match(css,/--art-bottom:calc\(var\(--art-top\) \+ var\(--art-width\) \* 1\.5 \+ 12px\)/);
 assert.match(css,/--art-width:min\(56vw, 650px\)/);
 assert.match(css,/--art-width:75vw/);
 assert.match(css,/@keyframes occasion-scatter-shimmer/);
 assert.match(css,/@media\(prefers-reduced-motion:reduce\)[\s\S]*?animation:none/);
});
test('occasion ornaments are fully visible rather than faded',()=>{
 assert.match(css,/\.occasion-scatter\{[\s\S]*?opacity:1;/);
 assert.match(css,/html\[data-occasion-strength="full"\] \.occasion-scatter\{[^}]*opacity:1/);
 assert.match(css,/--scatter-opacity:1;/);
 assert.doesNotMatch(css,/opacity:calc\(var\(--scatter-opacity\) \* \.7\)/);
});
