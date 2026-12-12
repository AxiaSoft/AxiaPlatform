// Extract the two converters from the admin bundle and exercise them directly.
import fs from 'fs';
const src = fs.readFileSync('dist/admin/admin.js', 'utf8');

function extract(name) {
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) throw new Error(name + ' not found');
  let depth = 0, i = src.indexOf('{', start);
  for (; i < src.length; i++) {
    if (src[i] === '{') depth++;
    else if (src[i] === '}') { depth--; if (!depth) break; }
  }
  return src.slice(start, i + 1);
}

const out = []; const ck = (n, ok, x='') => out.push(`${ok?'PASS':'FAIL'}  ${n}${x?'  ('+x+')':''}`);
const code = `
const esc2=v=>String(v??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const esc=esc2;
${extract('markdownToEditorHTML')}
${extract('editorHTMLToMarkdown')}
return {markdownToEditorHTML, editorHTMLToMarkdown};
`;
const { markdownToEditorHTML, editorHTMLToMarkdown } = new Function(code)();

const imgHtml = markdownToEditorHTML('![a diagram](/u/x.webp)');
ck('an image renders as a figure in the editor', imgHtml.includes('<figure'), imgHtml.slice(0, 60));
ck('the image element is real', imgHtml.includes('<img'));

const tblHtml = markdownToEditorHTML('| x | y |\n| --- | --- |\n| 1 | 2 |');
ck('a table renders as a table in the editor', tblHtml.includes('<table'), tblHtml.slice(0, 50));

// simulate the DOM the converter walks
const { JSDOM } = await import('jsdom');
const doc = new JSDOM(`<div id="r">${imgHtml}${tblHtml}</div>`).window.document;
const back = editorHTMLToMarkdown(doc.querySelector('#r'));
ck('an image survives the round trip', back.includes('![a diagram](/u/x.webp)'), back.split('\n')[0]);
ck('a table survives the round trip', /\|\s*x\s*\|\s*y\s*\|/.test(back),
   back.split('\n').filter(l => l.includes('|')).join(' / ') || 'none');

// and it must still be valid markdown the renderer will accept
ck('the image line is standalone (becomes a figure)', /^!\[a diagram\]\(\/u\/x\.webp\)$/m.test(back));
console.log(out.join('\n'));
const f = out.filter(x => x.startsWith('FAIL')).length;
console.log(`\n${out.length-f} passed, ${f} failed`);
