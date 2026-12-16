import {readFileSync,existsSync} from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
const css=readFileSync('public/styles.css','utf8');
const themes={nowruz:['nowruz-sabzeh','nowruz-sib','nowruz-sir','nowruz-serkeh','nowruz-senjed','nowruz-somagh','nowruz-samanu'],ramadan:['ramadan-zoolbia','ramadan-bamieh'],halloween:['halloween-duo'],yalda:['yalda-watermelon'],eid_fitr:['eid-dates'],eid_ghadir:['eid-dates'],eid_mubarak:['eid-dates'],chaharshanbe_suri:['chaharshanbe-sparkler'],sizdah_bedar:['sizdah-picnic'],muharram:['muharram-tea'],new_year:['new-year-confetti'],christmas:['christmas-cookie'],valentine:['valentine-rose'],diwali:['diwali-sweets'],lunar_new_year:['lunar-red-envelope']};
test('scatter images are independent, transparent PNGs and theme specific',()=>{
 for(const [theme,items] of Object.entries(themes)){
  assert.ok(css.includes(`html[data-occasion="${theme}"] body::before`));
  assert.ok(css.includes(`--occasion-art:url("occasion/${theme}.png")`),'main artwork retained');
  for(const item of items){
   const path=`occasion/scatter/${item}.png`;
   assert.ok(existsSync(`public/${path}`),path);assert.ok(css.includes(`url("${path}")`));
   const png=readFileSync(`public/${path}`);assert.equal(png[25],6,`${path} has alpha channel`);
  }
 }
 assert.match(css,/body::before\{[\s\S]*?pointer-events:none/);
});
