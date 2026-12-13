const {JSDOM}=require('jsdom');
const fs=require('fs');
const src=fs.readFileSync('/home/user/AxiaPlatform/public/app.js','utf8');

// Take the exact span from the palette table to the export line.
const start=src.indexOf('const OCCASION_PALETTES=');
const end=src.indexOf('window.AXIA_OCCASIONS=');
const code=src.slice(start,end);

const dom=new JSDOM('<!doctype html><html><head></head><body></body></html>');
const w=dom.window;
const applyOccasion=new Function('document', code+'\nreturn applyOccasion;')(w.document);
const root=w.document.documentElement;

const snap=()=>({
  occasion:root.getAttribute('data-occasion'),
  blue:root.style.getPropertyValue('--blue')||'(unset)',
  bg:root.style.getPropertyValue('--bg')||'(unset)',
});

let ok=true;
function check(label,cond,info){ console.log((cond?'  ok  ':'  FAIL')+'  '+label+'  '+info); if(!cond)ok=false; }

applyOccasion('yalda','full');
let s=snap();
check('yalda paints the accent', s.blue==='#d1495b', JSON.stringify(s));
check('yalda is marked on <html>', s.occasion==='yalda', '');

applyOccasion('none','full');
s=snap();
check('no occasion clears every variable', s.blue==='(unset)'&&s.bg==='(unset)', JSON.stringify(s));
check('no occasion clears the marker', s.occasion===null, String(s.occasion));

applyOccasion('nowruz','subtle');
s=snap();
check('subtle tints the ink', s.blue==='#2f9e6e', s.blue);
check('subtle leaves the canvas alone', s.bg==='(unset)', s.bg);

applyOccasion('nowruz','full');
s=snap();
check('full paints the canvas too', s.bg==='#08150f', s.bg);

applyOccasion('does-not-exist','full');
s=snap();
check('an unknown id falls back to no theme', s.blue==='(unset)', JSON.stringify(s));

process.exit(ok?0:1);
