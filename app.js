const app=document.querySelector('#app');
/* Every dialog on this site - sign in, the account, a project request, a
   confirmation - is drawn into #modal-root. The storefront declares that
   element in its markup; a server-rendered page such as the blog does not, and
   there the whole thing failed silently: pressing Sign in ran the handler,
   found nowhere to put the dialog, and nothing happened. The fix belongs here,
   not in each page's template, because the next page added would have had the
   same hole. A page may still declare its own modal root; this only supplies
   one when it did not. */
const modalRoot=document.querySelector('#modal-root')||(()=>{
  const node=document.createElement('div');
  node.id='modal-root';
  (document.body||document.documentElement).appendChild(node);
  return node;
})();let products=[],me=null,csrf=null,adminTab='Orders',productFilter='All',chatOpen=false;
/* Storefront settings come from the admin console (GET /api/site), or from the
   static build's snapshot. The defaults below mirror the shipped design, so a
   site that has never been configured renders exactly as before. */
const siteDefaults={announcement_enabled:false,announcement_text:'',announcement_link:'',announcement_tone:'info',hero_title:'Building digital experiences.',hero_accent:"Engineering what's next.",hero_subtitle:'AXIASOFT creates thoughtful websites, mobile applications and custom software that help ambitious teams move forward.',contact_email:'',contact_phone:'',github_url:'',footer_note:'Thoughtful software. Built for what comes next.',show_catalog:true,show_services:true,show_aurion:true,show_about:true,show_contact:true,show_assistant:true,show_prices:true,default_theme:'dark',occasion:'none',occasion_strength:'subtle',maintenance_mode:false,maintenance_message:'',pause_checkout:false,pause_contact:false,show_banner_again:0};
let site={...siteDefaults};
const visible=k=>site[k]!==false;
/* One list of destinations, used by the header, the drawer and the footer.
   `null` means the word is a product name and is never translated. */
const NAV_WORDS={products:'Products',services:'Services',blog:'Blog',aurion:'AURION',about:'About',contact:'Start a project'};
/* AURION is not a header destination.

   It is a product, and products live in the catalog: it is a row in the
   category drawer and a card in the grid, both of which open it. Giving it a
   top-level slot made it look like a section of the site - the same rank as
   Services or About - when it is one concept among sixteen. The route itself
   is unchanged, so every link that already points at #/aurion still works.

   NAV_ORDER_MENU used to keep it, on the theory that the phone menu lists the
   catalog's destinations as well as the site's. It does not any more: R62 asked
   for the drawer to match the header exactly, so it reads NAV_ORDER directly.
   AURION is still one tap from a phone - it is the first card in the catalog,
   and `products` is the first entry in this list. */
const NAV_ORDER=['products','services','blog','about'];
/* The phone drawer is the header's nav, not a second nav with its own list.

   It used to be its own array - six entries, because it also carried AURION and
   Contact - and the result was a menu that did not match the tabs above it. The
   header shows four destinations on a desktop; the drawer offered six on a
   phone and the two lists drifted apart every time one was edited. Now there is
   one list and both surfaces read it, so they cannot disagree.

   The two extras are not lost from a phone: Contact is the last item in the
   footer on every page, and AURION is the first card in the catalog, which is
   itself an entry in this menu. Nothing here is the only way to reach a
   destination, which is what makes it safe to drop them from the drawer. */
const NAV_ORDER_MENU=NAV_ORDER;
/* The one navigation label the dictionary does not carry in Persian.

   It is deliberately not in the dictionary. i18n.js walks every text node in
   the document with that dictionary, so a bare "AURION" entry would also turn
   the product's own display headline and the caption under its logo into
   Persian - the wordmark is a lockup, not a sentence to translate. The header,
   the phone menu and the category drawer are the surfaces where AURION is read
   as a destination rather than seen as a mark, and they are the three that
   want the Persian word; this table is how they get it without reaching the
   rest of the page. The rest of the site's Persian copy already says «اوریون»
   - the FAQ answers, the assistant's sample question, the console labels - so
   the header was the last place still printing the Latin word. */
const NAV_FA={aurion:'اوریون'};
/* The nav label for an entry in the page's language. Every entry goes through
   here, AURION included: it used to be a null in NAV_WORDS and a hardcoded
   'AURION' at each of the three call sites, which is how the one product name
   in the menu became the one entry that never reached a translator. */
function navLabel(key,lang){
  if(lang==='fa'&&NAV_FA[key])return NAV_FA[key];
  return key==='aurion'?'AURION':null;
}
/* Which section of the site each route belongs to, and therefore which switch
   in the console hides it. Declared once: the header, the drawer and the
   section router all read it, so a route cannot be switched off in one place
   and stay live in another. `blog` has no switch - publishing the blog is the
   switch - and `contact` is the CTA, which applyChrome hides by class. */
const NAV_FLAGS={'/products':'show_catalog','/services':'show_services',
                 '/aurion':'show_aurion','/aurion/plans':'show_aurion','/about':'show_about'};
/* Preview links come from the admin console and therefore from data, not from
   source code. Only a plain https URL is ever written into an href: anything
   else (javascript:, data:, a bare string) falls back to the built-in preview. */
function safePreview(u){const v=String(u||'').trim();return /^https:\/\/[^\s<>"']+$/i.test(v)?v:''}
/* Declared before applyChrome runs: the boot sequence applies the chrome before
   the brand helpers below are defined, so a `let` in that block would still be
   in its temporal dead zone. */
let activeBrand = null;
const BRAND_STORAGE = 'axia-brand';
/* ------------------------------------------------------- the assistant flag
   The assistant is switched off for now, on purpose and in one place. Setting
   XIONA_ENABLED to true brings it back exactly as it was: the launcher, the
   panel, the on-demand loader and the knowledge snapshot all read this flag.

   It is off rather than deleted. Hiding the button alone would not have been
   enough - the launcher's pointerenter handler starts the 66 KB download, and
   teachXiona() still built the index on every render for a panel nobody could
   open. Both are gated here.

   Declared at the top of the file on purpose: applyChrome() reads it, and
   applyChrome runs from the boot sequence before the middle of this file is
   reached. A `const` further down is hoisted but uninitialised, so reading it
   there threw "Cannot access 'XIONA_ENABLED' before initialization" and the
   page came up with the launcher still visible. */
const XIONA_ENABLED = false;
const $=(s,r=document)=>r.querySelector(s),$$=(s,r=document)=>[...r.querySelectorAll(s)];const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));/* Icons come from public/icons.js, which every page loads before this file.
   The fallback keeps a template literal safe if it ever does not. */
const ICON=(n,c)=>typeof AXIA_ICON==='function'?AXIA_ICON(n,c):'';
async function api(path,opts={}){let headers={'Content-Type':'application/json',...(opts.headers||{})};if(opts.method&&opts.method!=='GET'){if(!csrf){try{csrf=(await fetch('/api/me').then(r=>r.json())).csrf}catch{}}if(csrf)headers['X-CSRF-Token']=csrf}let r=await fetch(path,{...opts,headers,credentials:'same-origin'});
  /* 304 carries no body. That happens when the browser had a copy and the
     server confirmed it is still current - a validated re-fetch. The body is
     then the cached one, which fetch normally supplies itself; if a 304 does
     surface here, ask again with caching bypassed rather than parsing an
     empty body into a JSON error. */
  if(r.status===304)r=await fetch(path,{...opts,headers,credentials:'same-origin',cache:'no-store'});
  let d=await r.json().catch(()=>({error:'Unexpected server response'}));if(r.headers.get('X-CSRF-Token'))csrf=r.headers.get('X-CSRF-Token');if(!r.ok)throw Error(d.error||'Request failed');return d}
/* A question the site asks in its own voice.
   window.confirm() wears the browser's fonts, its language and its buttons: a
   German Chrome user was answering a Persian site in German. This is a dialog
   in the page, styled by the same tokens as everything else, with focus moved
   into it and Escape and the backdrop both dismissing it.

   Returns a promise of true or false, so a caller writes
   `if (await confirmDialog({...}))` and nothing else changes. */
/* A list of choices the site draws itself.

   <select> opens the operating system's menu: its font, its language, its
   button order, and nothing the page can style. A visitor on a Persian site
   with an English phone was answering in English. This is a button and a
   listbox with the same contract a select had - the value lands in a hidden
   input, so `new FormData(form)` still reads it and no submit handler changes. */
function picker(name, options, current, {id='', label='', className=''}={}){
  const chosen = options.find(o => String(o.value) === String(current)) || options[0];
  const value = chosen ? chosen.value : '';
  return `<div class="picker ${className}" data-picker>
    <button type="button" class="picker-btn" data-picker-btn ${id ? `id="${esc(id)}"` : ''}
      aria-haspopup="listbox" aria-expanded="false" ${label ? `aria-label="${esc(label)}"` : ''}>
      <span class="picker-value">${esc(chosen ? chosen.label : '')}</span>
      <span class="picker-chev">${ICON('down')}</span>
    </button>
    <div class="picker-list" data-picker-list role="listbox" hidden>
      ${options.map(o => `<button type="button" role="option" class="picker-option${String(o.value) === String(value) ? ' is-on' : ''}"
        data-picker-option data-value="${esc(o.value)}" aria-selected="${String(o.value) === String(value)}">
        <span>${esc(o.label)}</span>${String(o.value) === String(value) ? ICON('check') : ''}
      </button>`).join('')}
    </div>
    <input type="hidden" name="${esc(name)}" value="${esc(value)}" data-picker-input>
  </div>`;
}

/* One open at a time; a click elsewhere or Escape closes. */
function closePickers(except){
  document.querySelectorAll('[data-picker].is-open').forEach(p=>{
    if(p===except)return;
    p.classList.remove('is-open');
    const b=p.querySelector('[data-picker-btn]'), l=p.querySelector('[data-picker-list]');
    if(b)b.setAttribute('aria-expanded','false');
    if(l)l.hidden=true;
  });
}
function togglePicker(host, open){
  const btn=host.querySelector('[data-picker-btn]'), list=host.querySelector('[data-picker-list]');
  if(!btn||!list)return;
  const next = open===undefined ? list.hidden : open;
  if(next)closePickers(host);
  host.classList.toggle('is-open',next);
  btn.setAttribute('aria-expanded',String(next));
  list.hidden=!next;
  if(next){const on=list.querySelector('.picker-option.is-on');if(on)on.focus();}
}
document.addEventListener('click',e=>{
  const btn=e.target.closest('[data-picker-btn]');
  if(btn){togglePicker(btn.closest('[data-picker]'));return}
  const opt=e.target.closest('[data-picker-option]');
  if(opt){
    const host=opt.closest('[data-picker]');
    const input=host.querySelector('[data-picker-input]');
    const value=opt.dataset.value;
    togglePicker(host,false);
    host.querySelectorAll('[data-picker-option]').forEach(o=>{
      const on=o===opt;
      o.classList.toggle('is-on',on);
      o.setAttribute('aria-selected',String(on));
      const tick=o.querySelector('.icon');
      if(on&&!tick)o.insertAdjacentHTML('beforeend',ICON('check'));
      if(!on&&tick)tick.remove();
    });
    const label=opt.querySelector('span');
    const shown=host.querySelector('.picker-value');
    if(shown&&label)shown.textContent=label.textContent;
    if(input){input.value=value;input.dispatchEvent(new Event('change',{bubbles:true}));}
    return;
  }
  if(!e.target.closest('[data-picker]'))closePickers();
});

/* The FAQ question. It is one button, so the whole row is the target and the
   keyboard reaches it; the panel appears beneath it and the state is published
   in aria-expanded. */
document.addEventListener('click', e => {
  const q = e.target.closest('[data-faq]');
  if (!q) return;
  const host = q.closest('.faq');
  const panel = host && host.querySelector('.faq-a');
  const open = q.getAttribute('aria-expanded') === 'true';
  q.setAttribute('aria-expanded', String(!open));
  host.classList.toggle('is-open', !open);
  if (panel) panel.hidden = open;
});
document.addEventListener('keydown',e=>{
  const open=document.querySelector('[data-picker].is-open');
  if(!open)return;
  if(e.key==='Escape'){e.preventDefault();const b=open.querySelector('[data-picker-btn]');togglePicker(open,false);if(b)b.focus();return}
  if(e.key!=='ArrowDown'&&e.key!=='ArrowUp')return;
  e.preventDefault();
  const opts=[...open.querySelectorAll('[data-picker-option]')];
  const i=opts.indexOf(document.activeElement);
  const next=e.key==='ArrowDown'?Math.min(opts.length-1,i+1):Math.max(0,i-1);
  if(opts[next])opts[next].focus();
});

/* A question that opens on the page.

   <details>/<summary> draws its own triangle marker, and its typography is the
   browser's rather than the site's. This is a button and a panel with the same
   behaviour, the same look, and the open state in aria-expanded where a screen
   reader looks for it. */
function faqItem(q, a){
  return `<div class="faq"><button type="button" class="faq-q" data-faq aria-expanded="false">`
    + `<span class="faq-mark" aria-hidden="true"></span><span>${esc(q)}</span></button>`
    + `<div class="faq-a" hidden><p>${esc(a)}</p></div></div>`;
}

/* The blog's own words, in both languages.

   These are the strings server/blog.py renders its static pages with, copied
   once so the in-app route and the crawler-facing page say the same thing. A
   test compares the two tables entry for entry, because a copy that silently
   drifts is exactly how the two headers diverged in the first place. Kept
   here rather than in i18n.js because these are the blog's vocabulary - the
   rest of the site has no use for "min read". */
const BLOG_COPY={
 fa:{min_read:'دقیقه مطالعه',back:'بازگشت به همهٔ مقاله‌ها',feed:'وبلاگ',
     empty:'هنوز مقاله‌ای منتشر نشده است. نخستین یادداشت‌ها به‌زودی از پنل مدیریت منتشر می‌شوند.',
     source_note:'این مقاله هنوز ترجمه نشده و به زبان اصلی منتشر شده است.',
     blog_title:'وبلاگ AXIASOFT',blog_h1a:'یادداشت‌هایی دربارهٔ ساختن',blog_h1b:'محصول دیجیتال',
     blog_lede:'از طراحی و مهندسی تا جزئیاتی که یک وب‌سایت یا اپلیکیشن را قابل‌اعتماد می‌کند.',
     loading:'در حال خواندن مقاله‌ها…',
     not_found:'این مقاله پیدا نشد.',not_found_hint:'شاید نشانی اشتباه باشد یا مقاله از انتشار خارج شده باشد.'},
 en:{min_read:'min read',back:'Back to all articles',feed:'Blog',
     empty:'No articles have been published yet. The first notes will appear here from the console.',
     source_note:'This article has not been translated yet and is shown in the language it was written in.',
     blog_title:'AXIASOFT Blog',blog_h1a:'Notes on building',blog_h1b:'digital products',
     blog_lede:'From design and engineering to the details that make a website or application trustworthy.',
     loading:'Loading articles…',
     not_found:'That article was not found.',not_found_hint:'The address may be wrong, or the post may have been unpublished.'}
};

/* ---- the blog, inside the site -----------------------------------------
   The blog used to be a separate document: /blog/ was server-rendered HTML
   with its own stylesheet, so pressing the header's Blog link left the
   single-page app entirely. In practice that meant a white flash, a scroll
   position reset to the top of a page you had never seen, and a header that
   had to be rebuilt by a second code path - it only looked like the same site
   because both drew from the same tokens.

   The list and the article are routes now, rendered into #app like every other
   page. The server-rendered /blog/ pages stay for crawlers, RSS and shared
   links; they are generated from the same article records by server/blog.py.
   What follows is the client-side reader of those records.

   The copy is not duplicated: the Persian and English strings used here are
   the same ones server/blog.py's COPY table holds for the static pages, kept
   in BLOG_COPY below so the two can be compared. A test does compare them. */

let blogPosts=null;        // the list, once loaded
let blogPostsPromise=null; // de-duplicates the request while it is in flight

function blogCopy(){
  const fa=document.documentElement.lang==='fa';
  return fa?BLOG_COPY.fa:BLOG_COPY.en;
}

/* Articles come from three places depending on where this build runs:
   the API on the Python server, the snapshot the static build writes into
   data/products.js, or - if neither is there - the committed
   data/articles.json, which is the same file the static build starts from.
   A reader of the built site therefore sees posts with no network at all. */
async function loadBlogPosts(){
  if(blogPosts)return blogPosts;
  if(blogPostsPromise)return blogPostsPromise;
  blogPostsPromise=(async()=>{
    const snap=window.AXIA_STATIC;
    if(snap&&Array.isArray(snap.articles)&&snap.articles.length){
      blogPosts=snap.articles.filter(a=>a&&a.slug&&(!a.status||a.status==='published'));
      return blogPosts;
    }
    try{
      const r=await api('/api/articles');
      blogPosts=Array.isArray(r)?r:(r.articles||[]);
    }catch(err){
      try{
        const r=await fetch(assetUrl('data/articles.json'));
        blogPosts=r.ok?await r.json():[];
      }catch(err2){blogPosts=[]}
    }
    return blogPosts;
  })();
  return blogPostsPromise;
}
/* One article, with its body rendered to HTML. The list response carries no
   body on purpose - the index does not need 30KB of prose per card - so the
   article route asks for the slug it is showing. On a build with no server the
   same record is already in the snapshot, body and all. */
async function loadBlogPost(slug){
  const snap=window.AXIA_STATIC;
  const local=(snap&&Array.isArray(snap.articles)?snap.articles:[]).find(a=>a&&a.slug===slug);
  if(local&&(local.html||local.body))return withArticleHtml(local);
  try{
    return withArticleHtml(await api('/api/articles/'+encodeURIComponent(slug)));
  }catch(err){
    if(local)return withArticleHtml(local);
    return null;
  }
}
/* render_markdown lives in server/blog.py, which a browser does not have. The
   static build ships each article's `html` already rendered, so this only runs
   for a body that arrives without one.

   It used to be a deliberately small subset - paragraphs, headings, lists -
   and the subset was the whole problem on the dynamic pages: an article with a
   screenshot published a broken link where the picture should have been, and a
   table came out as a run of pipe characters. It now mirrors server/blog.py:
   images, pipe tables with alignment, task and nested lists, fenced code with
   a language, raw figures and embeds. If the two ever disagree, the static
   build and the hash-routed page would show the same article differently,
   which is worse than either being wrong on its own.

   Everything below escapes first and only ever emits a fixed set of tags. */
function withArticleHtml(a){
  /* An empty object is not an article. The API answers 404 by throwing, but a
     static adapter or a proxy that returns `{}` with a 200 would otherwise be
     rendered as a post with no title, no date and no words - a blank article
     page that looks like a bug in the layout rather than a missing address. */
  if(!a||!a.title||!a.slug)return null;
  if(!a.html&&a.body)a.html=blogMarkdown(a.body);
  if(a.reading_minutes==null)a.reading_minutes=Math.max(1,Math.round(String(a.body||'').split(/\s+/).length/200));
  return a;
}
const MD_SAFE_URL=/^(?:https?:\/\/|#\/|\/(?!\/))/i;
const MD_RAW_TAGS=['figure','figcaption','iframe','video','source','br','hr'];
const MD_IFRAME_HOST=/^https:\/\/(?:www\.)?(?:youtube\.com|youtu\.be|player\.vimeo\.com|codesandbox\.io|stackblitz\.com)\//i;

function mdSafeUrl(url){
  const clean=String(url||'').trim();
  return MD_SAFE_URL.test(clean)?esc(clean):null;
}
function mdImage(alt,src,title){
  const safe=mdSafeUrl(src);
  if(!safe)return null;
  return `<img src="${safe}" alt="${esc(alt||'')}"${title?` title="${esc(title)}"`:''} loading="lazy" decoding="async">`;
}
/* The inline pass, in the order that makes images work: images before links,
   both stashed behind placeholders, then escaping, then emphasis. An image is
   `![alt](src)`, which *contains* `[alt](src)` - a link pass that ran first
   would match the bracketed half and leave the `!` behind as text. That is
   exactly what used to happen to every image in every article. */
function inlineMd(text){
  const stash=[];
  const keep=html=>{stash.push(html);return `\u0000${stash.length-1}\u0000`};
  let s=String(text==null?'':text);
  s=s.replace(/!\[([^\]]*)\]\(\s*([^()\s>]+(?:\([^)\s]*\))?[^()\s>]*)(?:\s+["']([^"']*)["'])?\s*\)/g,
    (m,alt,src,title)=>{const img=mdImage(alt,src,title);return img?keep(img):esc(alt)});
  /* `(?<!!)` - the link rule must not match the bracketed half of an image.
     Ordering alone would protect it, but an explicit guard means the two
     rules cannot be reordered into the bug again by accident. */
  s=s.replace(/(?<!!)\[([^\]]+)\]\(\s*([^)\s]+)(?:\s+["'][^"']*["'])?\s*\)/g,(m,label,href)=>{
    const safe=mdSafeUrl(href);
    return keep(safe?`<a href="${safe}">${esc(label)}</a>`:esc(label));
  });
  s=esc(s)
    .replace(/`([^`\n]+)`/g,'<code>$1</code>')
    .replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>')
    .replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g,'<em>$1</em>')
    .replace(/~~([^~\n]+)~~/g,'<del>$1</del>');
  s=s.replace(/(?<![\w"'=\/])(https?:\/\/[^\s<>"'`]+)/g,(m,url)=>{
    let tail='';let u=url;
    while(u&&'.,;:!?)'.includes(u[u.length-1])){tail=u[u.length-1]+tail;u=u.slice(0,-1)}
    const safe=mdSafeUrl(u);
    return safe?keep(`<a href="${safe}" rel="nofollow noopener">${esc(u)}</a>`)+esc(tail):m;
  });
  s=s.replace(/ {2,}\n/g,'<br>\n');
  return s.replace(/\u0000(\d+)\u0000/g,(m,i)=>stash[+i]);
}
/* A tiny allow-list of block HTML, rebuilt from parsed attributes so an
   `onerror=` cannot survive even on an allowed tag. */
function mdRawBlock(line){
  const trimmed=String(line).trim();
  const one=trimmed.match(/^<(iframe|video)\b([^>]*)>\s*<\/\1>$/i)||trimmed.match(/^<\/?([a-z0-9]+)\b[^>]*>$/i);
  if(!one)return null;
  const name=one[1].toLowerCase();
  if(!MD_RAW_TAGS.includes(name))return null;
  if(/^<\//.test(trimmed))return `</${name}>`;
  if(name==='br'||name==='hr')return `<${name}>`;
  if(name==='figure'||name==='figcaption')return `<${name}>`;
  const attrs=one[2]||'';
  const pick=n=>{const m=attrs.match(new RegExp('\\b'+n+'\\s*=\\s*("([^"]*)"|\'([^\']*)\'|([^\\s>]+))','i'));return m?(m[2]??m[3]??m[4]??''):''};
  if(name==='iframe'){
    const src=pick('src');
    if(!MD_IFRAME_HOST.test(src))return null;
    const size=['width','height'].filter(n=>/^[0-9]{1,4}$/.test(pick(n)))
      .map(n=>` ${n}="${pick(n)}"`).join('');
    return `<iframe src="${esc(src)}"${size} loading="lazy" referrerpolicy="no-referrer" allow="accelerometer; clipboard-write; encrypted-media; picture-in-picture"></iframe>`;
  }
  if(name==='video'){
    const src=mdSafeUrl(pick('src')),poster=mdSafeUrl(pick('poster'));
    return `<video controls playsinline preload="metadata"${src?` src="${src}"`:''}${poster?` poster="${poster}"`:''}></video>`;
  }
  if(name==='source'){
    const src=mdSafeUrl(pick('src'));
    return src?`<source src="${src}"${/[a-z0-9\/+.-]{1,60}/i.test(pick('type'))?` type="${esc(pick('type'))}"`:''}>`:null;
  }
  return null;
}
function blogMarkdown(src){
  const lines=String(src||'').replace(/\r\n?/g,'\n').split('\n');
  const out=[];let para=[];
  /* Lists carry their depth and kind on each item so nesting survives. */
  let list=null;
  const flushP=()=>{
    if(!para.length)return;
    out.push('<p>'+inlineMd(para.join('\n'))+'</p>');
    para=[];
  };
  const flushL=()=>{
    if(!list)return;
    const rows=[];const stack=[];
    for(const it of list){
      const box=it.checked===null?'':`<input type="checkbox" disabled${it.checked?' checked':''}> `;
      while(stack.length&&stack[stack.length-1].depth>it.depth)rows.push(`</li></${stack.pop().tag}>`);
      if(stack.length&&stack[stack.length-1].depth===it.depth){
        if(stack[stack.length-1].tag!==it.tag){
          rows.push(`</li></${stack.pop().tag}>`,`<${it.tag}>`);
          stack.push({depth:it.depth,tag:it.tag});
          rows.push(`<li>${box}${inlineMd(it.text)}`);
        }else rows.push(`</li><li>${box}${inlineMd(it.text)}`);
      }else{
        rows.push(`<${it.tag}>`);stack.push({depth:it.depth,tag:it.tag});
        rows.push(`<li>${box}${inlineMd(it.text)}`);
      }
    }
    while(stack.length)rows.push(`</li></${stack.pop().tag}>`);
    out.push(rows.join(''));
    list=null;
  };
  let inCode=false,fenceChar='',codeLang='',codeBuf=[];
  for(let i=0;i<lines.length;i++){
    const raw=lines[i],line=raw.trim();
    const fence=line.match(/^(`{3,}|~{3,})\s*([A-Za-z0-9_+-]*)\s*$/);
    if(fence){
      if(inCode&&fence[1][0]===fenceChar){
        out.push(`<pre><code${codeLang?` class="language-${esc(codeLang)}"`:''}>${esc(codeBuf.join('\n'))}</code></pre>`);
        inCode=false;codeLang='';fenceChar='';codeBuf=[];
      }else if(!inCode){flushP();flushL();inCode=true;fenceChar=fence[1][0];codeLang=fence[2]||''}
      else codeBuf.push(raw);
      continue;
    }
    if(inCode){codeBuf.push(raw);continue}
    if(!line){flushP();flushL();continue}

    const rawBlock=mdRawBlock(line);
    if(rawBlock){flushP();flushL();out.push(rawBlock);continue}
    if(/^(-{3,}|\*{3,}|_{3,})$/.test(line)){flushP();flushL();out.push('<hr>');continue}

    const standalone=line.match(/^!\[([^\]]*)\]\(\s*([^\s>]+)(?:\s+["']([^"']*)["'])?\s*\)$/);
    if(standalone){
      flushP();flushL();
      const img=mdImage(standalone[1],standalone[2],standalone[3]);
      if(img){
        out.push(`<figure class="blog-figure">${img}${standalone[1]?`<figcaption>${inlineMd(standalone[1])}</figcaption>`:''}</figure>`);
      }else if(standalone[1]){
        /* An unsafe target keeps its alt text as words, exactly as the
           server does - a picture that silently vanishes is a bug report,
           words in its place are a sentence. */
        out.push(`<p>${inlineMd(standalone[1])}</p>`);
      }
      continue;
    }

    /* A pipe table: header row, then a separator of dashes and colons. */
    if(line.includes('|')&&i+1<lines.length&&/^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?$/.test(lines[i+1].trim())){
      flushP();flushL();
      const cells=row=>{
        let r=row.trim();
        if(r.startsWith('|'))r=r.slice(1);
        if(r.endsWith('|')&&!r.endsWith('\\|'))r=r.slice(0,-1);
        return r.split(/(?<!\\)\|/).map(c=>c.replace(/\\\|/g,'|').trim());
      };
      const head=cells(line);
      const aligns=cells(lines[i+1].trim()).map(spec=>{
        const a=spec.startsWith(':'),b=spec.endsWith(':');
        return a&&b?'center':b?'right':a?'left':'';
      });
      const rows=[];i+=2;
      while(i<lines.length&&lines[i].includes('|')){rows.push(cells(lines[i]));i++}
      i--;
      const cell=(tag,text,col)=>`<${tag}${aligns[col]?` style="text-align:${aligns[col]}"`:''}>${inlineMd(text)}</${tag}>`;
      const body=rows.map(r=>{const full=head.map((_,n)=>r[n]||'');return `<tr>${full.map((c,n)=>cell('td',c,n)).join('')}</tr>`}).join('');
      out.push(`<div class="blog-table-wrap"><table><thead><tr>${head.map((c,n)=>cell('th',c,n)).join('')}</tr></thead><tbody>${body}</tbody></table></div>`);
      continue;
    }

    const h=line.match(/^(#{1,6})\s+(.*)$/);
    if(h){flushP();flushL();out.push(`<h${Math.min(6,h[1].length+1)}>${inlineMd(h[2].replace(/#+\s*$/,''))}</h${Math.min(6,h[1].length+1)}>`);continue}

    const task=line.match(/^[-*+]\s+\[([ xX])\]\s+(.*)$/);
    const ul=line.match(/^[-*+]\s+(.*)$/);
    const ol=line.match(/^\d{1,3}[.)]\s+(.*)$/);
    if(task||ul||ol){
      flushP();
      const tag=(ol&&!task)?'ol':'ul';
      /* Two spaces, or a tab, per level - the same rule the server uses. */
      const depth=Math.min(3,Math.floor((raw.length-raw.trimStart().length)/2));
      if(!list)list=[];
      if(task)list.push({text:task[2],depth,tag:'ul',checked:task[1].toLowerCase()==='x'});
      else list.push({text:(ol||ul)[1],depth,tag,checked:null});
      continue;
    }

    if(line.startsWith('>')){
      flushP();flushL();
      const quote=line.replace(/^>\s?/,'');
      out.push(`<blockquote><p>${inlineMd(quote)}</p></blockquote>`);
      continue;
    }
    /* A line following text continues the paragraph, which is what keeps a
       wrapped sentence from becoming a run of one-line paragraphs. */
    para.push(line);
  }
  flushP();flushL();
  if(inCode&&codeBuf.length){
    out.push(`<pre><code${codeLang?` class="language-${esc(codeLang)}"`:''}>${esc(codeBuf.join('\n'))}</code></pre>`);
  }
  return out.join('\n');
}
function blogDate(value){
  if(!value)return '';
  const d=new Date(String(value).replace(' ','T'));
  if(isNaN(d))return String(value).slice(0,10).replace(/-/g,'/');
  const p=n=>String(n).padStart(2,'0');
  return `${d.getFullYear()}/${p(d.getMonth()+1)}/${p(d.getDate())}`;
}
function blogCard(a){
  const t=blogCopy();
  const tags=(a.tags||[]).slice(0,3).map(x=>`<span class="blog-tag">${esc(x)}</span>`).join('');
  return `<article class="blog-card"><a class="blog-card-link" href="#/blog/${esc(a.slug)}">
    <div class="blog-card-meta"><time datetime="${esc(String(a.published_at||'').slice(0,10))}">${esc(blogDate(a.published_at))}</time><span>${esc(a.reading_minutes||1)} ${esc(t.min_read)}</span></div>
    <h2>${esc(a.title)}</h2>
    <p>${esc(a.summary||'')}</p>
    ${tags?`<div class="blog-tags">${tags}</div>`:''}
  </a></article>`;
}
/* The index. Same frame as the catalog: .container, a .page-head, then the
   grid - so arriving here from the products tab looks like changing tabs and
   not like changing websites. */
function blogIndex(){
  const t=blogCopy();
  const list=blogPosts||[];
  return `<div class="container">
    <section class="page-head blog-head"><div class="eyebrow">${esc(t.blog_title)}</div>
      <h1>${esc(t.blog_h1a)} <span class="gradient">${esc(t.blog_h1b)}</span></h1>
      <p>${esc(t.blog_lede)}</p></section>
    <section class="blog-grid section-sm" style="padding-top:0">${list.map(blogCard).join('')||`<div class="blog-empty"><p>${esc(t.empty)}</p></div>`}</section>
  </div>`;
}
/* One article, rendered where the list was. The prose wrapper carries the
   article's own direction: an English post shown inside the Persian site must
   read left to right without turning the chrome around. */
function blogArticle(a){
  const t=blogCopy();
  const tags=(a.tags||[]).map(x=>`<span class="blog-tag">${esc(x)}</span>`).join('');
  const dir=String(a.language||'fa')==='fa'?'rtl':'ltr';
  const cover=a.cover?`<img class="blog-cover" src="${esc(a.cover)}" alt="${esc(a.title)}" loading="lazy" decoding="async">`:'';
  const notice=a.translated===false?`<p class="blog-notice" lang="${esc(a.language||'fa')}">${esc(t.source_note)}</p>`:'';
  return `<div class="container">
    <div class="blog-crumbs"><a href="#/blog">${esc(t.feed)}</a><span>/</span><span>${esc(a.title)}</span></div>
    <article class="blog-article">
      <header class="blog-article-head">
        <div class="blog-card-meta"><time datetime="${esc(String(a.published_at||'').slice(0,10))}">${esc(blogDate(a.published_at))}</time><span>${esc(a.reading_minutes||1)} ${esc(t.min_read)}</span></div>
        <h1>${esc(a.title)}</h1>
        <p class="blog-lede">${esc(a.summary||'')}</p>
        ${tags?`<div class="blog-tags">${tags}</div>`:''}
      </header>
      ${cover}${notice}
      <div class="blog-prose" dir="${dir}">${a.html||''}</div>
    </article>
    <p class="blog-back"><a href="#/blog">${ICON('back','dir-icon')} ${esc(t.back)}</a></p>
  </div>`;
}
/* The routes. Both are async: they render a placeholder first so the header
   does not sit on a blank page while the list loads, then replace it. The
   placeholder is the page frame, not a spinner, because on the static build
   the data is already in memory and the swap is a single frame. */
/* The blog's reading layout lives in blog.css, which the storefront does not
   link - a visitor who never opens a post should not download the rules for
   prose, tables and pull quotes. It is attached the first time this route is
   entered and then reused. Same file the server-rendered /blog/ pages link, so
   an article reads identically whichever one you arrive on; a second copy of
   these rules in styles.css is how the two would drift. */
function ensureBlogStyles(){
  if(ensureBlogStyles.done)return;
  ensureBlogStyles.done=true;
  if(document.querySelector('link[data-blog-css]'))return;
  const link=document.createElement('link');
  link.rel='stylesheet';
  link.setAttribute('data-blog-css','');
  link.href=assetUrl('blog.css');
  document.head.append(link);
}
async function blogRoute(slug){
  ensureBlogStyles();
  const t=blogCopy();
  if(slug){
    app.innerHTML=`<div class="container"><section class="page-head"><div class="eyebrow">${esc(t.blog_title)}</div><h1>${esc(t.blog_h1a)}</h1></section></div>`;
    const a=await loadBlogPost(slug);
    if(currentPath!=='/blog/'+slug)return;     // the visitor moved on while it loaded
    if(!a){
      app.innerHTML=`<div class="container"><section class="page-head"><h1>${esc(t.not_found)}</h1><p>${esc(t.not_found_hint)}</p></section><p class="blog-back"><a href="#/blog">${esc(t.back)}</a></p></div>`;
      return;
    }
    app.innerHTML=blogArticle(a);
    /* The tab says the site's name, not the article's headline: twelve open
       articles would otherwise give twelve different tabs with the brand in
       the tail, which is the one part a narrow tab truncates first. The
       headline is on the page, in the h1, where it can be read in full. */
    setSiteTitle();
    return;
  }
  app.innerHTML=`<div class="container"><section class="page-head"><div class="eyebrow">${esc(t.blog_title)}</div><h1>${esc(t.blog_h1a)} <span class="gradient">${esc(t.blog_h1b)}</span></h1><p>${esc(t.blog_lede)}</p></section><section class="blog-grid section-sm" style="padding-top:0"><div class="blog-empty"><p>${esc(t.loading)}</p></div></section></div>`;
  await loadBlogPosts();
  if(currentPath!=='/blog')return;
  app.innerHTML=blogIndex();
  setSiteTitle();
}

function confirmDialog(opts){
  const o = Object.assign({title:'', body:'', confirm:'', cancel:'', danger:false}, opts || {});
  return new Promise(resolve => {
    let done = false;
    const finish = answer => {
      if (done) return;
      done = true;
      document.removeEventListener('keydown', onKey, true);
      modalRoot.innerHTML = '';
      resolve(answer);
    };
    const onKey = e => {
      if (e.key === 'Escape') { e.preventDefault(); finish(false); }
      if (e.key === 'Tab') { /* keep focus inside the dialog */ }
    };
    modalRoot.innerHTML = `<div class="modal-overlay"><div class="modal modal-confirm" role="alertdialog"
      aria-modal="true" aria-labelledby="confirm-title" aria-describedby="confirm-body">
      <div class="modal-head"><div><h2 id="confirm-title">${esc(o.title)}</h2></div></div>
      <p id="confirm-body" class="confirm-body">${esc(o.body)}</p>
      <div class="confirm-actions">
        <button class="button button-quiet" data-confirm="0">${esc(o.cancel)}</button>
        <button class="button ${o.danger ? 'button-danger' : 'button-primary'}" data-confirm="1">${esc(o.confirm)}</button>
      </div></div></div>`;
    document.addEventListener('keydown', onKey, true);
    modalRoot.querySelectorAll('[data-confirm]').forEach(b => {
      b.onclick = () => finish(b.dataset.confirm === '1');
    });
    const overlay = modalRoot.querySelector('.modal-overlay');
    if (overlay) overlay.onclick = e => { if (e.target === overlay) finish(false); };
    const primary = modalRoot.querySelector('[data-confirm="1"]');
    if (primary) primary.focus();
  });
}

function toast(s){let x=document.createElement('div');x.className='toast';x.textContent=s;document.body.append(x);setTimeout(()=>x.remove(),3000)}function go(p){location.hash='#'+p}/* The sun/moon in the theme button, as inline SVG rather than a character.
   The old pair was ◐/☼: two pieces of astronomical notation that render at
   different weights in different fonts, read as a smudge at 15px, and meant
   nothing in the light theme — a half-filled circle looks like "partly dark"
   on a page that is already light. A drawn sun for light and a drawn moon for
   dark are the same optical weight as the other header icons and the label
   says what a press will do rather than what is showing now. */
const THEME_SUN='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="4.2"/><path d="M12 2.6v2.2M12 19.2v2.2M2.6 12h2.2M19.2 12h2.2M5.4 5.4l1.6 1.6M17 17l1.6 1.6M18.6 5.4L17 7M7 17l-1.6 1.6"/></svg>';
const THEME_MOON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20.5 14.3A8.6 8.6 0 0 1 9.7 3.5a8.6 8.6 0 1 0 10.8 10.8Z"/></svg>';
function paintThemeIcon(){
  const dark=document.documentElement.dataset.theme==='dark';
  const el=$('.theme-icon');
  if(!el)return;
  el.innerHTML=dark?THEME_MOON:THEME_SUN;
  const btn=el.closest('.theme-toggle');
  if(btn){
    /* The English string is the dictionary key, so the Persian comes from the
       dictionary too. Typing Persian here meant the theme button said one
       thing and the rest of the header said another, and the two fell out of
       step again the first time either was edited. */
    const label=(window.AXIA_T||(v=>v))(dark?'Switch to light theme':'Switch to dark theme');
    btn.setAttribute('aria-label',label);btn.setAttribute('title',label);
    /* The switch's own state. `role="switch"` is read out as on or off, so it
       has to mean "dark is on" - the thumb position and the spoken state are
       the same fact, and a screen reader that heard "off" while the thumb sat
       on the dark side would be describing a different control. */
    btn.setAttribute('aria-checked',dark?'true':'false');
    btn.dataset.theme=dark?'dark':'light';
  }
}
/* ------------------------------------------------------- low-power devices
   Frosted panels are the most expensive thing on this page. Every
   `backdrop-filter` makes the browser re-blur everything behind the element,
   and the page carries a sticky header, a stack of cards and a modal overlay
   that all do it. On a phone with 2GB of RAM and four cores that is the
   difference between scrolling smoothly and scrolling in steps.

   The signals are read once, before first paint, and written to the root as
   `data-perf="low"`; the stylesheet then drops the blurs, the large ambient
   gradients and the canvas layer. Nothing is removed from the markup, so a
   device that does not report any of these - most desktops, and Safari, which
   reports none of `deviceMemory` - keeps the full glass effect.

   A visitor can override either way with ?perf=low or ?perf=high, which is
   stored, because the detection is a guess and the person holding the phone
   is not. */
const PERF_KEY='axia-perf';
function detectLowPower(){
  try{
    const asked=new URLSearchParams(location.search).get('perf');
    if(asked==='low'||asked==='high'){localStorage.setItem(PERF_KEY,asked);return asked==='low'}
    const stored=localStorage.getItem(PERF_KEY);
    if(stored==='low'||stored==='high')return stored==='low';
  }catch(e){/* private mode: fall through to the detection */}
  /* `??` rather than a truthiness test: 0 cores is a possible report and it
     means "very slow", not "unknown". */
  const cores=navigator.hardwareConcurrency ?? 0;
  const memory=navigator.deviceMemory ?? 0;
  const saveData=!!(navigator.connection && navigator.connection.saveData);
  const conn=navigator.connection || navigator.mozConnection || navigator.webkitConnection;
  /* Save-Data is the visitor saying so outright, and is trusted alone. */
  if(saveData)return true;
  /* The connection is the other unambiguous signal: the glass is a paint cost
     on a slow device, and a 2G/3G report ("slow-2g", "2g", "3g") is that device
     saying it cannot keep up. `4g` is what every fast link reports, including
     fibre, so it is not evidence either way and is skipped. */
  if(conn && /(^|-)2g$|^3g$/.test(String(conn.effectiveType||'')))return true;
  /* Core and memory counts are circumstantial, and each browser reports them
     differently - Firefox caps `hardwareConcurrency` for privacy, Safari
     reports no `deviceMemory` at all - so the two are weighed together rather
     than trusted one at a time. The bars moved down for round 53: a phone with
     four cores and 2GB of RAM is a low-power phone, and it used to keep the
     glass. Anything at 4GB or above, or with six or more cores, still gets it. */
  /* Only a *reported* value can be weak. An unreported one (0) is unknown,
     not zero: a desktop that reports no cores and no memory used to score as
     the weakest possible device and lost the glass it could easily afford. */
  let weak=0, known=0;
  if(cores){
    known++;
    if(cores<=2)weak+=2;                 // two cores is unambiguous
    else if(cores<=4)weak+=1;
  }
  if(memory){
    known++;
    if(memory<=2)weak+=2;
    else if(memory<=4)weak+=1;
  }
  /* Nothing reported at all: keep the glass. The frame-rate watch behind this
     will take it off within a second and a half if the device is actually
     struggling, which is a better answer than assuming it is. */
  if(!known)return false;
  return weak>=3;
}
function applyPerformanceMode(){
  const low=detectLowPower();
  const root=document.documentElement;
  root.dataset.perf=low?'low':'high';
  return low;
}
/* The numbers a browser reports are a guess; the frame rate is the device
   answering the question itself.

   This is the case the detectors miss: a laptop with eight cores and 8GB that
   is throttled, or a tablet that reports its big cores and runs on little ones.
   For the first couple of seconds after load - which is when the page is
   heaviest, the first paint of every card and the ambient layers - a rolling
   median frame interval is watched. If most frames are slower than ~40fps the
   device is not keeping up, and the glass comes off the same way it would have
   on a 2-core phone: one `data-perf` attribute change, no reload, no layout
   shift.

   It only ever downgrades. A fast device is not promoted on the strength of
   two seconds of idle time, because the guess and the measurement can only
   disagree in the direction of "this really is slow" - and a visitor who
   explicitly asked for ?perf=high is never overridden. */
function watchFrameRate(){
  if(typeof requestAnimationFrame!=='function')return;
  try{ if(new URLSearchParams(location.search).get('perf')==='high')return;
       if(localStorage.getItem(PERF_KEY)==='high')return; }catch(e){}
  if(document.documentElement.dataset.perf==='low')return;
  const samples=[];
  let last=0, raf=0, frames=0;
  const stop=()=>{ if(raf)cancelAnimationFrame(raf); raf=0; };
  const tick=(now)=>{
    if(last){
      samples.push(now-last);
      frames++;
      /* Long enough to average over ~90 frames, short enough that a visitor
         feels the page ease rather than reads about it. */
      if(frames>=90){
        const sorted=samples.slice().sort((a,b)=>a-b);
        const median=sorted[Math.floor(sorted.length/2)]||0;
        if(median>25){                       // slower than ~40fps
          document.documentElement.dataset.perf='low';
          document.documentElement.dataset.perfWhy='frame-rate';
        }
        stop(); return;
      }
    }
    last=now;
    raf=requestAnimationFrame(tick);
  };
  /* Started after the first paint has had a chance to finish, so the initial
     layout cost is not mistaken for the device. */
  raf=requestAnimationFrame(()=>{ last=0; tick(performance.now?performance.now():Date.now()); });
  /* A tab left in the background stops producing frames; without this the
     measurement would hang half-finished forever. */
  document.addEventListener('visibilitychange',()=>{ if(document.hidden)stop(); },{once:false});
}
applyPerformanceMode();
watchFrameRate();
function themeInit(){let t=localStorage.getItem('axia-theme')||(matchMedia('(prefers-color-scheme: light)').matches?'light':'dark');document.documentElement.dataset.theme=t;paintThemeIcon()}
/* The administrator can choose what a first-time visitor sees. A visitor's own
   saved choice always wins - this only decides the default. */
function applyThemePreference(){if(!site.default_theme||localStorage.getItem('axia-theme'))return;const sys=site.default_theme==='system'?(matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'):site.default_theme;document.documentElement.dataset.theme=sys;const icon=paintThemeIcon()}/* The theme switch listens on the document, not on the button.
   It used to be bound to whatever .theme-toggle existed when this line ran.
   That worked on the storefront, whose header is in index.html, and failed on
   every page whose header is built later - the blog, where app.js runs before
   the header it is meant to control exists. The button was drawn, looked
   right, and did nothing; the theme never changed and nothing was stored.
   A delegated listener covers a button that is added at any time, by any
   page, including one added twice. */
/* The theme changes under a circle that grows from the control that was
   pressed, rather than in a single frame.

   The mechanism is the browser's own View Transition, not a clone of the page:
   `startViewTransition` snapshots the old picture, runs the callback, snapshots
   the new one, and animates between them. All this file has to supply is the
   origin - the button's centre - and the final radius, which has to reach the
   furthest corner of the window or the circle uncovers part of the screen and
   the change lands in two stages.

   Two fallbacks, both deliberate. A browser without the API gets the old
   instant change, which is correct, just less pretty. A visitor who asked for
   reduced motion gets it too: a screen-filling wipe is exactly the sort of
   full-page movement that setting exists to stop. */
function switchTheme(event){
  const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  const apply = () => {
    document.documentElement.dataset.theme = next;
    localStorage.setItem('axia-theme', next);
    paintThemeIcon();
  };
  const btn = event && event.target && event.target.closest ? event.target.closest('.theme-toggle') : null;
  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (!btn || reduced || typeof document.startViewTransition !== 'function') { apply(); return; }
  const box = btn.getBoundingClientRect();
  const x = box.left + box.width / 2;
  const y = box.top + box.height / 2;
  /* The radius that covers the window from that centre: the distance to the
     furthest corner, which is not simply half the diagonal unless the origin
     happens to be the middle of the screen. */
  const radius = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));
  document.documentElement.style.setProperty('--theme-x', `${Math.round(x)}px`);
  document.documentElement.style.setProperty('--theme-y', `${Math.round(y)}px`);
  document.documentElement.style.setProperty('--theme-r', `${Math.round(radius)}px`);
  document.documentElement.dataset.themeWipe = '1';
  const transition = document.startViewTransition(apply);
  /* The flag is what turns the animation on; it is cleared when this run
     finishes, so a later route change or a browser-initiated snapshot does not
     inherit a circle from a click that happened minutes ago. */
  const done = () => { document.documentElement.removeAttribute('data-theme-wipe'); };
  transition.finished.then(done, done);
}
document.addEventListener('click', event => {
  if (!event.target.closest || !event.target.closest('.theme-toggle')) return;
  switchTheme(event);
});
async function refresh(){try{let x=await api('/api/me');me=x.user;csrf=x.csrf}catch{me=null}let b=$('#accountButton');if(b){const isAdmin=!!me&&me.role==='admin';const label=me?(isAdmin?'Admin panel':'My account'):'Sign in';b.setAttribute('aria-label',label);b.title=label;b.innerHTML='<span class="account-icon">'+ICON(isAdmin?'dashboard':'user')+'</span>';b.classList.toggle('is-signed-in',!!me);}/* The account button goes to the storefront, whichever page it is pressed on.
   `go('/account')` sets location.hash, which is a route into the document you
   are already on - fine on the storefront, and wrong on an article page,
   where it produced /blog/#/account: a URL that does not exist. Nothing
   happened and nothing reported it, so a signed-in visitor pressing the
   account button on the blog got no response at all. Signed out was fine,
   because the sign-in dialog is drawn into this document.
   The account page is a route of the storefront, so the address is that
   page, with the deploy base in front of it. */
b&&(b.onclick=()=>{
  if(!me)return openAuth();
  /* Both destinations belong to the storefront, whichever page the button is
     pressed on. This used to be `go('/account')`, which sets location.hash -
     a route into the document you are already on. That is right on the
     storefront and wrong on the blog, where it produced /blog/#/account: a
     URL that does not exist. Nothing rendered, nothing reported an error, and
     a signed-in visitor pressing the account button on the blog got no
     response at all. Signed out was unaffected, because the sign-in dialog is
     drawn into the current document.
     assetUrl('') is the site root - it accounts for the deploy base and for
     the page being under /blog/ or /admin/ - so the account page and the
     admin panel resolve to the same place from every page. */
  /* On the storefront itself the hash route is already the account page, and
     go() gets there without a page load. Only somewhere else - the blog, an
     article - does the trip have to start from the site root. */
  if(me.role==='admin')return location.assign(assetUrl('admin/'));
  if(IS_SHOP)return go('/account');
  location.assign(assetUrl('')+'#/account');
});}

/* The AURION entry is the one label this page cannot look up in the dictionary
   - see NAV_FA - so it comes from navLabel here too rather than being written
   out again in Latin. */
/* Maintenance mode, as a page.

   It is deliberately not built on sectionOff(): that page says a *section* is
   hidden and offers the way back into the rest of the site, which is true when
   one page is being rewritten and false when the whole site is. This one says
   what is happening, says when to come back - in the operator's own words,
   which is why the message is a setting - and keeps the way in for whoever is
   running the work: the console is a separate document and stays reachable.

   The header and the footer are drawn around it by the same shell as every
   other route, so the site still looks like itself. */
function maintenancePage(){
  const msg=String(site.maintenance_message||'').trim()
    || 'We are making a few changes. The site will be back shortly.';
  const fa=document.documentElement.lang==='fa';
  return `<div class="container"><section class="page-head maintenance-head">
    <div class="eyebrow">${esc(fa ? 'در حال به‌روزرسانی' : 'MAINTENANCE')}</div>
    <h1>${esc(msg)}</h1>
    <p>${esc(fa ? 'در این فاصله می‌توانید از راه‌های تماس با ما در ارتباط باشید.'
               : 'You can still reach us through the contact details below.')}</p>
    <a class="button button-quiet" href="#/contact">${esc(fa ? 'تماس با ما' : 'Contact us')}${ICON('arrow','dir-icon')}</a>
  </section></div>`
}
/* Whether a route is closed for maintenance right now.
   The console is never closed - an operator locked out of the console by their
   own switch has no way to turn it off - and neither is the contact page when
   the message tells a visitor to use it. Everything else is. */
function underMaintenance(path){
  if(!site.maintenance_mode)return false;
  if(path==='/contact')return false;
  return true
}
function sectionOff(name){const label=({about:'About',services:'Services',contact:'Contact',catalog:'Products'})[name]||(name==='aurion'?navLabel('aurion',document.documentElement.lang):null)||'This page';return `<div class="container"><section class="page-head"><div class="eyebrow">SECTION HIDDEN</div><h1>${label} is not<br><span class="gradient">published right now.</span></h1><p>An administrator has hidden this section of the site. The rest of AXIASOFT is still available.</p><a class="button button-primary" href="#/">Return home${ICON('arrow','dir-icon')}</a></section></div>`}
/* The strip of promises directly under the hero buttons. It used to be four
   static spans spread across the width; they now travel as one continuous line,
   the way a broadcast ticker does, and the direction follows the page: the
   track is laid out in document order, so in Persian it slides toward the left
   edge and in English toward the right, which is the direction readers of each
   language already move.

   The list is written twice and the track is scrolled by exactly 50%. That is
   what makes the loop invisible: at -50% the second copy sits precisely where
   the first one started, so the jump back to 0 cannot be seen. The animation
   pauses on hover and on focus so a visitor who wants to read a line can, and
   it is switched off entirely under prefers-reduced-motion, where the strip
   falls back to the old static row. */
const TRUST_LINES = ['Custom by design', 'Security-minded', 'Thoughtful delivery', 'Built to evolve'];
/* How many copies of the list the belt starts with.

   The scroll translates the track by -50% and restarts, which is seamless only
   if the track is exactly two identical halves and a half is at least as wide
   as the strip. Two copies of these four lines come to about 1330px, so on a
   1440px screen the first half ran out before the strip did: the last item
   scrolled past the edge, the belt kept moving through empty space, and the
   strip visibly "ran out" and snapped back. That is the gap the visitor saw.

   Four is a floor, not a promise: a fixed number cannot know the screen it is
   being read on, and 2650px per half is a third of a 5120px monitor. So the
   halves are also identical - which is the only property the animation needs -
   and paceTrustMarquee() adds whole copies to each until half the track is
   wider than the window it is in. */
const TRUST_COPIES = 4;
function trustMarquee(){
 const one = TRUST_LINES.map(x=>`<span><i>✦</i>${x}</span>`).join('');
 /* Two identical halves is the shape the animation requires: it translates
    the track by exactly half its width, so half has to be the copy the other
    half continues. How many copies go in each half is decided after layout,
    by paceTrustMarquee() below - four short lines are narrower than a
    desktop screen, and a half that does not fill the window shows the seam. */
 /* The copy is kept on the element, not rebuilt from TRUST_LINES later: the
    pacer needs exactly the markup that is in the track, and a second join()
    is a second place for the two to disagree. Escaped, because the lines are
    operator-editable text. */
 return `<div class="trust-strip" aria-label="What AXIASOFT promises" data-trust-copy="${esc(one)}"><div class="trust-track">${one}${one}</div></div>`;
}
/* Make the belt long enough to fill the window, then set its speed.

   Two separate problems, both measured rather than guessed.

   First the length. The animation moves the track by half its width and the
   halves are identical, so the loop is seamless - but only while a half is
   at least as wide as the strip. Four short lines come to about 1577px, which
   fills a laptop and leaves the right third of a 2560px monitor empty at the
   end of every cycle. So the half is topped up a whole copy at a time until it
   covers the viewport; whole copies keep the halves identical.

   Then the speed. A fixed duration over a longer track is a faster belt: 38s
   across 2650px is 70px/s, and across 5000px it is 130. Measured pixels per
   second, converted back into a duration, is the same motion on every screen.

   Both numbers come from layout, so this cannot be part of the template
   string - it runs after the strip is in the document. */
const TRUST_SPEED_PX_PER_S = 46;
function paceTrustMarquee(root){
  const scope = root && root.querySelector ? root : document;
  const strip = scope.querySelector('.trust-strip');
  const track = strip && strip.querySelector('.trust-track');
  if (!strip || !track) return;
  const one = (strip.dataset.trustCopy || '');
  if (!one) return;
  const viewport = strip.clientWidth || document.documentElement.clientWidth || 0;
  /* Start from the two copies in the markup and add copies until half the
     track is wider than the strip. The guard stops a pathological loop (a
     hidden strip measuring 0, or a copy that measures 0). */
  let perHalf = 2;
  while (perHalf < 64) {
    track.innerHTML = one.repeat(perHalf) + one.repeat(perHalf);
    if (!viewport || track.scrollWidth / 2 >= viewport) break;
    perHalf += 1;
  }
  const travel = track.scrollWidth / 2;
  if (!travel) return;
  track.style.setProperty('--trust-duration', `${Math.round(travel / TRUST_SPEED_PX_PER_S)}s`);
}
/* The window changes, the belt does not: a strip that filled a laptop leaves a
   gap on a monitor plugged in over lunch. Re-measured on resize, debounced
   because resize fires in bursts and every pass reads layout. */
let trustResizeTimer = 0;
window.addEventListener('resize', () => {
  clearTimeout(trustResizeTimer);
  trustResizeTimer = setTimeout(() => {
    if (document.querySelector('.trust-strip')) paceTrustMarquee(document);
    /* The brand belt has the same problem and the same answer: a belt that
       filled a laptop leaves the seam showing on a monitor plugged in later. */
    if (document.querySelector('.brand-belt')) paceBrandMarquee(document);
  }, 150);
});

/* The catalog's categories are the operator's, not this file's. They arrive in
   the settings document the console writes; an empty list means the catalog is
   not split up at all, and the tab row disappears rather than showing tabs that
   would filter to nothing. Four was the old hardcoded shape, so the card grid
   still looks right with none, two or four. */
/* AURION joins the tab row as a category of its own.
   It is a product concept like any other, but it has a page with plans, a FAQ
   and its own framing, so it never carried a row in the grid - opening the
   catalog gave no sign that AURION existed at all. It gets a tab now; the tab
   shows the AURION card, and the card opens the product the same way any
   other card does. `AURION_TAB` is not a real category id, so it cannot
   collide with one an operator defines.

   Declared here rather than beside catalog(), which reads it: a `const` in the
   module scope is hoisted but stays uninitialised until its own line runs, so
   rendering the catalog before that line threw
   "Cannot access 'AURION_TAB' before initialization" and the products page
   came out blank. */
const AURION_TAB = 'aurion';
function siteCategories(){
 const list = Array.isArray(site.categories) ? site.categories : [];
 return list.filter(c=>c&&c.id&&c.name).map(c=>({
  id:String(c.id),
  // The Persian label is only used when the page is in Persian and the
  // operator supplied one; otherwise the English name stands, which is the
  // same fallback brands.js uses for its own labels.
  label: document.documentElement.lang==='fa' && c.nameFa ? String(c.nameFa) : String(c.name)
 }));
}
/* The icon and the one-line blurb used to live beside the two hardcoded cards.
   They are keyed by category id now, so a renamed or new category still gets a
   sensible door: an unknown id falls back to a neutral glyph and the generic
   line rather than rendering blank. */
/* A product stores the category id; this is what turns it back into the label
   the operator wrote, in the current language. It is used anywhere a category
   appears as a word rather than a filter value — the card badge, the detail
   eyebrow — because printing 'websites' next to a product title looks like a
   bug even though it is the stored value. */
function categoryLabel(id){
 const cat = siteCategories().find(c=>c.id===String(id||''));
 if(!cat) return String(id||'');
 return cat.label;
}
/* AURION is the showcase concept rather than a catalog category, so every place
   that hides it from the product grid asks this instead of comparing against a
   display name. */
function isAurion(p){return String(p&&p.category||'').toLowerCase()==='aurion';}
/* The AURION questions come from the console (site settings, key `faq`) so an
   operator can reword an answer without a deploy. An empty list is a real
   answer - the section is omitted - which is why this returns [] rather than
   falling back to the old hardcoded trio. */
function faqList(){const list=Array.isArray(site&&site.faq)?site.faq:[];return list.filter(x=>x&&x.q&&x.a)}

const CATEGORY_COPY = {
 websites: [ICON('globe'), 'Brand-led digital experiences built to turn visits into meaningful connections.'],
 applications: [ICON('mobile'), 'Useful mobile products, shaped around the people and teams who use them.']
};
function categoryCards(){
 // Each card is a door into a section an administrator can switch off, so a
 // hidden section must not be advertised here either - the grid then simply
 // carries the sections that are still published.
 /* A door is only drawn when there is something behind it. The landing page
    used to advertise every category the operator had defined, so a site whose
    only products were websites still offered an Applications door that opened
    an empty grid. The catalog's own tab row has always filtered this way; the
    front page now agrees with it. */
 const cats = siteCategories().filter(c=>products.some(p=>p.category===c.id&&!isAurion(p))).map(c=>{
  const [icon, copy] = CATEGORY_COPY[c.id] || [ICON('package'), 'Products built around a clear purpose and shaped with you.'];
  return `<a href="#/products?category=${encodeURIComponent(c.id)}" class="card category-card tilt-hover mouse-light"><div class="category-icon">${icon}</div><h3>${esc(c.label)}</h3><p>${esc(copy)}</p><span class="arrow-link">${ICON('arrow','dir-icon')}</span></a>`;
 });
 if (visible('show_aurion')) cats.push(`<a href="#/aurion" class="card category-card tilt-hover mouse-light"><div class="category-icon">${ICON('layers')}</div><h3>AURION</h3><p>A considered showcase for our MetaTrader companion software concept.</p><span class="arrow-link">${ICON('arrow','dir-icon')}</span></a>`);
 const cards = visible('show_catalog') ? cats.join('') : (visible('show_aurion') ? cats.slice(-1).join('') : '');
 return cards?`<section class="section"><div class="section-heading"><div><div class="eyebrow">What we make</div><h2>Digital, with intention.</h2></div><p>From the first sketch to the system behind it, we bring product thinking and engineering together.</p></div><div class="category-grid">${cards}</div></section>`:''}
/* The mark, the orbit and the two tags were the whole right-hand column of the
   hero. They now sit directly under the landing strip, so the page opens on the
   copy, answers "what is this" with the three doors, and only then shows the
   emblem that stands behind them. It is centred because it is no longer a
   column beside text — it is the full width of the page.

   The tags are absolutely positioned against .hero-art, so they keep that
   wrapper; it is only being used as their positioning box now. */
function brandMark(){return `<section class="section-sm brand-mark-section"><div class="brand-mark-stage"><div class="hero-art"><div class="hero-orbit"></div><div class="hero-logo tilt-hover"><img src="/AxiaPlatform/brand/axiasoft-original.webp" alt="Original AXIASOFT logo, shown as a glossy three-dimensional mark" draggable="false" decoding="async"></div><div class="orbit-tag tag-one">Digital craft<b>Built around your goals</b></div><div class="orbit-tag tag-two">Engineering<b>Clarity at every step</b></div></div><div class="hero-note"><span class="status-dot"></span> Independent thinking. Intentional engineering.</div></div></section>`}

function home(){return `<div class="container"><section class="hero hero-solo"><div class="hero-copy"><h1 class="headline"><span>${esc(site.hero_title)}</span><br><span class="gradient">${esc(site.hero_accent)}</span></h1><p class="subhead">${esc(site.hero_subtitle)}</p><div class="hero-actions"><a class="button button-primary" href="#/products">Explore products${ICON('arrow','dir-icon')}</a><a class="button button-quiet" href="#/contact">Start a project</a></div></div></section>${trustMarquee()}${categoryCards()}${brandMark()}<section class="section-sm"><div class="two-col two-col-single"><div><div class="eyebrow">A better way to build</div><h2 class="headline" style="font-size:clamp(31px,4vw,45px)">Technology should feel <span class="gradient">human.</span></h2><p class="subhead" style="font-size:13px">We pair clear communication with dependable engineering. Every engagement starts with understanding the problem—not pushing a pre-built answer.</p><div class="feature-list">${['Modern, maintainable stacks','Custom to your workflow','Security-conscious delivery','Support that stays human'].map(x=>`<div class="feature-item"><span class="check">${ICON('check')}</span>${x}</div>`).join('')}</div><a class="button button-quiet" style="margin-top:25px" href="#/about">Get to know us${ICON('arrow','dir-icon')}</a></div></div></section><section class="section-sm"><div class="section-heading"><div><div class="eyebrow">A clear path forward</div><h2>Built together, step by step.</h2></div></div><div class="process">${[['01','Listen','Understand your goals'],['02','Define','Shape scope and priorities'],['03','Design','Map flows and direction'],['04','Build','Engineer in iterations'],['05','Validate','Test, refine and secure'],['06','Deliver','Launch and improve']].map(x=>`<div class="step"><span class="step-num">${x[0]} / 06</span><h3>${x[1]}</h3><p>${x[2]}</p></div>`).join('')}</div></section><section class="section-sm"><div class="card cta-band"><div><h2>Have something good in mind?</h2><p>Tell us what you're trying to solve. We'll figure out the right next step together.</p></div><a class="button button-primary" href="#/contact">Start a conversation${ICON('arrow','dir-icon')}</a></div></section></div>`}
/* The artwork on a product card and at the top of a product page.
 *
 * Three cases, in order of preference:
 *   1. the product has a cover, so show it;
 *   2. it has no cover but belongs to a brand, so show that brand's logo — this
 *      is what the administrator asked for: a product with no picture should
 *      still look deliberate, not empty;
 *   3. neither, so show the AXIASOFT emblem on the generated plate.
 *
 * Every branch renders the same box, so covers of different shapes and the logo
 * fallbacks all occupy one size and the grid never jumps.
 */
function productArt(p){
  const brand=brandForProduct(p);
  const label=brand?brand.name:'AXIA';
  /* A cover may be stored root-relative or base-relative; a bare filename would
     resolve against the current route, so it is passed through assetUrl. */
  const cover=p.cover?assetUrl(p.cover):'';
  /* assetUrl() returns a root-relative path for a stored relative name and the
     URL unchanged for an absolute one, so both shapes have to count as usable.
     Testing for '//' alone silently demoted every existing cover to the logo
     fallback. */
  if(cover&&/^(?:(?:https?:)?\/\/|\/)/i.test(cover)){
    return `<div class="product-cover has-image"><img src="${esc(cover)}" alt="${esc(p.title)}" loading="lazy" decoding="async" onerror="this.closest('.product-cover').classList.add('cover-failed')"><span class="cover-label">${esc(label)}</span></div>`
  }
  /* No cover: the brand's logo stands in for it. A brand without a logo falls
     back to its mark, and a product with neither brand gets the studio emblem,
     so this branch always draws something. */
  const fallback=brand?(brand.logo||brand.mark||''):'';
  if(brand&&fallback){
    return `<div class="product-cover is-emblem"><img class="cover-emblem" src="${esc(assetUrl(fallback))}" alt="${esc(brand.name)} logo" loading="lazy" decoding="async" onerror="this.closest('.product-cover').classList.add('cover-failed')"><span class="cover-label">${esc(label)}</span></div>`
  }
  /* The brand has no artwork. The monogram is drawn at emblem size, in the
     same slot, so a catalog of image-less brands still reads as a grid of
     pictures rather than four identical empty plates. */
  if(brand){
    return `<div class="product-cover is-emblem"><span class="cover-glyph" style="--glyph-accent:${esc(brand.accent||'#1f5fa8')}">${esc((brandName(brand)||brand.name||'·').trim()[0].toUpperCase())}</span><span class="cover-label">${esc(label)}</span></div>`
  }
  return `<div class="product-cover is-default"><img class="cover-emblem" src="${esc(assetUrl('brand/axiasoft-original.webp'))}" alt="AXIASOFT logo" loading="lazy" decoding="async" onerror="this.closest('.product-cover').classList.add('cover-failed')"><span class="cover-label">AXIA / ${esc(p.category)}</span></div>`}/* The whole card opens the product. Actions inside it (Details, Preview,
   Request) keep their own behaviour because the handler ignores clicks that
   land on a control. */
/* AURION has a page rather than a catalog row, so its tab needs a card that
   is built to look and behave like the others. `data-aurion-card` is what the
   click handler and the keyboard handler look for. */
function aurionCard(){
  return `<article class="card product-card tilt-hover mouse-light aurion-product-card" data-aurion-card tabindex="0" role="link" aria-label="AURION">`
    + `<div class="product-cover aurion-cover"><span class="cover-mark">${ICON('layers')}</span></div>`
    + `<div class="product-info"><div class="product-top"><span class="badge">Showcase</span><span class="badge badge-live"><span class="dot"></span> Concept</span></div>`
    + `<h3>AURION</h3><p>A focused companion software concept for working with trading robots through the MetaTrader environment.</p>`
    + `<div class="product-actions"><a class="button button-quiet" href="#/aurion">Details</a><a class="button button-outline" href="#/aurion/plans">Plans</a><button class="button button-primary" data-aurion-open>Open${ICON('arrow','dir-icon')}</button></div></div></article>`;
}
function card(p){return `<article class="card product-card tilt-hover mouse-light" data-open-product="${esc(p.slug)}" tabindex="0" role="link" aria-label="${esc(p.title)}">${productArt(p)}<div class="product-info"><div class="product-top"><span class="badge">${esc(categoryLabel(p.category))}</span><span class="badge badge-live"><span class="dot"></span> ${p.status==='available'?'Available':'Showcase'}</span></div><h3>${esc(p.title)}</h3><p>${esc(p.summary)}</p>${visible('show_prices')?`<div class="product-price">${esc(p.price_label)}</div>`:''}<div class="product-actions"><a class="button button-quiet" href="#/products/${esc(p.slug)}">Details</a><button class="button button-outline" data-preview="${esc(p.slug)}">Preview</button><button class="button button-primary" data-order="${p.id}">Request${ICON('arrow','dir-icon')}</button></div></div></article>`}
function catalog(){const brand=currentBrand();const cats=siteCategories();/* Read at render time: `products` and `site` are filled after load, and a
   value captured at module scope would be the empty array from before it. */
const aurionProducts=products.filter(p=>isAurion(p));
const hasAurion=visible('show_aurion');
/* Choosing the AURION tab narrows the grid to AURION rather than adding it
   to everything: a tab that filters is a filter, and mixing one showcase
   concept into a list of buildable products would make the grid lie about
   what can be ordered. */
let rows=productFilter===AURION_TAB
  ? aurionProducts.filter(p=>!brand||brandMatches(brand,p))
  : products.filter(p=>!isAurion(p)&&(productFilter==='All'||p.category===productFilter)&&(!brand||brandMatches(brand,p)));
if(productFilter===AURION_TAB&&!rows.length&&hasAurion)rows=null;/* The tab row prints one tab per category the operator published, then the
   "All" reset. With no categories there is nothing to filter by, so the row is
   dropped instead of showing a lone "All" button. A tab whose category holds no
   published product is filtered out too: a tab that opens an empty grid is
   worse than no tab. */
/* The categories are a drawer now, not a row of tabs.

   A row of pills across the top of the grid only scales while the operator has
   three or four categories: the fifth one wraps to a second line and the row
   starts to look like a paragraph of buttons. Worse, it sat between the page
   title and the products, pushing the first card down the page.

   The drawer holds the same list - All, then one entry per category the
   operator defined, then AURION - with the count beside each, so the visitor
   can see what is behind a door before opening it. It is opened by the button
   that replaces the row, and it is a real dialog: focus moves into it, Escape
   and the backdrop close it, and the button says which category is showing.

   Nothing about the grid changed. The cards, the product order, the brand
   strip and the CTA are the same markup; only the way you pick a category did. */
const shownCats=cats.filter(c=>products.some(p=>p.category===c.id&&!isAurion(p)));
const activeLabel=productFilter===AURION_TAB?'AURION'
  :productFilter==='All'?AXIA_T('All')
  :(shownCats.find(c=>c.id===productFilter)||{}).label||String(productFilter);
const drawerHtml=(shownCats.length||hasAurion)?`<div class="catalog-bar"><button type="button" class="catalog-drawer-btn" id="catalog-drawer-btn" aria-haspopup="dialog" aria-expanded="false" aria-controls="catalog-drawer">${ICON('layers','drawer-icon')}<span class="catalog-drawer-label">${esc(AXIA_T('Browse by category'))}</span><span class="catalog-drawer-current">${esc(activeLabel)}</span>${ICON('chevron','drawer-caret')}</button></div>`:'';return `<div class="container"><section class="page-head"><div class="eyebrow">The AXIASOFT catalog</div><h1>Made to move you <span class="gradient">forward.</span></h1><p>Explore our product concepts and development starting points. Every engagement can be shaped to fit your goals.</p></section>${drawerHtml}${brandStrip()}<hr class="catalog-rule" aria-hidden="true"><div class="product-grid">${rows===null?aurionCard():rows.map(card).join('')}</div>${(rows===null?1:rows.length)?'':'<div class="empty-state catalog-empty">No products published yet. New products are added from the admin console, each with its own GitHub preview link.</div>'}<section class="section-sm"><div class="card cta-band"><div><h2>Need something more specific?</h2><p>Tell us about the custom product you have in mind.</p></div><a class="button button-primary" href="#/contact">Discuss your project${ICON('arrow','dir-icon')}</a></div></section></div>`}
function detail(p){return `<div class="container"><div style="padding-top:34px"><a class="back-link" href="#/products">${ICON('back','dir-icon')} Back to products</a></div><div class="product-detail"><div class="card detail-visual">${productArt(p)}</div><div class="detail-copy"><div class="eyebrow">AXIA PRODUCT</div><h1>${esc(p.title)}</h1><p>${esc(p.description)}</p><div class="detail-meta"><span class="badge">Responsive by design</span><span class="badge">Custom scope</span></div><h3>What it can include</h3><div class="detail-features">${p.features.map(f=>`<div><span class="check">${ICON('check')}</span>${esc(f)}</div>`).join('')}</div><h3>Technology direction</h3><div class="detail-meta">${p.technologies.map(t=>`<span class="badge">${esc(t)}</span>`).join('')}</div>${visible('show_prices')?`<div class="price-box"><div><small>Indicative starting point</small><strong>${esc(p.price_label)}</strong></div><span class="badge">Scope confirmed together</span></div>`:''}${isAurion(p)?`<a class="button button-primary button-block" href="#/aurion">View AURION showcase${ICON('arrow','dir-icon')}</a>`:`<button class="button button-primary button-block" data-order="${p.id}">Request this product${ICON('arrow','dir-icon')}</button>`}<p style="font-size:9px;color:var(--faint);margin-top:12px">No payment is taken here. Scope and any quotation are confirmed before work begins.</p></div></div>${safePreview(p.github_url)?`<div class="card" style="padding:24px;margin-bottom:70px"><div class="eyebrow">Live preview</div><h3 style="font-weight:550">See it on GitHub</h3><p class="preview-disclaimer">This product is presented by its own repository. The link opens in a new tab.</p><a class="button button-primary" href="${esc(safePreview(p.github_url))}" target="_blank" rel="noopener noreferrer">Open preview${ICON('arrow','dir-icon')}</a><p style="font-size:9px;color:var(--faint);margin-top:12px;word-break:break-all">${esc(p.github_url)}</p></div>`:`<div class="card" style="padding:24px;margin-bottom:70px"><div class="eyebrow">See the direction</div><h3 style="font-weight:550">Concept preview</h3><p class="preview-disclaimer">Demonstration content only—not a live customer website or functioning application.</p><div class="preview-frame"><div class="preview-toolbar"><i class="preview-dot"></i><i class="preview-dot" style="background:#ffc457"></i><i class="preview-dot" style="background:#51c99e"></i><span style="margin-left:12px">AXIASOFT concept · ${esc(p.slug)}</span></div><div class="preview-body"><div style="font-size:10px;letter-spacing:.12em;color:#337ada">PRODUCT CONCEPT</div><h2>${esc(p.title)}<br><span style="color:#377cd8">designed around you.</span></h2><p>${esc(p.summary)} This is a demonstration of visual direction only.</p><button style="background:#286fcd;color:white;border:0;padding:12px 18px;border-radius:7px">Discover more</button></div></div></div>`}</div>`}
function aurionWorkflowCards(){return `<div class="category-grid"><article class="card category-card tilt-hover mouse-light workflow-card"><div class="category-icon">${ICON('terminal')}</div><h3>MetaTrader environment</h3><p>AURION is presented as a concept for the MetaTrader ecosystem. No broker connection or live integration is enabled.</p></article><article class="card category-card tilt-hover mouse-light workflow-card"><div class="category-icon">${ICON('user')}</div><h3>Operator-led</h3><p>Product direction focuses on clarity, deliberate setup and keeping the operator in control.</p></article><article class="card category-card tilt-hover mouse-light workflow-card"><div class="category-icon">${ICON('shield')}</div><h3>Risk-aware</h3><p>Trading involves risk. This symbolic showcase does not execute trades and is not financial advice.</p></article></div>`}
/* The four showcase durations, in one place. The AURION page shows them as a
   strip; /aurion/plans shows the same cards with the long-form reasoning, so
   the two can never disagree about what is on offer. */
const AURION_PLANS=[['1','Month','A single project window. Enough to see how the workflow fits the way you already operate.'],['3','Months','The usual choice for a first evaluation, long enough to cover a full strategy cycle.'],['6','Months','For a team comparing several robot setups without rebuilding the workspace each time.'],['12','Months','A year of presentation access, for reviewing a book that changes with the market.']];
function aurionPlanGrid(){return `<div class="package-grid">${AURION_PLANS.map(x=>`<div class="card package"><div class="license-icon">${ICON('star')}</div><div class="package-duration">${x[0]}</div><div class="package-unit">${x[1]} / showcase</div><p>Concept features and presentation access.</p><button class="button button-quiet button-block" data-aurion-presentation>Presentation only</button></div>`).join('')}</div>`}
function aurionPlans(){return `<div class="container"><div style="padding-top:34px"><a class="back-link" href="#/aurion">${ICON('back','dir-icon')} Back to AURION</a></div><section class="page-head"><div class="eyebrow">AURION plans</div><h1>Four windows,<br><span class="gradient">one workspace.</span></h1><p>AURION is a concept for reading trading robots inside MetaTrader. These are the presentation durations it is being designed around. Nothing here is purchasable: the cards describe direction, not a product you can buy today.</p></section><section class="section-sm">${aurionPlanGrid()}</section><section class="section-sm"><div class="section-heading"><div><div class="eyebrow">What each one covers</div><h2>The same workspace, for longer.</h2></div><p>Every duration includes the full concept, not a reduced version of it.</p></div><div class="plan-table-wrap card"><table class="plan-table"><thead><tr><th>Duration</th><th>Best for</th><th>What changes</th></tr></thead><tbody>${AURION_PLANS.map(x=>`<tr><td><b>${x[0]} ${x[1]}</b></td><td>${esc({1:'A first look at the workflow',3:'A full strategy cycle',6:'Comparing several robot setups',12:'A book that shifts with the market'}[Number(x[0])]||'Extended review')}</td><td>${esc(x[2])}</td></tr>`).join('')}</tbody></table></div></section><section class="section-sm"><div class="section-heading"><div><div class="eyebrow">Before you ask</div><h2>Questions these plans raise.</h2></div></div><div class="plan-faq">${faqList().map(x=>`${faqItem(document.documentElement.lang==='fa'?(x.qFa||x.q):x.q, document.documentElement.lang==='fa'?(x.aFa||x.a):x.a)}`).join('')}</div></section><div class="symbolic-note" style="margin-bottom:70px">No live trading, broker connection, automated execution, real license activation or payment processing.</div></div>`}

function aurion(){return `<div class="container"><section class="aurion-hero"><div><div class="eyebrow">A product by AXIASOFT</div><h1 class="headline" style="font-size:clamp(48px,7vw,76px);margin:17px 0">AURION<span class="gradient">.</span></h1><p class="subhead">A focused companion software concept for working with trading robots through the MetaTrader environment.</p><div class="symbolic-note"><b>Showcase only.</b> Trading execution, broker connections, license purchase, generation and activation are not operational.</div><a class="button button-quiet" href="#/aurion/plans">View the AURION plans${ICON('arrow','dir-icon')}</a></div><div class="aurion-logo"><div class="aurion-orbit"></div><div class="aurion-orbit two"></div><div class="aurion-core aurion-logo-hover tilt-hover"><img src="/AxiaPlatform/brand/aurion-original.webp" alt="Original AURION logo with its symbol and wordmark" draggable="false" loading="lazy" decoding="async"></div></div></section><section class="section-sm"><div class="section-heading"><div><div class="eyebrow">A clearer workflow</div><h2>Designed for focused work.</h2></div><p>Product direction built around clarity, compatibility and operator oversight.</p></div>${aurionWorkflowCards()}</section><section class="section-sm" id="aurion-packages"><div class="section-heading"><div><div class="eyebrow">Plans</div><h2>Choose a display duration.</h2></div><p>Illustrative package cards only. No payment, license or activation is created.</p></div>${aurionPlanGrid()}<div class="symbolic-note">No live trading, broker connection, automated execution, real license activation or payment processing.</div><div class="plans-more"><a class="button button-quiet" href="#/aurion/plans">Open the full plan details${ICON('arrow','dir-icon')}</a></div></section><section class="section-sm"><div class="section-heading"><div><div class="eyebrow">Questions</div><h2>Frequently asked.</h2></div></div>${faqList().map(x=>`${faqItem(document.documentElement.lang==='fa'?(x.qFa||x.q):x.q, document.documentElement.lang==='fa'?(x.aFa||x.a):x.a)}`).join('')}</section></div>`}
function about(){return `<div class="container"><section class="page-head"><div class="eyebrow">A little about us</div><h1>Good software starts<br>with <span class="gradient">good questions.</span></h1><p>AXIASOFT is an independent software brand focused on creating digital products and custom development experiences with care, clarity and craft.</p></section><section class="section-sm"><div class="about-values"><div class="eyebrow">Our values</div><h2 style="font-size:30px;font-weight:550">Built to be clear.<br>Made to be trusted.</h2><p class="subhead" style="font-size:13px">We turn ideas into useful, well-considered software. We value open collaboration, responsible security practices and products that can grow without losing their purpose.</p><div class="feature-list">${['Modern technologies','Custom development','Security-minded engineering','Responsive design','Ongoing support'].map(x=>`<div class="feature-item"><span class="check">${ICON('check')}</span>${x}</div>`).join('')}</div></div></section></div>`}
function services(){return `<div class="container"><section class="page-head"><div class="eyebrow">Services</div><h1>From first idea<br><span class="gradient">to ready to grow.</span></h1><p>Flexible software development for teams who need a thoughtful partner to shape and build their next digital product.</p></section><div class="category-grid">${[[ICON('globe'),'Website development','Responsive brand sites, storefronts, content platforms and custom web applications.'],[ICON('mobile'),'Mobile applications','Mobile product strategy and cross-platform app development for Android and iOS.'],[ICON('code'),'Custom software','Purpose-built tools, integrations, business systems and workflow automation.']].map(a=>`<div class="card category-card tilt-hover mouse-light"><div class="category-icon">${a[0]}</div><h3>${a[1]}</h3><p>${a[2]}</p><a class="arrow-link" href="#/contact">${ICON('arrow','dir-icon')}</a></div>`).join('')}</div><section class="section"><div class="section-heading"><div><div class="eyebrow">Our process</div><h2>From question to outcome.</h2></div></div><div class="process">${[['01','Request','Tell us what you need'],['02','Discover','Align on requirements'],['03','Design','Map an intuitive experience'],['04','Develop','Build in reviewed stages'],['05','Test','Validate quality and security'],['06','Deliver','Launch and support']].map(x=>`<div class="step"><span class="step-num">${x[0]} / 06</span><h3>${x[1]}</h3><p>${x[2]}</p></div>`).join('')}</div></section><div class="card cta-band"><div><h2>Let's scope your project.</h2><p>We will review your brief and get back to you about next steps.</p></div><a class="button button-primary" href="#/contact">Start a project${ICON('arrow','dir-icon')}</a></div></div>`}
/* The contact page, with its form either open or paused.

   A paused form is not a broken form: the page keeps the address, the products
   and the explanation of what happens next, and the form is replaced by a
   sentence saying why it is not there. Leaving the form on the page and letting
   the submit fail would be the worst of both - the visitor writes three
   paragraphs and then loses them. */
function contact(){return `<div class="container"><section class="page-head"><div class="eyebrow">Start a conversation</div><h1>Tell us what you're<br><span class="gradient">working toward.</span></h1><p>Write a sentence or two about the problem you want solved — what it is, who it is for, and what has to happen for the project to count as done. That is enough to begin. You do not need a specification, a budget figure or a chosen package: we read every message ourselves and reply within two working days to work out the rest together. No payment is taken on this site.</p></section><div class="contact-grid">${site.pause_contact
  ? `<div class="card contact-form contact-paused" role="status"><h2>${esc(document.documentElement.lang==='fa'?'فرم تماس موقتاً بسته است':'The form is closed for now')}</h2><p class="contact-hint">${esc(document.documentElement.lang==='fa'?'پیام‌ها را می‌خوانیم، اما در حال حاضر از این فرم چیزی دریافت نمی‌کنیم. با ایمیل زیر در تماس باشید.':'We are still reading what arrives, but this form is not taking new messages right now. Please write to the address below instead.')}</p><a class="button button-primary button-block" href="mailto:${esc(site.contact_email||'hello@axiasoft.dev')}">${esc(site.contact_email||'hello@axiasoft.dev')}</a></div>`
  : `<form class="card contact-form" id="contact-form" novalidate><h2>Send us a message</h2><p class="contact-hint">Three fields. Everything else we can work out in the reply.</p><div class="field"><label for="c-name">Your name</label><input id="c-name" name="name" required maxlength="120" autocomplete="name" value="${esc(me?me.name:'')}" placeholder="Sara Ahmadi"><span class="field-help">How we should address you in the reply.</span></div><div class="field"><label for="c-email">Email</label><input id="c-email" name="email" type="email" required maxlength="200" autocomplete="email" value="${esc(me?me.email:'')}" placeholder="sara@example.com"><span class="field-help">The address we answer to. Nobody else sees it.</span></div><div class="field"><label for="c-message">What do you want to build?</label><textarea id="c-message" name="message" required minlength="20" maxlength="3000" rows="6" placeholder="We run a small online shop and the checkout is too slow on phones. I want it to feel instant, ideally before the autumn campaign."></textarea><span class="field-help">At least 20 characters. Plain description is fine — no technical words needed. If you already have a product in mind, name it and we will pick it up from there.</span></div><div id="contact-feedback"></div><button class="button button-primary button-block" type="submit">Send message</button><p class="contact-note">We reply to every message. If you would rather talk first, use the assistant in the corner or write to <a href="mailto:${esc(site.contact_email||'hello@axiasoft.dev')}">${esc(site.contact_email||'hello@axiasoft.dev')}</a>.</p></form>`}<aside class="contact-aside"><div class="card contact-card" data-no-tilt><h3>What happens next</h3><ol class="contact-steps"><li>${ICON('mail','step-icon')}<div><b>We read it.</b> A person, not a queue, within two working days.</div></li><li>${ICON('message','step-icon')}<div><b>We reply with questions.</b> Usually two or three, about scope and constraints.</div></li><li>${ICON('check','step-icon')}<div><b>We agree on scope.</b> Written down before any work begins.</li></ol></div><section class="card contact-card contact-card-scroll" data-no-tilt aria-labelledby="contact-known-title"><h3 id="contact-known-title">If you already know what you need</h3><p>Each product below has its own request form with fields for that product. Use one of those instead and the message arrives with the right context attached.</p><div class="contact-products" role="group" aria-labelledby="contact-known-title">${products.filter(p=>!isAurion(p)).map(p=>`<button class="contact-product" data-order="${p.id}"><span>${esc(p.title)}</span><small>${esc(p.summary).slice(0,72)}…</small></button>`).join('')}</div><p class="contact-scroll-hint" id="contact-known-hint" aria-hidden="true">Scroll this list for the other products.</p></section></aside></div><div class="product-grid" style="padding-bottom:85px">${products.filter(p=>!isAurion(p)).map(p=>`<div class="card category-card tilt-hover mouse-light"><span class="badge">${esc(categoryLabel(p.category))}</span><h3>${esc(p.title)}</h3><p>${esc(p.summary)}</p><button class="button button-primary" style="margin-top:20px" data-order="${p.id}">Request this product${ICON('arrow','dir-icon')}</button></div>`).join('')}</div></div>`}
function policy(type){let data={privacy:['Privacy Policy','We collect information needed to respond to enquiries, manage accounts and provide requested services. Order and support data is used to operate this platform. Do not submit sensitive personal information in project briefs.','Data is retained as needed for delivery, security, legal obligations and dispute resolution. Contact support to request access, correction or deletion, subject to legal requirements.','AI support in this build uses a limited local guidance layer. Do not share passwords, payment details or sensitive data in the assistant.'],terms:['Terms and Conditions','This development-stage platform provides product information, service enquiries and order requests. A request does not create a fixed-price contract or guarantee delivery timing. Scope, price and milestones must be confirmed separately in writing.','AURION is a symbolic presentation. Trading functionality, broker connections, payment and license activation are not operational. Trading carries risk; this site does not provide financial advice.','Product previews are demonstrations and may contain illustrative content. Availability, features and indicative prices are subject to confirmation.'],'refunds-policy':['Refund and Return Policy','Customers may submit a refund request within 14 calendar days of the applicable purchase or order date if they are not satisfied, subject to the published terms and applicable law.','To request a review, sign in, open your account and submit a refund request for the relevant order. Provide the order number and reason. Support can also help.','Requests are reviewed against the order details, delivery status, agreed scope and applicable law. AXIASOFT communicates the decision and next steps. Approval is not an automatic refund or proof that payment was returned.','Custom development, completed digital products, undelivered projects and subscription or license products may be treated differently. Consumer rules vary by market; legal review is needed where AXIASOFT operates.','A refund is processed only when a real payment provider confirms it. No payment gateway is connected in this development phase.']}[type];return `<div class="container"><section class="page-head"><div class="eyebrow">AXIASOFT / INFORMATION</div><h1>${data[0]}</h1></section><article class="policy-copy" style="padding-bottom:90px">${data.slice(1).map((x,i)=>`<h2>${['Overview','How to request support','Review and next steps','Important distinctions','Payment status'][i]||'Your information'}</h2><p>${x}</p>`).join('')}</article></div>`}

function authModal(mode='login',after=null){modalRoot.innerHTML=`<div class="modal-overlay"><div class="modal" role="dialog" aria-modal="true"><div class="modal-head"><div><div class="eyebrow">AXIASOFT ACCOUNT</div><h2>${mode==='login'?'Welcome back':'Create your account'}</h2><p>Secure access to your project requests and support.</p></div><button class="close-button" aria-label="Close">${ICON('close')}</button></div><form id="auth-form"><div class="form-grid">${mode==='register'?`<div class="field full"><label for="auth-name">Full name</label><input id="auth-name" name="name" autocomplete="name" required minlength="2"></div>`:''}<div class="field full"><label for="auth-email">Email address</label><input id="auth-email" name="email" type="email" autocomplete="email" required></div><div class="field full"><label for="auth-password">Password ${mode==='register'?'(at least 12 characters)':''}</label><input id="auth-password" name="password" type="password" autocomplete="${mode==='login'?'current-password':'new-password'}" minlength="${mode==='register'?12:1}" required></div>${mode==='register'?`<div class="field full"><label for="auth-phone">Phone (optional)</label><input id="auth-phone" name="phone" autocomplete="tel"></div>`:''}</div><div id="auth-error"></div><button class="button button-primary button-block" style="margin-top:17px" type="submit">${mode==='login'?'Sign in securely':'Create account'}</button></form><div class="auth-switch">${mode==='login'?`New to AXIASOFT? <button class="text-button" data-auth-switch="register">Create an account</button>`:`Already have an account? <button class="text-button" data-auth-switch="login">Sign in</button>`}</div><p class="form-hint" style="text-align:center;margin-top:14px">Passwords are securely hashed on the server. Use a unique password of 12+ characters.</p></div></div>`;
 const close=()=>modalRoot.innerHTML='';$('.close-button',modalRoot).onclick=close;$('.modal-overlay',modalRoot).onclick=e=>{if(e.target.classList.contains('modal-overlay'))close()};$('[data-auth-switch]',modalRoot)?.addEventListener('click',e=>authModal(e.target.dataset.authSwitch,after));$('#auth-form',modalRoot).onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),payload=Object.fromEntries(f);let box=$('#auth-error');box.innerHTML='';try{let result=await api(mode==='login'?'/api/login':'/api/register',{method:'POST',body:JSON.stringify(payload)});me=result.user;let state=await api('/api/me');csrf=state.csrf;close();refresh();toast(mode==='login'?'Signed in successfully.':'Your account is ready.');if(after)after()}catch(err){box.innerHTML=`<div class="form-error">${esc(err.message)}</div>`}}}
function openAuth(after){authModal('login',after)}
function orderModal(pid){let p=products.find(x=>x.id===Number(pid));if(!p)return;if(!me){openAuth(()=>orderModal(pid));return}modalRoot.innerHTML=`<div class="modal-overlay"><div class="modal modal-wide" role="dialog" aria-modal="true"><div class="modal-head"><div><div class="eyebrow">PROJECT REQUEST</div><h2>Let's talk about ${esc(p.title)}.</h2><p>Share enough to start a conversation. Scope and pricing are confirmed separately.</p></div><button class="close-button">${ICON('close')}</button></div><form id="order-form"><div class="form-grid"><div class="field"><label>Full name *</label><input name="name" value="${esc(me.name)}" required maxlength="120"></div><div class="field"><label>Email *</label><input name="email" type="email" value="${esc(me.email)}" required></div><div class="field"><label>Phone *</label><input name="phone" value="${esc(me.phone||'')}" required minlength="5" maxlength="40"></div><div class="field"><label>Preferred contact</label>${picker('contact_method', [{value:'Email',label:'Email'},{value:'Phone',label:'Phone'}], 'Email', {label:'Preferred contact'})}</div><div class="field full"><label>Project description * (minimum 15 characters)</label><textarea name="description" required minlength="15" maxlength="3000" placeholder="What are you hoping to build? Who is it for? What should it help you do?"></textarea></div><div class="field full"><label>Additional requirements (optional)</label><textarea name="requirements" maxlength="2000" placeholder="Key dates, integrations, references or other context"></textarea></div><div class="field full"><span class="form-hint">No payment is taken on this site. Do not include passwords, confidential credentials or sensitive personal data. Reference-file uploads are not enabled in this phase.</span></div></div><div id="order-feedback"></div><button class="button button-primary button-block" style="margin-top:17px">Submit project request${ICON('arrow','dir-icon')}</button></form></div></div>`;$('.close-button',modalRoot).onclick=()=>modalRoot.innerHTML='';$('.modal-overlay',modalRoot).onclick=e=>{if(e.target.classList.contains('modal-overlay'))modalRoot.innerHTML=''};$('#order-form').onsubmit=async e=>{e.preventDefault();let payload=Object.fromEntries(new FormData(e.target));payload.product_id=p.id;let box=$('#order-feedback');try{let r=await api('/api/orders',{method:'POST',body:JSON.stringify(payload)});box.innerHTML=`<div class="form-success">Request received. Your reference is <b>${esc(r.number)}</b>. You can follow its progress from your account.</div>`;e.target.querySelector('button[type=submit],button:not([type])').disabled=true;setTimeout(()=>{modalRoot.innerHTML='';go('/account')},2200)}catch(err){box.innerHTML=`<div class="form-error">${esc(err.message)}</div>`}}}
/* ---------------------------------------------------------- the messenger
   Support used to be a card buried on the account page: one flat paragraph per
   request with a reply box under it. It worked, but it did not read as a
   conversation, and a visitor with a question had to find the account page
   first and scroll past their orders to ask it.

   This is the same data (/api/support already returns every ticket with its
   messages, read state and unread counts) drawn the way people expect a
   messenger to work: conversations on one side, the thread on the other, and
   the box to write in always at the bottom of the open one.

   No new endpoints. Everything here is a view over what round 31 added.
   ---------------------------------------------------------------- messenger */

let msgTickets = [], msgOpen = null, msgPoll = null, msgDraft = {}, msgGen = 0;

/* The list is ordered by "most recent thing said", not by creation, because a
   conversation the team answered a minute ago belongs at the top even if it is
   a month old. */
function msgLastAt(t) {
  const m = (t.messages || [])[(t.messages || []).length - 1];
  return (m && m.created_at) || t.created_at || '';
}

function msgSorted(tickets) {
  return tickets.slice().sort((a, b) => String(msgLastAt(b)).localeCompare(String(msgLastAt(a))));
}

function msgTime(stamp) {
  if (!stamp) return '';
  /* SQLite hands back 'YYYY-MM-DD HH:MM:SS' in UTC. Parsed as UTC so a visitor
     in another timezone does not read a reply as arriving hours from now. */
  const iso = String(stamp).replace(' ', 'T');
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + 'Z');
  if (isNaN(d)) return String(stamp);
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  return sameDay
    ? d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

function msgDay(stamp) {
  const iso = String(stamp || '').replace(' ', 'T');
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + 'Z');
  if (isNaN(d)) return '';
  const now = new Date();
  if (d.toDateString() === now.toDateString()) return AXIA_T('Today');
  const y = new Date(now); y.setDate(now.getDate() - 1);
  if (d.toDateString() === y.toDateString()) return AXIA_T('Yesterday');
  return d.toLocaleDateString(undefined, { year: 'numeric', month: 'long', day: 'numeric' });
}

function msgInitials(name) {
  const parts = String(name || 'AXIASOFT').trim().split(/\s+/).filter(Boolean);
  return (parts[0] || 'A').slice(0, 1) + (parts[1] || '').slice(0, 1);
}

/* One bubble. `mine` decides which side and which colour, and the sender is
   only drawn when it changes, so a run of replies from the same side does not
   repeat the name over every bubble. */
function msgBubble(m, prev, isLast) {
  const mine = !m.from_team;
  const who = m.from_team ? AXIA_T('AXIASOFT support') : (m.sender || AXIA_T('You'));
  const prevWho = prev ? (prev.from_team ? AXIA_T('AXIASOFT support') : (prev.sender || AXIA_T('You'))) : null;
  const showWho = !prev || prevWho !== who;
  const day = msgDay(m.created_at);
  const prevDay = prev ? msgDay(prev.created_at) : null;
  return `${day && day !== prevDay ? `<div class="msg-day"><span>${esc(day)}</span></div>` : ''}<div class="msg-row${mine ? ' mine' : ''}${showWho ? ' first' : ''}${isLast ? ' last' : ''}"><div class="msg-bubble"><div class="msg-meta">${showWho ? `<b>${esc(who)}</b>` : ''}<span>${esc(msgTime(m.created_at))}</span></div><p>${esc(m.message)}</p></div></div>`;
}

/* A ticket is created with its opening message in tickets.message and nothing
   in ticket_messages; replies are the only thing appended to the table. The
   thread therefore has to put the opening back in front, or the reader sees
   answers to a question that is not on the page. */
function msgWithOpening(t, msgs) {
  const opening = { message: t.message, created_at: t.created_at, from_team: false };
  if (!msgs || !msgs.length) return [opening];
  /* A ticket created from the console or the assistant can already carry its
     opening as the first row, so the copy is only added when it is missing. */
  const first = msgs[0];
  if ((first.message || '').trim() === (t.message || '').trim()) return msgs;
  return [opening, ...msgs];
}

/* The conversation list. Unread is a number on the row, which is the whole
   point: a visitor glancing at the page should see "someone answered" without
   opening anything. */
function msgList(tickets) {
  if (!tickets.length) return '';
  return tickets.map(t => {
    const msgs = t.messages || [];
    const last = msgs[msgs.length - 1];
    const preview = last ? (last.from_team ? AXIA_T('Support') + ': ' : AXIA_T('You') + ': ') + String(last.message).replace(/\s+/g, ' ').slice(0, 62) : String(t.message || '').slice(0, 62);
    const urgent = t.priority === 'Urgent' || t.priority === 'High';
    return `<a class="msg-item${t.unread ? ' unread' : ''}" href="#/messages/${t.id}" data-msg-open="${t.id}"><span class="msg-avatar${urgent ? ' urgent' : ''}">${esc(msgInitials(me && me.name))}</span><span class="msg-item-body"><span class="msg-item-top"><b>${esc(t.subject)}</b><small>${esc(msgTime(msgLastAt(t)))}</small></span><span class="msg-item-bottom"><span class="msg-item-preview">${esc(preview)}${preview.length >= 62 ? '…' : ''}</span>${t.unread ? `<span class="msg-badge">${t.unread}</span>` : ''}</span><span class="msg-item-ref">${esc(t.ref)} · ${esc(AXIA_T(t.status))}${t.priority && t.priority !== 'Normal' ? ` · <span class="msg-pri msg-pri-${esc(String(t.priority).toLowerCase())}">${esc(AXIA_T(t.priority))}</span>` : ''}</span></span><span class="msg-item-chev" aria-hidden="true">›</span></a>`;
  }).join('');
}

/* The open conversation, or the empty state that asks for a new one. */
function msgThread(t) {
  if (!t) {
    return `<div class="msg-empty"><div class="msg-empty-mark" aria-hidden="true">✉</div><h2>${esc(AXIA_T('No conversation open'))}</h2><p>${esc(AXIA_T('Pick a conversation on the left, or start a new one. A person on the team answers — you will see their reply right here.'))}</p><button class="button button-primary" data-msg-new>${esc(AXIA_T('Start a conversation'))}</button></div>`;
  }
  const msgs = t.messages || [];
  const closed = t.status === 'Closed';
  const all = msgWithOpening(t, msgs);
  const body = all.map((m, i) => msgBubble(m, all[i - 1], i === all.length - 1)).join('');
  return `<div class="msg-thread-head"><div><h2>${esc(t.subject)}</h2><p class="msg-thread-sub"><span class="status-pill${t.status === 'Open' ? ' amber' : t.status === 'Closed' ? ' green' : ''}">${esc(AXIA_T(t.status))}</span>${t.priority && t.priority !== 'Normal' ? `<span class="msg-pri msg-pri-${esc(String(t.priority).toLowerCase())}">${esc(AXIA_T(t.priority))}</span>` : ''} <span>${esc(AXIA_T('Reference'))}: <b>${esc(t.ref)}</b></span></p></div><a class="button button-quiet button-small msg-back" href="#/messages">${esc(AXIA_T('All conversations'))}</a></div><div class="msg-scroll" id="msg-scroll" data-ticket="${t.id}">${body}</div>${closed ? `<p class="msg-closed-hint">${esc(AXIA_T('This conversation is closed. Writing again reopens it.'))}</p>` : ''}<form class="msg-composer" id="msg-composer" data-ticket="${t.id}"><textarea name="message" rows="1" maxlength="3000" placeholder="${esc(AXIA_T('Write a message…'))}" aria-label="${esc(AXIA_T('Write a message…'))}"></textarea><button class="button button-primary msg-send" type="submit" aria-label="${esc(AXIA_T('Send'))}">${esc(AXIA_T('Send'))}</button><span class="msg-composer-note" aria-live="polite"></span></form>`;
}

/* The "new conversation" form, drawn in the thread pane so the first message is
   written in the same place as every later one. */
function msgCompose() {
  return `<div class="msg-thread-head"><div><h2>${esc(AXIA_T('New conversation'))}</h2><p class="msg-thread-sub">${esc(AXIA_T('Tell us what you need and a person on the team will answer here.'))}</p></div><a class="button button-quiet button-small msg-back" href="#/messages">${esc(AXIA_T('All conversations'))}</a></div><div class="msg-scroll msg-scroll-form"><form class="msg-new-form" id="msg-new-form"><div class="field"><label for="msg-subject">${esc(AXIA_T('Subject'))}</label><input id="msg-subject" name="subject" required minlength="3" maxlength="140" placeholder="${esc(AXIA_T('A short title for your question'))}"></div><div class="field"><label for="msg-body">${esc(AXIA_T('Message'))}</label><textarea id="msg-body" name="message" required minlength="10" maxlength="3000" rows="6" placeholder="${esc(AXIA_T('Describe the problem in a sentence or two. Plain words are fine.'))}"></textarea></div><div class="field"><label for="msg-priority">${esc(AXIA_T('Priority'))}</label>${picker('priority', [['Low', 'Low — not blocking anything'], ['Normal', 'Normal — needs an answer'], ['High', 'High — blocking my work'], ['Urgent', 'Urgent — everything is stopped']].map(([v, label]) => ({value:v, label:AXIA_T(label)})), 'Normal', {id:'msg-priority', label:AXIA_T('Priority')})}<span class="field-hint">${esc(AXIA_T('Priority tells us the order to answer in. It does not promise a faster reply.'))}</span></div><div id="msg-new-feedback"></div><button class="button button-primary" type="submit">${esc(AXIA_T('Send message'))}</button></form></div>`;
}

async function messenger(openId) {
  if (!me) {
    app.innerHTML = `<div class="container"><section class="page-head"><div class="eyebrow">MESSAGES</div><h1>Talk to us,<br><span class="gradient">in one place.</span></h1><p>Sign in to read the team's replies and write back in the same conversation.</p><button class="button button-primary" data-open-auth>Sign in${ICON('arrow','dir-icon')}</button></section></div>`;
    const b = $('[data-open-auth]'); if (b) b.onclick = () => openAuth(() => messenger(openId));
    return;
  }
  /* An admin reaching /messages by hand is sent to the console, where the same
     threads are answered from a list built for volume. */
  if (me.role === 'admin') { location.assign('/admin/'); return; }

  if (msgPoll) { clearInterval(msgPoll); msgPoll = null; }

  const gen = ++msgGen;
  let tickets = [];
  let loadFailed = false;
  try { tickets = await api('/api/support'); } catch (e) { tickets = []; loadFailed = true; }
  /* Someone has navigated away, or to another conversation, while this request
     was in flight. That newer render owns the page now. */
  if (gen !== msgGen) return;
  msgTickets = Array.isArray(tickets) ? msgSorted(tickets) : [];

  const composing = openId === 'new';
  const open = (!composing && openId && msgTickets.some(t => t.id === Number(openId)))
    ? msgTickets.find(t => t.id === Number(openId)) : null;
  msgOpen = open ? open.id : null;

  /* Three full-page views, one at a time, chosen by the route:
       #/messages        every conversation as a column of rows
       #/messages/new    a new conversation, with subject and priority
       #/messages/<id>   that conversation, on a page of its own
     A page per view rather than two panes side by side: this is the shape the
     visitor asked for, and it is what a phone can actually show. */
  if (open) {
    app.innerHTML = `<div class="container msg-page msg-page-chat">${msgThread(open)}</div>`;
  } else if (composing) {
    app.innerHTML = `<div class="container msg-page msg-page-chat">${msgCompose()}</div>`;
  } else {
    const total = msgTickets.reduce((a, t) => a + (t.unread || 0), 0);
    app.innerHTML = `<div class="container msg-page"><section class="msg-head"><div><div class="eyebrow">MESSAGES</div><h1>Support<br><span class="gradient">conversations.</span></h1><p>${esc(AXIA_T('Everything you and the AXIASOFT team have said to each other, in one thread per question.'))}</p></div><button class="button button-primary" data-msg-new>${esc(AXIA_T('New conversation'))}</button></section><div class="msg-col-head"><h2>${esc(AXIA_T('Conversations'))}${total ? ` <span class="msg-badge">${total}</span>` : ''}</h2>${msgTickets.length ? `<span class="msg-col-count">${msgTickets.length}</span>` : ''}</div><div class="msg-column">${msgList(msgTickets) || `<p class="msg-list-empty">${esc(AXIA_T(loadFailed ? 'Could not load your conversations. Check the connection and try again.' : 'Nothing here yet. Start a conversation and it will appear here.'))}</p>`}</div></div>`;
  }

  /* --- list ---------------------------------------------------------- */
  $$('[data-msg-open]').forEach(a => {
    a.onclick = (e) => { e.preventDefault(); go('/messages/' + a.dataset.msgOpen); };
  });
  $$('[data-msg-new]').forEach(b => {
    b.onclick = () => { msgOpen = null; go('/messages/new'); };
  });

  /* --- new conversation ---------------------------------------------- */
  const newForm = $('#msg-new-form');
  if (newForm) newForm.onsubmit = async e => {
    e.preventDefault();
    const btn = newForm.querySelector('button[type=submit]');
    const feedback = $('#msg-new-feedback');
    btn.disabled = true;
    try {
      const made = await api('/api/support', { method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(newForm))) });
      /* Land on the thread that was just created, not on a toast that goes
         away: the visitor should be looking at the conversation they started. */
      const fresh = await api('/api/support');
      msgTickets = msgSorted(Array.isArray(fresh) ? fresh : []);
      const t = msgTickets.find(x => x.ref === made.ref) || msgTickets[0];
      if (t) { msgOpen = t.id; go('/messages/' + t.id); } else { go('/messages'); }
    } catch (err) {
      feedback.innerHTML = `<div class="form-error">${esc(err.message)}</div>`;
      btn.disabled = false;
    }
  };

  /* --- the open thread ------------------------------------------------ */
  const scroll = $('#msg-scroll');
  if (scroll) scroll.scrollTop = scroll.scrollHeight;

  const form = $('#msg-composer');
  if (form) {
    const box = form.elements.message;
    box.value = msgDraft[form.dataset.ticket] || '';
    const grow = () => { box.style.height = 'auto'; box.style.height = Math.min(box.scrollHeight, 160) + 'px'; };
    grow();
    box.addEventListener('input', () => { msgDraft[form.dataset.ticket] = box.value; grow(); });
    /* Enter sends, Shift+Enter breaks the line - the habit a messenger user
       already has. On a phone the keyboard's return key is expected to make a
       newline, so the shortcut only applies to a hardware keyboard. */
    box.addEventListener('keydown', e => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && window.matchMedia('(pointer: fine)').matches) {
        e.preventDefault(); form.requestSubmit();
      }
    });
    form.onsubmit = async e => {
      e.preventDefault();
      const note = form.querySelector('.msg-composer-note');
      const btn = form.querySelector('.msg-send');
      const message = (box.value || '').trim();
      if (message.length < 2) { note.textContent = AXIA_T('Write a message first.'); return; }
      btn.disabled = true; note.textContent = AXIA_T('Sending…');
      try {
        await api('/api/support/' + form.dataset.ticket + '/messages', { method: 'POST', body: JSON.stringify({ message }) });
        delete msgDraft[form.dataset.ticket];
        await messenger(form.dataset.ticket);
      } catch (err) {
        note.textContent = err.message; btn.disabled = false;
      }
    };
  }

  /* Opening a conversation is reading it. Sent after the paint so a slow
     request never delays the messages appearing. */
  if (open && open.unread) {
    api('/api/support/read', { method: 'POST', body: JSON.stringify({ id: open.id }) })
      .then(() => { const t = msgTickets.find(x => x.id === open.id); if (t) t.unread = 0; })
      .catch(() => {});
  }

  /* --- keeping it live ------------------------------------------------ */
  /* A reply that only appears after a refresh is a reply the visitor thinks
     never came. Polling stops when the tab is hidden and when the route
     changes, so a parked tab costs nothing. */
  const watch = () => {
    if (document.hidden) return;
    if (!location.hash.startsWith('#/messages')) { clearInterval(msgPoll); msgPoll = null; return; }
    msgRefreshQuietly();
  };
  msgPoll = setInterval(watch, 15000);
}


/* Re-reads the data and redraws only what changed, so a poll never interrupts
   typing: the composer keeps its text, and the page does not scroll. */
async function msgRefreshQuietly() {
  let fresh = [];
  try { fresh = await api('/api/support'); } catch { return; }
  if (!Array.isArray(fresh)) return;
  const next = msgSorted(fresh);
  const before = JSON.stringify(msgTickets.map(t => [t.id, t.unread, t.status, (t.messages || []).length]));
  const after = JSON.stringify(next.map(t => [t.id, t.unread, t.status, (t.messages || []).length]));
  if (before === after) return;
  /* Something did change. If the visitor is typing, do not throw their draft
     away: the composer text survives a redraw because it is read back from
     msgDraft. */
  msgTickets = next;
  const open = msgTickets.find(t => t.id === msgOpen);
  const list = document.querySelector('.msg-column');
  if (list) list.innerHTML = msgList(msgTickets) || `<p class="msg-list-empty">${esc(AXIA_T('Nothing here yet. Start a conversation and it will appear here.'))}</p>`;
  const scroll = document.querySelector('.msg-scroll');
  const composer = document.querySelector('#msg-composer');
  if (open && scroll && composer) {
    const tid = String(open.id);
    if (composer.dataset.ticket === tid) {
      const atBottom = scroll.scrollHeight - scroll.scrollTop - scroll.clientHeight < 60;
      const all = msgWithOpening(open, open.messages || []);
      scroll.innerHTML = all.map((m, i) => msgBubble(m, all[i - 1], i === all.length - 1)).join('');
      if (atBottom) scroll.scrollTop = scroll.scrollHeight;
      if (open.unread) { open.unread = 0; api('/api/support/read', { method: 'POST', body: JSON.stringify({ id: open.id }) }).catch(() => {}); }
    }
  }
  const head = document.querySelector('.msg-col-head h2');
  if (head) head.innerHTML = `${esc(AXIA_T('Conversations'))}${msgTickets.some(t => t.unread) ? ` <span class="msg-badge">${msgTickets.reduce((a, t) => a + (t.unread || 0), 0)}</span>` : ''}`;
  /* While a conversation is open, a reply for a *different* one has to reach
     the reader: it lands in the list count and in the header, and the page
     itself is left alone so the open thread does not blink. */
  /* A redrawn list has fresh nodes, so the click handlers go back on. */
  $$('[data-msg-open]').forEach(a => {
    a.onclick = (e) => { e.preventDefault(); go('/messages/' + a.dataset.msgOpen); };
  });
}

async function account(){if(!me){app.innerHTML=`<div class="container"><section class="page-head"><div class="eyebrow">CUSTOMER SPACE</div><h1>Your projects,<br><span class="gradient">all in one place.</span></h1><p>Sign in to see your project requests, follow progress and reach our support team.</p><button class="button button-primary" data-open-auth>Sign in${ICON('arrow','dir-icon')}</button></section></div>`;return}let orders=[],refunds=[],tickets=[];try{orders=await api('/api/orders');refunds=await api('/api/refunds');tickets=await api('/api/support')}catch{}
/* The panel's Messages card carries the count, so the panel answers "is
   anything waiting for me?" without a second look at the header. */
const unreadTotal=Array.isArray(tickets)?tickets.reduce((a,t)=>a+(t.unread||0),0):0;app.innerHTML=`<div class="container"><section class="dashboard-head"><div><div class="eyebrow">CUSTOMER SPACE</div><h1>Good to see you, ${esc(me.name.split(' ')[0])}.</h1><p>Here is where your AXIASOFT projects take shape.</p></div><button class="button button-quiet button-small" id="logout-btn">Sign out</button></section><div class="stat-grid"><a class="card stat-card stat-link" href="#/messages"><small>Messages${unreadTotal?` <span class="msg-badge">${unreadTotal}</span>`:''}</small><strong>${tickets.length}</strong><span class="stat-link-go">Open${ICON('arrow','dir-icon')}</span></a><div class="card stat-card"><small>All requests</small><strong>${orders.length}</strong></div><div class="card stat-card"><small>In progress</small><strong>${orders.filter(o=>!['Delivered','Cancelled'].includes(o.status)).length}</strong></div><div class="card stat-card"><small>Delivered</small><strong>${orders.filter(o=>o.status==='Delivered').length}</strong></div><div class="card stat-card"><small>Refund requests</small><strong>${refunds.length}</strong></div></div><div class="dash-grid"><div class="card dash-panel"><h3>Your project requests</h3>${orders.length?orders.map(o=>`<div class="order-card card"><div><h3>${esc(o.product_title)} <span style="color:var(--faint);font-weight:400">· ${esc(o.number)}</span></h3><p>Submitted ${esc(o.created_at)}<br>${esc(o.description.slice(0,135))}${o.description.length>135?'…':''}</p></div><span class="status-pill ${o.status==='Delivered'?'green':o.status==='Submitted'?'amber':''}">${esc(o.status)}</span></div>`).join(''):`<div class="empty-state">No project requests yet. <a class="text-button" href="#/products">Explore the catalog${ICON('arrow','dir-icon')}</a></div>`}</div><div class="card dash-panel"><h3>Account</h3><div class="account-info"><div class="eyebrow">PROFILE</div><p style="font-size:12px">${esc(me.name)}</p><p style="font-size:11px;color:var(--muted)">${esc(me.email)}</p><p style="font-size:11px;color:var(--muted)">${esc(me.phone||'No phone number added')}</p><button class="button button-quiet button-small" id="support-request">Contact support</button> <a class="button button-quiet button-small" href="#/messages">Messages${ICON('arrow','dir-icon')}</a></div></div></div><div class="card dash-panel" style="margin-top:18px"><h3>Support conversations${tickets.some(t=>t.unread)?` <span class="status-pill amber">${tickets.reduce((a,t)=>a+(t.unread||0),0)} ${esc(AXIA_T('new'))}</span>`:''}</h3>${tickets.length?tickets.map(t=>`<div class="order-card card" data-ticket="${t.id}"><div><h3>${esc(t.subject)} · ${esc(t.ref)}${t.unread?` <span class="status-pill amber">${t.unread} ${esc(AXIA_T('new'))}</span>`:''}</h3><p>${esc(t.message.slice(0,180))}${t.message.length>180?'…':''}</p>${t.messages?.length?`<div class="ticket-thread">${t.messages.map(m=>`<div class="ticket-msg${m.from_team?' team':''}"><small><b>${esc(m.from_team?AXIA_T('AXIASOFT support'):(m.sender||AXIA_T('You')))}</b>${m.created_at?' · '+esc(m.created_at):''}</small><p>${esc(m.message)}</p></div>`).join('')}</div>`:''}${t.status==='Closed'?`<p class="form-hint">${esc(AXIA_T('This conversation is closed. Writing again reopens it.'))}</p>`:''}<form class="ticket-reply-form" data-ticket-form="${t.id}"><div class="field"><textarea name="message" required minlength="2" maxlength="3000" rows="3" placeholder="${esc(AXIA_T('Write a reply to the team…'))}"></textarea></div><div class="ticket-reply-actions"><button class="button button-primary button-small" type="submit">${esc(AXIA_T('Send reply'))}</button><span class="form-hint ticket-reply-note"></span></div></form></div><span class="status-pill${t.status==='Open'?' amber':t.status==='Closed'?' green':''}">${esc(AXIA_T(t.status))}</span></div>`).join(''):`<p class="form-hint">${esc(AXIA_T('No support conversations yet.'))}</p>`}</div><div class="card dash-panel" style="margin-top:18px"><div style="display:flex;justify-content:space-between;align-items:center"><h3>Refund requests</h3><button class="button button-quiet button-small" id="refund-start" ${orders.length?'':'disabled'}>Request a review</button></div>${refunds.length?refunds.map(r=>`<div class="order-card"><div><h3>${esc(r.order_number)} · ${esc(r.ref)}</h3><p>${esc(r.reason)}</p></div><span class="status-pill">${esc(r.status)}</span></div>`).join(''):`<p class="form-hint">Refund decisions are reviewed against order details and applicable terms. No payment is made or reversed by this request form.</p>`}</div></div></div>`;
 $('#logout-btn').onclick=async()=>{const yes=await confirmDialog({title:'Sign out?',body:'Your session ends on this device. Your projects, messages and requests stay on your account, and you can sign back in any time.',confirm:'Sign out',cancel:'Stay signed in'});if(!yes)return;try{await api('/api/logout',{method:'POST',body:'{}'})}catch{}me=null;csrf=null;refresh();go('/');toast('You have signed out.')};$('#support-request').onclick=()=>supportModal();
/* Replying inside an existing conversation, and marking it read.
   Neither existed: a visitor could create one request and then had no way to
   say anything else, and the console's reply arrived with no signal that it
   had. */
$$('[data-ticket-form]').forEach(f=>f.onsubmit=async e=>{
  e.preventDefault();
  const note=f.querySelector('.ticket-reply-note'), btn=f.querySelector('button');
  const message=(f.elements.message.value||'').trim();
  if(message.length<2)return;
  btn.disabled=true; note.textContent=AXIA_T('Sending…');
  try{
    await api('/api/support/'+f.dataset.ticketForm+'/messages',{method:'POST',body:JSON.stringify({message})});
    note.textContent=AXIA_T('Sent. The team can see this now.');
    await account();
  }catch(err){
    note.textContent=err.message; btn.disabled=false;
  }
});
/* Opening the page is reading it: clear the counter for each conversation. */
$$('[data-ticket]').forEach(card=>{
  if(card.querySelector('.status-pill.amber')){
    api('/api/support/read',{method:'POST',body:JSON.stringify({id:+card.dataset.ticket})}).catch(()=>{});
  }
});$('#refund-start').onclick=()=>refundModal(orders)}
function supportModal(){if(!me){openAuth(()=>supportModal());return}modalRoot.innerHTML=`<div class="modal-overlay"><div class="modal"><div class="modal-head"><div><div class="eyebrow">HUMAN SUPPORT</div><h2>How can we help?</h2><p>Send a message to the AXIASOFT team.</p></div><button class="close-button">${ICON('close')}</button></div><form id="support-form"><div class="field"><label>Subject</label><input name="subject" required minlength="3" maxlength="140"></div><div class="field" style="margin-top:13px"><label>Message</label><textarea name="message" required minlength="10" maxlength="3000"></textarea></div><div id="support-feedback"></div><button class="button button-primary button-block" style="margin-top:16px">Create support request</button></form></div></div>`;$('.close-button',modalRoot).onclick=()=>modalRoot.innerHTML='';$('#support-form').onsubmit=async e=>{e.preventDefault();try{let r=await api('/api/support',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});$('#support-feedback').innerHTML=`<div class="form-success"><b>${esc(AXIA_T('Message sent.'))}</b> ${esc(AXIA_T('Reference'))}: <b>${esc(r.ref)}</b><br>${esc(AXIA_T('Your message is with the team. Replies appear in your account, and this is where you answer them.'))}<br><a class="text-button" href="#/messages" data-close-support>${esc(AXIA_T('Open my conversations'))}${ICON('arrow','dir-icon')}</a></div>`;e.target.querySelector('button').disabled=true}catch(err){$('#support-feedback').innerHTML=`<div class="form-error">${esc(err.message)}</div>`}}}
function refundModal(orders){let eligible=orders.filter(o=>{let t=Date.parse(o.created_at.replace(' ','T')+'Z');return Date.now()-t<14*864e5});if(!eligible.length){toast('No orders appear within the 14-day request period. Contact support if you need help.');return}modalRoot.innerHTML=`<div class="modal-overlay"><div class="modal"><div class="modal-head"><div><div class="eyebrow">REFUND REVIEW</div><h2>Request a review</h2><p>Within 14 calendar days, subject to published terms and applicable law.</p></div><button class="close-button">${ICON('close')}</button></div><form id="refund-form"><div class="field"><label>Order</label>${picker('order_id', eligible.map(o=>({value:o.id,label:`${o.number} · ${esc(o.product_title)}`})), eligible[0]&&eligible[0].id, {label:'Order'})}</div><div class="field" style="margin-top:13px"><label>Reason</label><textarea name="reason" required minlength="5" maxlength="2000"></textarea></div><p class="form-hint">Submitting a request does not guarantee approval or mean a payment has been processed. Custom services, delivered products and license products may be treated differently.</p><div id="refund-feedback"></div><button class="button button-primary button-block" style="margin-top:15px">Submit for review</button></form></div></div>`;$('.close-button',modalRoot).onclick=()=>modalRoot.innerHTML='';$('#refund-form').onsubmit=async e=>{e.preventDefault();try{let r=await api('/api/refunds',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(e.target)))});$('#refund-feedback').innerHTML=`<div class="form-success">Request <b>${esc(r.ref)}</b> submitted for review.</div>`;e.target.querySelector('button').disabled=true;setTimeout(()=>{modalRoot.innerHTML='';account()},1600)}catch(err){$('#refund-feedback').innerHTML=`<div class="form-error">${esc(err.message)}</div>`}}}
async function admin(){if(!me){app.innerHTML=`<div class="container"><section class="page-head"><div class="eyebrow">RESTRICTED AREA</div><h1>Administrator<br><span class="gradient">sign in required.</span></h1><p>Admin capabilities are enforced by server-side role checks; hiding this route does not grant access.</p><button class="button button-primary" data-open-auth>Sign in${ICON('arrow','dir-icon')}</button></section></div>`;return}if(me.role!=='admin'){app.innerHTML=`<div class="container"><section class="page-head"><div class="eyebrow">ACCESS DENIED</div><h1>Administrator access<br><span class="gradient">required.</span></h1><p>Your account does not have administrative privileges.</p><a class="button button-quiet" href="#/account">Return to account</a></section></div>`;return}let d;try{d=await api('/api/admin/overview')}catch(e){app.innerHTML=`<div class="container page-head"><h1>Admin unavailable</h1><p>${esc(e.message)}</p></div>`;return}let c=d.counts;app.innerHTML=`<div class="container"><section class="dashboard-head"><div><div class="eyebrow">CONTROL ROOM / ADMIN</div><h1>Operations overview.</h1><p>Welcome back, ${esc(me.name)}. Sensitive changes are recorded in the audit log.</p></div><button class="button button-quiet button-small" id="logout-btn">Sign out</button></section><div class="stat-grid">${[['Customers',c.customers],['Orders',c.orders],['Awaiting review',c.pending],['In development',c.active],['Delivered',c.completed],['Open support',c.tickets]].map(x=>`<div class="card stat-card"><small>${x[0]}</small><strong>${x[1]}</strong></div>`).join('')}</div><div class="admin-tabs">${['Orders','Products','Support','Refunds'].map(x=>`<button class="admin-tab ${adminTab===x?'active':''}" data-admin-tab="${x}">${x}</button>`).join('')}</div><div id="admin-content"></div></div>`;$('#logout-btn').onclick=async()=>{const yes=await confirmDialog({title:'Sign out?',body:'Your session ends on this device. You can sign back in any time.',confirm:'Sign out',cancel:'Stay signed in'});if(!yes)return;await api('/api/logout',{method:'POST',body:'{}'}).catch(()=>{});me=null;csrf=null;refresh();go('/')};$$('[data-admin-tab]').forEach(b=>b.onclick=()=>{adminTab=b.dataset.adminTab;admin()});renderAdminTab(d)}
async function renderAdminTab(d){let box=$('#admin-content');if(!box)return;if(adminTab==='Orders'){box.innerHTML=`<div class="card dash-panel"><h3>All project requests</h3><div class="table-wrap"><table class="data-table"><thead><tr><th>Reference</th><th>Customer</th><th>Product</th><th>Received</th><th>Status</th><th>Update</th></tr></thead><tbody>${d.orders.map(o=>`<tr><td>${esc(o.number)}</td><td>${esc(o.name)}<br>${esc(o.email)}</td><td>${esc(o.product_title)}</td><td>${esc(o.created_at)}</td><td><span class="status-pill">${esc(o.status)}</span></td><td>${picker('status', ['Submitted','Under Review','Requirements Analysis','Quotation Sent','Awaiting Confirmation','In Development','Testing','Ready for Delivery','Delivered','Cancelled'].map(x=>({value:x,label:x})), o.status, {className:'admin-status', label:'Status'})}</td></tr>`).join('')||`<tr><td colspan="6">No order requests yet.</td></tr>`}</tbody></table></div></div>`;$$('[data-order-status]').forEach(sel=>sel.onchange=async()=>{try{await api('/api/admin/orders/status',{method:'PUT',body:JSON.stringify({id:+sel.dataset.orderStatus,status:sel.value})});toast('Order status updated.');admin()}catch(e){toast(e.message)}})}
else if(adminTab==='Products'){box.innerHTML=`<div class="dash-grid"><div class="card dash-panel"><h3>Catalog products (${d.products.length})</h3><div class="table-wrap"><table class="data-table"><thead><tr><th>Product</th><th>Category</th><th>Price label</th><th>Visibility</th><th>Actions</th></tr></thead><tbody>${d.products.map(p=>`<tr><td>${esc(p.title)}<br><span class="form-hint">${esc(p.slug)}</span></td><td>${esc(p.category)}</td><td>${esc(p.price_label)}</td><td>${p.published?'Published':'Hidden'}</td><td><button class="button button-quiet button-small" data-edit-product="${p.id}">Edit</button> <button class="button button-quiet button-small" data-toggle-publish="${p.id}">${p.published?'Unpublish':'Publish'}</button></td></tr>`).join('')}</tbody></table></div><p class="form-hint" style="margin-top:13px">Products are database-backed. Remove is a soft unpublish so order history and references stay intact. Image/file uploads are not yet enabled.</p></div><div class="card dash-panel"><h3>Add a product</h3><form id="new-product"><div class="field"><label>Title</label><input name="title" required maxlength="140"></div><div class="field" style="margin-top:10px"><label>Slug (lowercase letters, numbers, hyphens)</label><input name="slug" required pattern="[a-z0-9-]{3,100}"></div><div class="field" style="margin-top:10px"><label>Category</label>${picker('category', [{value:'Websites',label:'Websites'},{value:'Applications',label:'Applications'},{value:'Aurion',label:'Aurion'}], 'Websites', {label:'Category'})}</div><div class="field" style="margin-top:10px"><label>Summary</label><input name="summary" required maxlength="300"></div><div class="field" style="margin-top:10px"><label>Description</label><textarea name="description" required maxlength="3000"></textarea></div><div class="field" style="margin-top:10px"><label>Price label</label><input name="price_label" placeholder="Request a quote"></div><div id="product-feedback"></div><button class="button button-primary button-block" style="margin-top:12px">Create product</button></form></div></div>`;$('#new-product').onsubmit=async e=>{e.preventDefault();let payload=Object.fromEntries(new FormData(e.target));try{await api('/api/admin/products',{method:'POST',body:JSON.stringify(payload)});toast('Product added to the catalog.');await loadProducts();admin()}catch(err){$('#product-feedback').innerHTML=`<div class="form-error">${esc(err.message)}</div>`}};$$('[data-edit-product]').forEach(b=>b.onclick=async()=>{let p=d.products.find(x=>x.id===+b.dataset.editProduct);let title=prompt('Product title',p.title);if(title===null)return;let summary=prompt('Short description',p.summary);if(summary===null)return;let description=prompt('Full description',p.description);if(description===null)return;let price=prompt('Price label',p.price_label);if(price===null)return;try{await api('/api/admin/products',{method:'PUT',body:JSON.stringify({id:p.id,title,summary,description,price_label:price,category:p.category,published:!!p.published})});toast('Product updated.');await loadProducts();admin()}catch(e){toast(e.message)}});$$('[data-toggle-publish]').forEach(b=>b.onclick=async()=>{let p=d.products.find(x=>x.id===+b.dataset.togglePublish);try{await api(p.published?'/api/admin/products':'/api/admin/products',{method:p.published?'DELETE':'PUT',body:JSON.stringify(p.published?{id:p.id}:{id:p.id,title:p.title,summary:p.summary,description:p.description,price_label:p.price_label,category:p.category,published:true})});toast(p.published?'Product unpublished.':'Product published.');await loadProducts();admin()}catch(e){toast(e.message)}})}
else if(adminTab==='Support'){let tickets=[];try{tickets=await api('/api/support')}catch{}box.innerHTML=`<div class="card dash-panel"><h3>Support requests (${tickets.length})</h3>${tickets.map(t=>`<div class="order-card card"><div><h3>${esc(t.ref)} · ${esc(t.subject)}</h3><p>${esc(t.email)} · ${esc(t.created_at)}<br>${esc(t.message)}</p></div><div style="display:flex;gap:8px;align-items:center"><span class="status-pill">${esc(t.status)}</span><button class="button button-quiet button-small" data-reply-ticket="${t.id}">Reply</button><button class="button button-quiet button-small" data-close-ticket="${t.id}" ${t.status==='Closed'?'disabled':''}>Close</button></div></div>${t.messages?.map(m=>`<div class="form-hint" style="padding:4px 14px">${esc(m.sender||'Team')}: ${esc(m.message)}</div>`).join('')||''}`).join('')||'<div class="empty-state">No support requests.</div>'}</div>`;$$('[data-close-ticket]').forEach(b=>b.onclick=async()=>{try{await api('/api/admin/tickets/status',{method:'PUT',body:JSON.stringify({id:+b.dataset.closeTicket,status:'Closed'})});toast('Ticket closed.');admin()}catch(e){toast(e.message)}});$$('[data-reply-ticket]').forEach(b=>b.onclick=async()=>{let message=prompt('Reply to customer:');if(!message)return;try{await api('/api/admin/tickets/reply',{method:'POST',body:JSON.stringify({id:+b.dataset.replyTicket,message})});toast('Reply sent to ticket.');admin()}catch(e){toast(e.message)}})}
else {let refunds=[];try{refunds=await api('/api/refunds')}catch{}box.innerHTML=`<div class="card dash-panel"><h3>Refund review</h3>${refunds.map(r=>`<div class="order-card card"><div><h3>${esc(r.ref)} · ${esc(r.order_number)}</h3><p>${esc(r.reason)}<br>${esc(r.created_at)}</p></div><div style="display:flex;gap:7px;align-items:center"><span class="status-pill">${esc(r.status)}</span>${r.status==='Under review'?`<button class="button button-quiet button-small" data-refund="${r.id}" data-decision="Approved">Approve</button><button class="button button-quiet button-small" data-refund="${r.id}" data-decision="Rejected">Reject</button>`:''}</div></div>`).join('')||'<div class="empty-state">No refund requests.</div>'}<p class="form-hint">Approving records a decision only. It does not process or confirm a payment-provider refund.</p></div>`;$$('[data-refund]').forEach(b=>b.onclick=async()=>{let note=prompt(`Optional note for ${b.dataset.decision.toLowerCase()} decision:`)||'';try{await api('/api/admin/refunds/decision',{method:'PUT',body:JSON.stringify({id:+b.dataset.refund,status:b.dataset.decision,note})});toast('Refund decision recorded.');admin()}catch(e){toast(e.message)}})}}
async function loadProducts(){try{products=await api('/api/products')}catch(e){products=[]}}
/* Settings carry the brand list as well as the copy, and the brand strip is
   rendered from window.AXIA_BRANDS. Brands are applied here, after the settings
   have arrived, so a brand added or removed in the console shows up on the very
   next render rather than after a reload. On the static build the same document
   already reached brands.js synchronously, and re-applying it is idempotent. */
function applySettingsBrands(){
  if(typeof window.AXIA_BRANDS_APPLY!=='function')return;
  if(!Array.isArray(site.brands))return;
  window.AXIA_BRANDS_APPLY(site.brands);
}
async function loadSite(){try{const r=await api('/api/site');if(r&&r.settings)site={...siteDefaults,...r.settings}}catch(e){const snap=window.AXIA_STATIC&&window.AXIA_STATIC.settings;if(snap)site={...siteDefaults,...snap}}applySettingsBrands();applyOccasion(site.occasion,site.occasion_strength)}
/* The occasion palette, shipped twice on purpose.

   These are the same six colours as OCCASIONS in server/site_settings.py. The
   duplication buys two things the alternative cannot: the storefront adopts a
   theme on the first paint, before /api/site has answered, because this table
   is in the same file as the renderer; and the static GitHub build - which has
   no server at all - gets the palettes without a second fetch. The Python copy
   is the one the console validates against, so an id that reaches here is one
   the server already accepted.

   A theme is applied by overriding CSS custom properties on :root, which is
   how the site is painted already: every surface, glow and gradient in
   styles.css reads one of these variables. Nothing here touches a rule.
   `subtle` keeps the page background and pastel surfaces and only re-tints the
   interactive colour and its glow, which is the version that can sit on a
   news site without looking like a costume; `full` also tints the canvas. */
const OCCASION_PALETTES={
  none:null,
  nowruz:{accent:'#2f9e6e',accentSoft:'#7fd6a8',glow:'rgba(47,158,110,.22)',bg:'#08150f',surface:'rgba(14,38,27,.78)',ink:'#ffd166'},
  yalda:{accent:'#d1495b',accentSoft:'#ff8fa3',glow:'rgba(209,73,91,.24)',bg:'#150a10',surface:'rgba(48,14,26,.78)',ink:'#ffb3c1'},
  ramadan:{accent:'#3d8bd4',accentSoft:'#8ec5f2',glow:'rgba(61,139,212,.22)',bg:'#0a1220',surface:'rgba(16,32,54,.78)',ink:'#e8d8a8'},
  eid_fitr:{accent:'#c9a227',accentSoft:'#f0d878',glow:'rgba(201,162,39,.22)',bg:'#12100a',surface:'rgba(40,34,14,.78)',ink:'#a8e6cf'},
  eid_ghadir:{accent:'#2f9e6e',accentSoft:'#ffd166',glow:'rgba(47,158,110,.20)',bg:'#0a1510',surface:'rgba(14,38,27,.78)',ink:'#ffd166'},
  chaharshanbe_suri:{accent:'#e8663d',accentSoft:'#ffb37a',glow:'rgba(232,102,61,.24)',bg:'#150d08',surface:'rgba(48,22,12,.78)',ink:'#ffd166'},
  sizdah_bedar:{accent:'#3e9e4f',accentSoft:'#a8e063',glow:'rgba(62,158,79,.22)',bg:'#09140d',surface:'rgba(16,38,24,.78)',ink:'#a8e063'},
  muharram:{accent:'#5b6b7d',accentSoft:'#93a4b8',glow:'rgba(91,107,125,.20)',bg:'#0b0f14',surface:'rgba(20,26,34,.80)',ink:'#c8d2df'},
  new_year:{accent:'#c9a227',accentSoft:'#f5e28a',glow:'rgba(201,162,39,.22)',bg:'#12100a',surface:'rgba(40,34,14,.78)',ink:'#f5e28a'},
  christmas:{accent:'#c0392b',accentSoft:'#2f9e6e',glow:'rgba(192,57,43,.22)',bg:'#0e0a0a',surface:'rgba(38,16,16,.78)',ink:'#f2f2f2'},
  valentine:{accent:'#d64570',accentSoft:'#ff9ab5',glow:'rgba(214,69,112,.22)',bg:'#140a10',surface:'rgba(44,16,28,.78)',ink:'#ffc2d1'},
  halloween:{accent:'#e8862f',accentSoft:'#9b59b6',glow:'rgba(232,134,47,.22)',bg:'#0f0c0a',surface:'rgba(34,24,16,.80)',ink:'#9b59b6'},
  eid_mubarak:{accent:'#2f9e6e',accentSoft:'#ffd166',glow:'rgba(47,158,110,.22)',bg:'#0a1510',surface:'rgba(14,38,27,.78)',ink:'#ffd166'},
  diwali:{accent:'#e8a33d',accentSoft:'#d64570',glow:'rgba(232,163,61,.22)',bg:'#14100a',surface:'rgba(44,32,14,.78)',ink:'#ffd166'},
  lunar_new_year:{accent:'#d1342b',accentSoft:'#e8a33d',glow:'rgba(209,52,43,.24)',bg:'#140a0a',surface:'rgba(44,16,16,.78)',ink:'#ffd166'}
};
/* The variables an occasion owns. `budget` marks the ones that change the page's
   canvas rather than its ink, so `subtle` can skip them and leave the visitor's
   dark or light background exactly where they put it. */
const OCCASION_VARS=[['accent','--blue'],['accentSoft','--blue2'],['glow','--blueglow'],
                     ['bg','--bg',true],['surface','--surface',true]];
function applyOccasion(id,strength){
  const root=document.documentElement;
  const palette=OCCASION_PALETTES[id];
  const full=strength!=='subtle';
  /* Always clear first. Without this, switching from Yalda to "no occasion"
     leaves the red behind, because setting a property to '' removes the inline
     value and lets styles.css take over again - but only for the ones that were
     ever set, so every theme has to write every variable it owns. */
  for(const [,prop] of OCCASION_VARS)root.style.removeProperty(prop);
  root.removeAttribute('data-occasion');
  if(!palette)return;
  root.setAttribute('data-occasion',id);
  for(const [key,prop,isCanvas] of OCCASION_VARS){
    if(isCanvas&&!full)continue;
    if(palette[key])root.style.setProperty(prop,palette[key]);
  }
  /* The decorative ink is only a variable - no rule reads it unless a theme's
     own stylesheet does - but setting it here means an occasion that wants a
     lantern or a star can style itself in CSS without another JS branch. */
  if(palette.ink)root.style.setProperty('--occasion-ink',palette.ink);
}
/* What the console shows in its picker, exported so the two lists - the
   dropdown in the admin and the palette table above - cannot disagree. */
window.AXIA_OCCASIONS=Object.keys(OCCASION_PALETTES);
/* Reflect settings that live in the page chrome (header, footer, announcement
   bar, support assistant) rather than in a rendered route. These are re-applied
   after every route change because the mobile menu and the auth modals rebuild
   their own markup. */
/* ---- the site header, built once ---------------------------------------
   The header was written out by hand in three places: index.html for the
   storefront, and twice in server/blog.py for the blog (once for each
   language). They drifted, as hand-written copies do: the blog was missing the
   account button and the language switch, and its theme button carried a
   different icon from the storefront's.

   It is built here now, from one description, and both pages call it. A page
   that already contains a <header class="topbar"> in its markup keeps it - the
   storefront ships one so the first paint has a header before this file loads -
   and a page that does not (the server-rendered blog) gets one.

   `opts` carries the only three things that legitimately differ per page:
   the language, the address each nav item points at (the blog is not a single-
   page app), and whether the blog entry is the current page. */
/* A server-rendered article page owns its own <title>, its own <html lang> and
   its own <head>. This file runs there too, for the header, so anything that
   writes to the document as a whole has to ask first. */
function isReadingPage(){
  if(document.body&&document.body.classList)return document.body.classList.contains('blog-body');
  return !!(document.getElementById&&document.getElementById('blog-header'));
}
/* The tab title.

   One function, because the title is written from four places - the
   storefront's boot, applyBrand, the blog index and an article route - and
   when each of them composed its own string the site ended up with three
   conventions: "AXIASOFT — slogan", "AXIASOFT · Blog" and "Headline ·
   AXIASOFT". A visitor with four tabs open saw the brand four times and the
   page name never.

   The rule now: the tab says the site's name, in the language the page is
   being read in. A logo in a tab is doing the job a logo does - it says which
   site this is - and the answer is the same on every page. The brand wordmark
   is AxiaSoft in running text (AXIASOFT is the lockup), and in Persian the
   same name is written آکسیاسافت. */
function siteName(lang){
  return (lang || document.documentElement.lang) === 'en' ? 'AxiaSoft' : 'آکسیاسافت';
}
/* The announcement bar.

   The four settings for it - enabled, text, link, tone - have been in
   site_settings.py and in /api/site since the first console, and nothing on the
   storefront has ever drawn them: an operator could switch a banner on, write
   it, choose a colour for it, save it, and see no change on the site. That is
   what this draws.

   It is prepended to <main> rather than fixed to the top, so it pushes the page
   down instead of covering the header; a notice that hides the navigation is a
   notice about itself. It is drawn on every route, because a message to
   visitors is not a property of the home page.

   Dismissal is per-version. `show_banner_again` is a counter an operator raises
   to make everybody see the bar again after the wording changed - without it,
   the first dismissal is permanent and the second announcement is never read by
   anyone who saw the first. */
const BANNER_KEY='axia-banner-seen';
function announcementBar(){
  if(!site.announcement_enabled)return '';
  const text=String(site.announcement_text||'').trim();
  if(!text)return '';
  const version=String(Number(site.show_banner_again)||0);
  try{ if(localStorage.getItem(BANNER_KEY)===version)return '' }catch(e){}
  const tone=['info','promo','warning'].includes(site.announcement_tone)?site.announcement_tone:'info';
  const link=String(site.announcement_link||'').trim();
  /* The link is only rendered when it is http(s) or a hash route: a banner is
     operator text and an unchecked href is how a site gets asked to host
     javascript:. */
  const safe=/^(https?:\/\/|#\/)/.test(link)?link:null;
  return `<div class="announce announcement-${tone}" role="status" data-banner-version="${esc(version)}">
    <span class="announce-text">${esc(text)}</span>
    ${safe?`<a class="announce-link" href="${esc(safe)}">${esc(document.documentElement.lang==='fa'?'بیشتر':'Read more')}${ICON('arrow','dir-icon')}</a>`:''}
    <button type="button" class="announce-close" data-act="banner-dismiss" aria-label="${esc(document.documentElement.lang==='fa'?'بستن این پیام':'Dismiss this message')}">${ICON('close')}</button>
  </div>`
}
/* Drawn whenever #app's content is replaced.

   Hooking the end of render() would miss every route that returns early - the
   product grid, the contact form, the article reader - and hooking the start
   would be worse: each of those reassigns #app.innerHTML and wipes the bar it
   had just been given. A MutationObserver sees the finished content whichever
   branch produced it, which is the property that matters for a piece of chrome
   that belongs to the page rather than to a page.

   The guard is what stops it recursing: inserting the bar is itself a mutation,
   so the callback has to ignore its own work. */
function paintAnnouncement(){
  const main=document.querySelector('#app');
  if(!main)return;
  const html=announcementBar();
  const existing=main.querySelector(':scope > .announce');
  /* Compared before touching the DOM. A synchronous "I am painting" flag does
     not work here: MutationObserver callbacks are delivered after the current
     task, so the flag is always back to false by the time the observer runs and
     the function calls itself for ever. Comparing the current bar with the one
     that should be there terminates on the first pass that changes nothing. */
  /* Compared on a signature, not on outerHTML: the browser normalises what it
     was given (attribute order, whitespace, implied tags), so the string that
     comes back is never byte-identical to the string that went in and the
     comparison would never match - which is the same infinite loop by a
     different route. The three things that decide what the bar contains are
     stable enough to compare, and that is all this needs. */
  const sig=html?[site.announcement_text,site.announcement_tone,site.show_banner_again,
    site.announcement_link,document.documentElement.lang].join('\u0001'):'';
  if((existing?existing.dataset.bannerSig:'')===sig)return;
  if(existing)existing.remove();
  if(html){
    main.insertAdjacentHTML('afterbegin',html);
    const drawn=main.querySelector(':scope > .announce');
    if(drawn)drawn.dataset.bannerSig=sig;
  }
}
function watchAnnouncement(){
  const main=document.querySelector('#app');
  if(!main||typeof MutationObserver!=='function')return;
  new MutationObserver(()=>paintAnnouncement()).observe(main,{childList:true});
}
function setSiteTitle(lang){
  /* A server-rendered article owns its <title>: it is the headline a search
     engine indexed, and replacing it here would put a logo where the article
     was. Every other page is this app's to name. */
  if(isReadingPage())return;
  document.title=siteName(lang);
}

function headerHTML(opts){
  const o = opts || {};
  const lang = o.lang === 'en' ? 'en' : 'fa';
  const href = o.href || (path => path);
  const current = o.current || '';
  /* The labels come from the site dictionary, not from a second list kept
     here. A private list is how the two headers drifted apart in the first
     place: this function's first version carried its own Persian, and the
     word for the About link was spelled one way here and another way in the
     dictionary - the same word, two spellings, one page apart. */
  /* AXIA_T reads the page's language from <html lang>. On the English blog the
     document says so, but a page can also ask for a language explicitly, which
     is what happens while i18n.js is still settling. A missing translation
     returns the English source, so an unknown key is never a blank link. */
  const dict = window.AXIA_T || (v => v);
  const L = lang === 'en' ? (v => v) : dict;
  const otherLang = lang === 'en' ? 'fa' : 'en';
  /* The dictionary key is the English word, so each entry is the route and the
     word to look up. AURION is a product name, not a word: it is never
     translated, exactly as AXIASOFT is never translated. */
  const items = NAV_ORDER.map(key => [key, NAV_WORDS[key]]);
  /* Publish the resolved destinations and the visibility flags for the other
     things that draw navigation - the phone menu, and anything added later.
     This is the only place that knows how a route is spelled on this page:
     the storefront writes "#/products", the blog "/#/products", and under a
     published sub-path "/AxiaPlatform/#/products". Building those strings a
     second time is how the drawer's links ended up pointing at
     /blog/#/products. */
  window.AXIA_NAV = {};
  /* Every known destination, not just the ones in the menu. This table is the
     one place that knows how a route is spelled on this page, and the drawer
     looks its hrefs up here. Publishing only the menu's entries would quietly
     narrow that table to whatever happens to be a tab today, so the loop walks
     the route dictionary instead - a route that is not in the menu is still a
     route the drawer may need to name. */
  for (const key of Object.keys(NAV_WORDS)) window.AXIA_NAV[key] = href(key);
  const nav = items.map(([key, word]) => {
    /* Every entry is looked up, AURION included. It used to be the exception -
       a null in NAV_WORDS and a hardcoded 'AURION' in the template - which
       meant the one product name in the menu was also the one entry that never
       reached the dictionary. The rest of the site's Persian copy already says
       «اوریون»: the assistant's sample question, the FAQ answers, the console
       labels. The header was the only place still printing the Latin word, and
       in a right-to-left menu of Persian words it read as an English line that
       had been pasted in by mistake. */
    const text = navLabel(key, lang) || L(word);
    const now = current === key ? ' aria-current="page"' : '';
    /* The marker says "this entry is AURION", not "this entry is Latin":
       it is what the phone menu and the drawer key on to find the same word,
       and what a stylesheet hook would use if the lockup ever needs one. It is
       no longer a font switch - in Persian the label is «اوریون», which
       belongs in Vazirmatn like the links beside it. */
    const latin = key === 'aurion' ? ' data-aurion' : '';
    return `<a href="${esc(href(key))}"${latin}${now}>${esc(text)}</a>`;
  }).join('');
  const signIn = L('Sign in');
  return `<header class="topbar"><a href="${esc(href('home'))}" class="brand" id="brand-link" aria-label="AXIASOFT home"><span class="brand-mark" id="brand-mark"><img src="${assetUrl('brand/axiasoft-original.webp')}" alt="AXIASOFT original symbol"></span><img class="brand-wordmark" id="brand-wordmark" src="${assetUrl('brand/axiasoft-wordmark.webp')}" alt="AXIASOFT wordmark"><span class="brand-name" id="brand-name" hidden></span></a>
    <nav class="nav-links" aria-label="${esc(L('Main navigation'))}">${nav}</nav>
    <div class="nav-actions"><button class="theme-toggle" type="button" role="switch" aria-checked="${document.documentElement.dataset.theme==='dark'?'true':'false'}" aria-label="${esc(L('Switch to light theme'))}" title="${esc(L('Switch to light theme'))}"><span class="theme-track"><span class="theme-thumb"><span class="theme-icon">${ICON('moon')}</span></span></span></button><button class="button button-small button-quiet language-toggle" id="languageToggle" data-lang="${otherLang}" aria-label="${esc(otherLang === 'fa' ? L('Switch language to Persian') : L('Switch to English'))}" title="${esc(otherLang === 'fa' ? L('Switch to Persian') : L('Switch to English'))}">${otherLang === 'fa' ? 'FA' : 'EN'}</button><button class="icon-button account-button" id="accountButton" aria-label="${esc(signIn)}" title="${esc(signIn)}"><span class="account-icon"></span></button><a class="button button-small button-primary nav-cta" href="${esc(href('contact'))}"><span class="button-label">${esc(L('Start a project'))}</span><svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M7 17 17 7M9 7h8v8"/></svg></a><button class="mobile-menu icon-button" id="mobileMenuButton" aria-label="${esc(L('Open menu'))}" aria-expanded="false" aria-haspopup="true">${ICON('menu')}</button></div>
  </header>`;
}
function mountHeader(opts){
  if ($('.topbar')) return;
  const main = $('main');
  if (!main) return;
  main.insertAdjacentHTML('beforebegin', headerHTML(opts));
}
/* The footer, built from the same dictionary as the header and the same
   destinations.

   The blog carried its own footer in blog.py: three links instead of four,
   "© AXIASOFT" with no year in it, and the tagline from a private Python
   table. It was the same mistake as the header, in the one part of the page
   nobody looks at, and it is why the bottom of an article still read as a
   different site. The storefront's markup is the reference; this reproduces
   it. */
function footerHTML(opts){
  const o = opts || {};
  const lang = o.lang === 'en' ? 'en' : 'fa';
  const href = o.href || (path => path);
  const dict = window.AXIA_T || (v => v);
  const L = lang === 'en' ? (v => v) : dict;
  const year = new Date().getFullYear();
  const links = [['privacy', 'Privacy'], ['terms', 'Terms'],
                 ['refunds-policy', 'Refund policy'], ['contact', 'Contact']];
  const items = links.map(([key, word]) =>
    `<a href="${esc(href(key))}">${esc(L(word))}</a>`).join('');
  return `<footer class="footer">
<div class="footer-top"><a class="brand" href="${esc(href('home'))}"><span class="brand-mark"><img src="${assetUrl('brand/axiasoft-original.webp')}" alt="AXIASOFT original symbol"></span><img class="brand-wordmark" src="${assetUrl('brand/axiasoft-wordmark.webp')}" alt="AXIASOFT wordmark"></a><p>${esc(L('Thoughtful software. Built for what comes next.'))}</p><div class="footer-links">${items}</div></div>
<div class="footer-bottom"><span>© <span id="year">${year}</span> AXIASOFT. ${esc(L('All rights reserved.'))}</span><span>${esc(L('Engineered with intent'))} <span class="blue">✦</span></span></div>
</footer>`;
}
function mountFooter(opts){
  if ($('footer.footer')) return;
  const main = $('main');
  if (!main) return;
  main.insertAdjacentHTML('afterend', footerHTML(opts));
}
/* The blog is server-rendered and its markup is Persian or English depending on
   the address, so it passes its own language and links in. */
window.AXIA_MOUNT_HEADER = function(lang, hrefs, current){
  mountHeader({lang: lang, href: path => (hrefs && hrefs[path]) || path, current: current});
};
/* If this page has no header and is not the storefront, build one *now*, before
   any of the module-level code below reaches for a header control. The blog
   tag carries the page's language and links as a data attribute; a page that
   has its own header in the markup (the storefront) skips all of this. */
(function mountOwnHeaderNow(){
  if ($('.topbar') || $('#app')) return;
  /* A JSON block, not an attribute on the <script>: app.js is deferred, and a
     deferred script has no document.currentScript by the time it runs. */
  const spec = document.getElementById('blog-header');
  let opts = null;
  try { opts = JSON.parse(spec ? spec.textContent : 'null'); } catch (e) { opts = null; }
  if (!opts) return;
  const href = path => (opts.hrefs || {})[path] || path;
  mountHeader({lang: opts.lang, href, current: opts.current});
  mountFooter({lang: opts.lang, href});
})();
function applyChrome(){
  /* Which sections are switched on, by route.
     The lookup used to be by exact href, which only worked on the storefront,
     where a link is written "#/products". The blog's header is built with the
     deployment path in front of it - "/#/products", or "/AxiaPlatform/#/products"
     when published under a sub-path - so every one of those links matched
     nothing and stayed visible even after an administrator hid the section.
     That is the nav list disagreeing between the two pages: same words, but
     only one of them obeying the settings. The route is the part after the
     '#', so it survives any base path. */
  $$('.nav-links a, .mobile-nav a, .footer-links a').forEach(a => {
    const href = a.getAttribute('href') || '';
    const route = href.slice(href.indexOf('#/') + 1);
    const flag = NAV_FLAGS[route];
    if (flag) a.hidden = !visible(flag);
    /* The storefront ships a static header so the first paint has one, and
       i18n.js translates its text nodes from the dictionary. AURION is not in
       that dictionary - it must not be, or the product's own display headline
       would turn Persian too - so the one link that needs a word the
       dictionary does not carry is written here, where the language is known
       and the link has already been found by route. Runs on every applyChrome,
       so it also corrects the link when the visitor switches language without
       a reload. */
    if (a.hasAttribute('data-aurion')) {
      a.textContent = navLabel('aurion', document.documentElement.lang) || 'AURION';
    }
  });
  applyBrand();
  const cta = $('.nav-cta');
  if (cta) cta.hidden = !visible('show_contact');
  /* Two independent reasons to hide the launcher: the operator switched the
     assistant off in settings, or it is switched off in code. This line runs
     after the flag check above and used to undo it - `hidden = !visible(...)`
     with the setting on wrote `false` straight back over the hidden element. */
  const chat = $('#chat-launcher');
  if (chat) chat.hidden = !XIONA_ENABLED || !visible('show_assistant');

  const footNote = $('.footer-top>p');
  if (footNote && site.footer_note) footNote.textContent = site.footer_note;

  const links = $('.footer-links');
  if (links && !links.querySelector('[data-contact]')) {
    let extra = '';
    if (site.contact_email) extra += `<a data-contact href="mailto:${esc(site.contact_email)}">${esc(site.contact_email)}</a>`;
    if (site.contact_phone) extra += `<a data-contact href="tel:${esc(String(site.contact_phone).replace(/[^+0-9]/g, ''))}">${esc(site.contact_phone)}</a>`;
    if (site.github_url) extra += `<a data-contact href="${esc(site.github_url)}" target="_blank" rel="noopener noreferrer">GitHub${ICON('arrow','dir-icon')}</a>`;
    if (extra) links.insertAdjacentHTML('beforeend', extra);
  }
}
/* The contact page's product list scrolls inside its card. Two things have to
   be true for that to work for everyone, and neither is knowable from the
   markup: whether the list actually overflows at this viewport (a dozen
   products on a tall monitor may not) and whether the visitor can see the
   scrollbar. So measure it and say so: data-scrollable turns on the "scroll
   this list" line, and the list is only a tab stop when there is something to
   scroll to - a focusable box that does not move is a dead stop in the middle
   of the tab order.

   A ResizeObserver rather than a window listener: the list also changes height
   when the catalog is republished or a product gains a summary line, neither
   of which resizes the window. */
function bindContactScroll(){
  const card=$('.contact-card-scroll');
  const list=card&&$('.contact-products',card);
  if(!list)return;
  const measure=()=>{
    const over=list.scrollHeight-list.clientHeight>2;
    card.setAttribute('data-scrollable',over?'true':'false');
    if(over)list.setAttribute('tabindex','0');
    else list.removeAttribute('tabindex');
  };
  /* Arrow keys, Page Up/Down, Home and End move the page, not the list, even
     when the list has focus - that is what overflow on a plain div gives you.
     A scroll box that takes a tab stop should also take these keys, or the tab
     stop is somewhere to land and not somewhere to work. Space is left alone:
     on a focused list it means "page down", which is already what it does. */
  list.addEventListener('keydown',e=>{
    if(card.getAttribute('data-scrollable')!=='true')return;
    const line=48;
    const page=Math.max(64,list.clientHeight-64);
    const by={
      ArrowDown:()=>list.scrollTop+line,
      ArrowUp:()=>list.scrollTop-line,
      PageDown:()=>list.scrollTop+page,
      PageUp:()=>list.scrollTop-page,
      Home:()=>0,
      End:()=>list.scrollHeight,
    }[e.key];
    if(!by)return;
    e.preventDefault();
    const calm=matchMedia('(prefers-reduced-motion: reduce)').matches;
    list.scrollTo({top:by(),behavior:calm?'auto':'smooth'});
  });
  measure();
  /* A viewport change is the other way the list starts or stops overflowing:
     the card's cap is in vh, and the mobile breakpoint un-stacks the aside.
     A resize listener does not fire in jsdom, so nothing here can depend on
     it, but on a real screen it is what keeps the hint honest. */
  window.addEventListener('resize',measure,{passive:true});
  if(typeof ResizeObserver==='function'){
    if(bindContactScroll.ro)bindContactScroll.ro.disconnect();
    bindContactScroll.ro=new ResizeObserver(measure);
    bindContactScroll.ro.observe(list);
    /* The card's cap is a max-height: the list grows into it, so observing the
       list alone would never see the cap kick in. */
    bindContactScroll.ro.observe(card);
  }
  /* Images and fonts settle after first paint and change the measured height.
     One frame is not always enough, so this is the load event rather than
     requestAnimationFrame. */
  window.addEventListener('load',measure,{once:true});
}
/* The contact form works without an account. It posts to /api/contact,
   which files the message as a ticket the console already lists, and shows
   the reference number so the visitor has something to quote back. A failed
   request reports the server's own sentence rather than a generic error,
   because the most common failures (a short message, a mistyped address) are
   fixable and the visitor should know which one it was. */
function bindContactForm(){
  const form=$('#contact-form');
  if(!form)return;
  form.onsubmit=async e=>{
    e.preventDefault();
    const box=$('#contact-feedback');
    const payload=Object.fromEntries(new FormData(form));
    const button=form.querySelector('button[type=submit]');
    box.innerHTML='';
    if(!payload.name||payload.name.trim().length<2){box.innerHTML='<div class="form-error">Please tell us your name.</div>';return}
    if(!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(String(payload.email||'').trim())){box.innerHTML='<div class="form-error">That email address does not look complete.</div>';return}
    if(String(payload.message||'').trim().length<20){box.innerHTML='<div class="form-error">Please describe the project in at least 20 characters.</div>';return}
    button.disabled=true;
    try{
      const res=await api('/api/contact',{method:'POST',body:JSON.stringify(payload)});
      form.querySelectorAll('input,textarea').forEach(el=>{el.value=''});
      box.innerHTML=`<div class="form-success">Message sent. Your reference is <b>${esc(res.ref)}</b>. We reply within two working days.</div>`;
      toast('Message sent.');
    }catch(err){
      box.innerHTML=`<div class="form-error">${esc(err.message)}</div>`;
    }finally{button.disabled=false}
  };
}
function render(){let raw=decodeURIComponent(location.hash.slice(1)||'/');let [path,query]=raw.split('?');currentPath=path;

/* Before anything else, because this is a state of the whole site rather than
   of one route: the check sits above every branch so no route can be
   forgotten, including the ones added later. /admin is exempt - it is not
   routed here, but leaving it out of the exemption would be a trap. */
if(path!=='/admin'&&underMaintenance(path)){app.innerHTML=maintenancePage();return}
if(path==='/products'&&!visible('show_catalog')){app.innerHTML=sectionOff('catalog');return}if(path==='/products'){let params=new URLSearchParams(query||'');productFilter=params.get('category')||productFilter;app.innerHTML=catalog();bindFilters();paceBrandMarquee(app);return}
/* '#/' is the AXIASOFT home. A visitor who follows any link back to it is
   asking for the studio, not for the last product brand they browsed, so the
   brand is dropped here too. Without this the header kept showing e.g. Homa
   after a trip home, and the brand could only be cleared from the catalog. */
if(path==='/'){productFilter='All';if(localStorage.getItem(BRAND_STORAGE)){localStorage.removeItem(BRAND_STORAGE);activeBrand=null}applyBrand();app.innerHTML=home();paceTrustMarquee(app);return}
/* The blog is a route now, not a separate document. Both forms render into
   #app: the list, and one article by slug. They are async and guarded, so a
   visitor who presses Back while a post is loading does not get that post
   painted over the page they asked for. */
if(path==='/blog'||path.startsWith('/blog/')){blogRoute(path.split('/')[2]||null);return}if(path==='/about'){app.innerHTML=visible('show_about')?about():sectionOff('about');return}if(path==='/services'){app.innerHTML=visible('show_services')?services():sectionOff('services');return}if(path==='/contact'){app.innerHTML=visible('show_contact')?contact():sectionOff('contact');/* Bound only when the form is on the page: with contact paused the element does not exist, and a listener on null is a page error. */if(visible('show_contact')&&!site.pause_contact)bindContactForm();bindContactScroll();return}if(path==='/aurion'){app.innerHTML=visible('show_aurion')?aurion():sectionOff('aurion');return}if(path==='/aurion/plans'){app.innerHTML=visible('show_aurion')?aurionPlans():sectionOff('aurion');return}if(path==='/account'){account();return}if(path==='/messages'||path.startsWith('/messages/')){messenger(path.split('/')[2]||null);return}if(path==='/admin'){location.assign('/admin/');return}if(path==='/privacy'||path==='/terms'||path==='/refunds-policy'){app.innerHTML=policy(path.slice(1));return}if(path.startsWith('/products/')){let slug=path.split('/')[2];let p=products.find(x=>x.slug===slug);if(!p){api('/api/products/'+encodeURIComponent(slug)).then(x=>{products.push(x);app.innerHTML=detail(x)}).catch(()=>{app.innerHTML='<div class="container page-head"><h1>Product not found</h1><a href="#/products">Return to products</a></div>'});return}app.innerHTML=detail(p);return}/* The preview is a layer over the page, not a route of its own: it opens over
   whatever the visitor was looking at and closing it returns them there. The
   hash is kept in step so a shared link lands on the same preview, and the
   route below re-creates the layer when the page loads directly at that hash. */
if(path.startsWith('/preview/')){let slug=path.split('/')[2];let p=products.find(x=>x.slug===slug);if(!p){app.innerHTML='<div class="container page-head"><h1>Preview not found</h1><a class="back-link" href="#/products">Return to products</a></div>';return}app.innerHTML=catalog();bindFilters();setTimeout(()=>openPreview(slug,false),0);return}app.innerHTML=home()}
/* The blog loads this file too, and it is not a single-page app: there is no
   #app to render into and no #year in its footer. Everything from here to the
   end of this file is the storefront's routing and must not run there. The
   header, the theme and the account button are wanted on both pages, so those
   run first and only the routing below is skipped. */
const YEAR=$('#year');if(YEAR)YEAR.textContent=new Date().getFullYear();themeInit();applyThemePreference();applyChrome();
/* The blog loads this file for the header, the theme and the account button -
   it does not want the storefront's router. Everything below is the storefront
   app; `IS_SHOP` is false on the blog, and only the calls that would render
   into #app or read storefront-only markup consult it. The helpers stay
   defined either way, because the header's chrome (applyChrome, applyBrand)
   needs them on both pages. */
const IS_SHOP = !!$('#app');
/* Boot used to be a waterfall: settings, then products, then the session, and
   only then the first paint. The three requests do not depend on each other —
   settings decide which sections exist, products fill the grid, the session
   decides one header button — so they run together and the page paints after
   one round trip instead of three. Measured on a local server: 3 sequential
   awaits cost ~3x the latency of the slowest one, which on a phone is the
   difference between a page that appears and a page that hangs on a spinner.

   Two rules keep this honest:
   - the first render happens as soon as settings and products are in, not
     after the session, so signing in never delays a public page;
   - a failed settings request still renders (siteDefaults), rather than
     stranding the visitor on the loading state. */
(function boot(){
  /* The blog has no #app: it loads this file for the header, the theme and the
     account button, and its article is already server-rendered. Boot must not
     try to paint a storefront into a node that is not there. It still loads the
     site settings, because the header's visibility flags and the brand colours
     come from them. */
  if(!IS_SHOP){
    loadSite().then(()=>{applyChrome();applyThemePreference()}).catch(()=>{});
    refresh();
    return;
  }
  const paint=()=>{render();applyChrome();teachXiona()};
  /* The bar follows content, and on this page the content is replaced by
     render() above. Watching #app is what keeps the two in step. */
  watchAnnouncement();
  const siteReady=loadSite().then(()=>{applyChrome();applyThemePreference()});
  const productsReady=loadProducts();
  /* The session only changes the account button — refresh() rewrites that
     button itself — so it must never hold the first paint. It is awaited
     separately and finishes whenever it finishes. */
  refresh();
  Promise.all([siteReady,productsReady]).then(paint).catch(paint);
})();if(IS_SHOP)window.addEventListener('hashchange',()=>{if(location.hash.includes('/products?category=')){productFilter=new URLSearchParams(location.hash.split('?')[1]).get('category')||'All'}render();applyChrome();teachXiona();
/* Jump, not glide. Every tab used to animate the scroll back to the top, so
   a visitor who was reading the bottom of the catalog saw the page slide up
   through the new content before it settled - the tab change read as a
   re-render rather than a new page. The blog made it worse because it reloaded
   the document; a route change should land already at the top. */
window.scrollTo(0,0)});document.addEventListener('click',e=>{const pick=e.target.closest('[data-brand-pick]');if(pick){setBrand(pick.dataset.brandPick);return}if(e.target.closest('[data-brand-clear]')){clearBrand();return}
/* Pressing the header lockup while a product brand is running returns to
   AXIASOFT. The link has always pointed at '#/', but the home route never
   touched the brand, so from the home page the href was already satisfied: the
   hash did not change, no navigation happened, and the brand logo stayed put.
   This drops the brand itself rather than calling clearBrand(), which would
   take the visitor to the catalog — the logo means home, not products. */
if(e.target.closest('#brand-link')&&currentBrand()){
  e.preventDefault();
  localStorage.removeItem(BRAND_STORAGE);
  activeBrand=null;
  applyBrand();
  if(location.hash&&location.hash!=='#/')location.hash='#/';
  return}const previewBtn=e.target.closest('[data-preview]');if(previewBtn){e.preventDefault();openPreview(previewBtn.dataset.preview);return}let btn=e.target.closest('[data-order]');
/* Requests are paused: the button stays on the page, because removing it
   would leave a product card with no way forward at all, but pressing it says
   why instead of opening a form that cannot be submitted. */
if(btn){
  if(site.pause_checkout)toast(site.maintenance_message||'Requests are paused right now.');
  else orderModal(btn.dataset.order);
}if(e.target.closest('[data-open-auth]'))openAuth();if(e.target.closest('[data-aurion-presentation]'))toast('AURION is a symbolic showcase; purchasing is not enabled.');/* A card is a door to the product itself, not to a description of it.
   Clicking the body of a product card used to navigate to /products/<slug>,
   a page of text about the product. What the visitor came for is the thing:
   the cover, the live site, the concept page. So the body of the card opens
   that preview full-screen, and the "Details" button inside it stays the way
   to the written page. Anything inside the card that is itself a control -
   a link, a button, the order form - keeps its own behaviour. */
const aurionCardEl=e.target.closest('[data-aurion-card]');if(aurionCardEl&&!e.target.closest('a,button')){location.hash='#/aurion';return}
const aurionOpen=e.target.closest('[data-aurion-open]');if(aurionOpen){e.preventDefault();location.hash='#/aurion';return}
/* Dismissing the announcement remembers the VERSION it dismissed, not merely
   that it dismissed one: raising `show_banner_again` in the console changes
   the number, the comparison fails, and the new message is shown. */
const bannerClose=e.target.closest('[data-act="banner-dismiss"]');
if(bannerClose){
  const bar=bannerClose.closest('.announce');
  try{ localStorage.setItem(BANNER_KEY,(bar&&bar.dataset.bannerVersion)||'0') }catch(err){}
  if(bar)bar.remove();
  return
}
const cardEl=e.target.closest('[data-open-product]');if(cardEl&&!e.target.closest('a,button,[data-order]')){openPreview(cardEl.dataset.openProduct)}});
/* Keyboard parity: a card is focusable and responds to Enter/Space. */
document.addEventListener('keydown',e=>{if(e.key!=='Enter'&&e.key!==' ')return;const cardEl=e.target.closest&&e.target.closest('[data-open-product]');if(!cardEl||e.target.closest('a,button'))return;e.preventDefault();openPreview(cardEl.dataset.openProduct)});
document.addEventListener('keydown',e=>{if(e.key!=='Enter'&&e.key!==' ')return;const a=e.target.closest&&e.target.closest('[data-aurion-card]');if(!a||e.target.closest('a,button'))return;e.preventDefault();location.hash='#/aurion'});
/* Xiona — the assistant behind the launcher.

   It is self-contained: public/xiona.js builds a searchable knowledge base in
   the browser out of what this site publishes, and answers from it. No key, no
   outbound request, no model download. The server build uses the same scoring
   via /api/agent; on the static build this is the only path, and it is enough.

   The knowledge grows as the site grows: every render teaches Xiona the page
   the visitor is looking at, and the snapshot carries the catalog and the
   articles. Nothing here reads orders, accounts or payments. */
/* Hidden, not deleted. Removing the element took `#chat-launcher` out of the
   page, which left one name meaning different things depending on a feature
   flag. A hidden element is not focusable, not announced and not clickable,
   which is all "removed" needs to mean - and switching the feature back on is
   then one word, with no markup to restore. `hidden` is set here and again in
   applyChrome(), because applyChrome rewrites it from the site settings. */
if(!XIONA_ENABLED){
  $$('#chat-launcher, .chat-panel').forEach(el=>{el.hidden=true;el.setAttribute('aria-hidden','true');el.tabIndex=-1});
}
const launcher=XIONA_ENABLED?$('#chat-launcher'):null;
if(launcher)launcher.onclick=toggleChat;
/* Start fetching the assistant when a pointer or a finger reaches for it rather
   than when the click lands: the panel still opens on the click, and the script
   is usually already parsed by then. Nothing downloads for a visitor who only
   scrolls past. */
if(launcher)['pointerenter','focus','touchstart'].forEach(ev=>launcher.addEventListener(ev,wantXiona,{once:true,passive:true}));
/* The launcher changes shape with the panel: a circle invites a question, the
   pill says who the visitor is already talking to. */
function syncLauncher(){const l=$('#chat-launcher');if(!l)return;l.classList.toggle('is-open',chatOpen);l.setAttribute('aria-expanded',String(chatOpen));l.setAttribute('aria-label',chatOpen?'Close the Xiona assistant':'Open the Xiona assistant')}

/* One engine for the session. It is built lazily on first use so the launcher
   costs nothing until someone asks something. */
let xiona=null,xionaPagesSeen={};
/* The assistant's Persian/English vocabulary is a 45 KB table that only it
   reads. It used to ride along in the catalog snapshot, so every visitor
   downloaded it before the hero had resolved, whether or not they ever opened
   the chat. app.js fetches it the first time the panel is opened and merges it
   into the snapshot the engine reads; a second open reuses the same promise. */
let vocabularyRequest=null;
function loadVocabulary(){
  if(window.AXIA_STATIC&&Array.isArray(window.AXIA_STATIC.pairs)&&window.AXIA_STATIC.pairs.length)return Promise.resolve(window.AXIA_STATIC.pairs);
  if(vocabularyRequest)return vocabularyRequest;
  const base=document.baseURI||location.href;
  /* Same guard as loadKnowledge(): a throw here would escape before the promise
     exists, so the caller's .catch() could never see it.

     Two homes, tried in order. The static build writes data/vocabulary.js, a
     plain script that assigns into window.AXIA_STATIC. The server build serves
     public/ and cannot serve that path - data/ also holds the SQLite database -
     so it answered 404, and without the dictionary the engine cannot cross
     languages: 'محصولات چیه؟' was refused as an unpublished word even though the
     catalog was indexed one request away. The server now offers the same table
     as JSON at /api/xiona/vocabulary; the second attempt is what a server
     install actually uses. A static build never needs it. */
  vocabularyRequest=Promise.resolve()
    .then(()=>fetch(new URL('data/vocabulary.js',base).href,{cache:'force-cache'}))
    .then(r=>{
      if(r.ok)return r.text().then(text=>{
        if(!text)return[];
        /* A snapshot file is a plain script, not JSON: it assigns to the same
           window.AXIA_STATIC the rest of the build writes to. Evaluating it is
           what the browser would have done had the tag been in the page. */
        new Function(text)();
        return (window.AXIA_STATIC&&window.AXIA_STATIC.pairs)||[];
      });
      /* No static file: ask the server for the same table. */
      return fetch('/api/xiona/vocabulary',{credentials:'same-origin',cache:'force-cache'})
        .then(r2=>r2.ok?r2.json():null)
        .then(d=>{
          if(!d||!Array.isArray(d.pairs)||!d.pairs.length)return[];
          window.AXIA_STATIC=window.AXIA_STATIC||{};
          window.AXIA_STATIC.pairs=d.pairs;
          return d.pairs;
        });
    })
    .catch(()=>[]);
  return vocabularyRequest;
}
/* The page copy the assistant indexes, on a build that ships no snapshot.

   The static build writes data/products.js, and learnSite() reads it from
   window.AXIA_STATIC. The server build deliberately carries no snapshot (the
   server catalog stays empty), so that object is undefined there and the
   assistant was indexed with nothing but the footer and the panel text: two
   chunks. Every question - 'AURION چیست؟' included - came back as "this site
   does not publish anything about that", while /api/agent on the same server
   answered it correctly, because the server has the index and the browser did
   not.

   The server now serves the same public page copy at /api/xiona/knowledge.
   Fetching it here is what makes the two builds agree. A build with a snapshot
   never asks - that is the check at the top - so the demo keeps its one
   request.
*/
let knowledgeRequest=null;
function loadKnowledge(){
  if(window.AXIA_STATIC&&Array.isArray(window.AXIA_STATIC.pages)&&window.AXIA_STATIC.pages.length)return Promise.resolve(window.AXIA_STATIC);
  if(knowledgeRequest)return knowledgeRequest;
  /* Wrapped so a browser without fetch - and the DOM test harnesses - gets a
     resolved-null rather than a throw. Every caller chains .catch(), but a
     throw here happens before the promise exists, so the guard has to be here. */
  knowledgeRequest=Promise.resolve()
    .then(()=>fetch('/api/xiona/knowledge',{credentials:'same-origin'}))
    .then(r=>r.ok?r.json():null)
    .then(data=>{
      if(!data)return null;
      /* learnSite() reads pages and pairs from window.AXIA_STATIC, and the
         engine reads the same object for the vocabulary, so the answer is
         parked where both already look rather than threading a new argument
         through every caller. */
      window.AXIA_STATIC=window.AXIA_STATIC||{};
      if(Array.isArray(data.pages)&&data.pages.length)window.AXIA_STATIC.pages=data.pages;
      if(Array.isArray(data.pairs)&&data.pairs.length)window.AXIA_STATIC.pairs=data.pairs;
      return window.AXIA_STATIC;
    })
    .catch(()=>null);
  return knowledgeRequest;
}
function xionaEngine(){
  if(xiona)return xiona;
  if(!window.Xiona){xiona=null;return null}
  xiona=new window.Xiona.Engine().learnSite({document:document,window:window});
  return xiona;
}
/* Every render re-teaches the assistant the page in front of the visitor, so a
   post published from the console is answerable without a redeploy.

   This used to run on boot, which meant every visitor paid for the assistant:
   xiona.js (66 KB) was a blocking script, and the first render built a BM25
   index over the whole site whether or not anyone ever opened the panel. Most
   visitors never do. The assistant now loads the first time a visitor reaches
   for it — the launcher, the panel, or a click on "Ask Xiona" — and this
   function records the page so the engine learns it when it arrives. */
let xionaWanted=false,xionaRequest=null;
function wantXiona(){
  if(xionaWanted)return Promise.resolve();
  xionaWanted=true;
  return loadXiona();
}
/* Load xiona.js on demand. The script tag is still in index.html for the
   no-JavaScript and crawler case, but with data-src instead of src, so the
   browser does not fetch or parse it until somebody asks. */
function loadXiona(){
  if(!XIONA_ENABLED)return Promise.resolve();   // see XIONA_ENABLED above
  if(window.Xiona)return Promise.resolve();
  if(xionaRequest)return xionaRequest;
  const tag=document.querySelector('script[data-xiona]');
  if(!tag)return Promise.resolve();
  xionaRequest=new Promise((resolve)=>{
    const el=document.createElement('script');
    el.src=tag.dataset.src||tag.src;
    el.defer=true;
    el.onload=resolve;
    el.onerror=resolve;   /* a failed assistant must not break the page */
    document.head.appendChild(el);
  });
  return xionaRequest;
}
function teachXiona(){
  /* Nothing to do until the assistant is wanted: building the index for a
     closed panel was the most expensive thing on a cold page. */
  if(!xionaWanted)return;
  const engine=xionaEngine(); if(!engine)return;
  const source=window.Xiona.readSite({document:document,window:window,path:location.hash});
  const page=source.pages[0]; if(!page||xionaPagesSeen[page.route])return;
  xionaPagesSeen[page.route]=true;
  engine.learn(source);
}

function toggleChat(){
  /* Opening the panel is the first moment the assistant is worth its bytes: the
     script itself, then its vocabulary. Both land before the panel draws an
     answer, and the panel draws immediately in the meantime so the click feels
     instant. */
  if(!chatOpen){
    wantXiona().then(()=>loadKnowledge()).then(()=>{
      if(!(window.AXIA_STATIC&&(window.AXIA_STATIC.pairs||[]).length))return loadVocabulary();
    }).then(()=>{
      /* The engine may have indexed the pages with no dictionary. Rebuilding it
         is cheaper than teaching a live one a second vocabulary, and it is a
         one-off: this runs the first time the panel opens and never again. */
      if(window.Xiona){xiona=null;xionaEngine();teachXiona()}
    }).catch(()=>{});
  }
  chatOpen=!chatOpen;syncLauncher();let panel=$('#chat-panel');if(!chatOpen){panel?.remove();return}if(panel)return;panel=document.createElement('section');panel.id='chat-panel';panel.className='chat-panel';const chatFa=document.documentElement.lang==='fa';
 panel.innerHTML=`<div class="chat-head"><div><strong>Xiona · ${chatFa?'دستیار همین سایت':'on-site assistant'}</strong><small>${chatFa?'همین سایت را یاد می‌گیرد · خودش پاسخ می‌دهد · بدون سرویس بیرونی':'Learns this site · answers on its own · no outside service'}</small></div><button class="close-button" aria-label="${chatFa?'بستن گفت‌وگو':'Close support'}">${ICON('close')}</button></div><div class="chat-messages" id="chat-messages"></div><div class="chat-chips"></div><div class="chat-disclaimer">${chatFa?'Xiona فقط از آنچه این سایت منتشر کرده پاسخ می‌دهد و به سفارش‌ها، پرداخت‌ها یا حساب شما دسترسی ندارد.':'Xiona answers only from what this site publishes. It cannot see orders, payments or your account.'}</div><form class="chat-form" id="chat-form"><input id="chat-input" placeholder="${chatFa?'دربارهٔ محصولات، خدمات یا فرایند کار بپرسید…':'Ask about products, services or the process…'}" maxlength="500" required><button>${chatFa?'بفرست':'Send'}</button></form>`;document.body.append(panel);
  /* The panel is the site telling the visitor what this assistant is. Teach it
     the moment it exists, so "who are you" is answered from the panel text the
     visitor can read - not from a sentence kept in the engine. */
  if(xiona&&xiona.add){const claims=[...panel.querySelectorAll('.chat-head strong,.chat-head small,.chat-disclaimer')].map(n=>n.textContent.trim()).filter(Boolean);if(claims.length)xiona.add({id:'shell-assistant',title:'Xiona',topic:'assistant',route:'#/contact',text:claims.join('. '),keywords:'assistant bot ai robot who xiona دستیار ربات هوش مصنوعی کی ساخت'})}
  $('.close-button',panel).onclick=toggleChat;$('#chat-form',panel).onsubmit=e=>{e.preventDefault();let input=$('#chat-input');sendChat(input.value);input.value=''};
 /* Open with the conversation this visitor already had, or with a real answer
    rather than a fixed greeting: the engine names what it can actually answer,
    which on an empty catalog is honestly "not much yet". */
 /* xiona.js may still be arriving (it loads on the first click). The greeting
    is composed once it is here; until then the panel shows the honest static
    line, which is what a visitor sees if the script never loads at all. */
 const fa=document.documentElement.lang==='fa';
 loadChatHistory().then(saved=>{
   /* The panel may have been closed again while the account was answering. */
   if(!$('#chat-panel'))return;
   chatHistory=Array.isArray(saved)?saved.slice(-CHAT_MAX):[];
   if(chatHistory.length){
     /* A resumed conversation: replay it and skip the greeting, which would
        otherwise sit between the visitor's own last question and its answer. */
     chatHistory.forEach(turn=>addChat(turn.text, turn.role==='user'?'user':'bot'));
     const divider=document.createElement('div');
     divider.className='chat-resumed';
     divider.textContent=fa?'ادامهٔ گفت‌وگوی پیشین':'Resumed conversation';
     $('#chat-messages')?.prepend(divider);
   }else{
     const fallback=fa?'سلام. من Xiona هستم؛ دستیار همین سایت.':'Hi, I am Xiona, this site\'s assistant.';
     addChat(fallback,'bot');
     /* Swap in the engine's own opening line when it finishes loading: it names
        what this site can actually answer, which the static line cannot know. */
     wantXiona().then(()=>{
       const engine=xionaEngine();
       if(!engine||!$('#chat-panel')||chatHistory.length)return;
       const heading=fa?'سلام':'hello';
       const box=$('#chat-messages');
       const first=box&&box.querySelector('.chat-message');
       if(first&&first.textContent.trim()===fallback)first.textContent=engine.answer(heading).text;
     }).catch(()=>{});
   }
   const box=$('#chat-messages'); if(box)box.scrollTop=box.scrollHeight;
 });
 const chips=$('.chat-chips',panel);
 [fa?'محصولات را معرفی کن':'What products do you offer?',fa?'فرایند سفارش چطور است؟':'How do I start a project?',fa?'AURION چیست؟':'What is AURION?'].forEach(label=>{const b=document.createElement('button');b.className='chat-chip';b.textContent=label;b.onclick=()=>sendChat(label);chips.append(b)});
 teachXiona();
}
function addChat(text,who='bot',thinking=false){let box=$('#chat-messages');if(!box)return null;let node=document.createElement('div');node.className='chat-msg '+(who==='user'?'user':'')+(thinking?' chat-thinking':'');node.textContent=text;box.append(node);box.scrollTop=box.scrollHeight;return node}
/* --------------------------------------------------------------- history

   The conversation outlives the panel, the page and the tab.

   Signed in, it is kept on the account and comes back on any device: the
   session cookie is what identifies it, so a returning visitor resumes where
   they left off. Signed out, there is no identity to hang it on, so it lives
   in sessionStorage instead - which the browser clears when the tab (and
   therefore the browser session) is closed, and keeps across a reload, a
   back-button and a route change. localStorage would have kept it forever for
   someone who never signed in, on a shared machine, which is the wrong default.

   The store is a small wrapper because the two backends answer differently:
   sessionStorage is synchronous, the account API is not. Both fail quietly -
   a browser with storage disabled, or a static build with no API, still gets a
   working chat for the length of the visit. */
const CHAT_KEY='axia-chat-v1', CHAT_MAX=60;
let chatHistory=[], chatSavedAt=0, chatStoreMode='guest';

function chatStorage(){
  try{ return window.sessionStorage }catch(e){ return null }
}
/* The signed-in copy is the account's; the guest copy is the tab's. Reading
   prefers the account so a signed-in visitor never sees a stranger's tab
   history, and writing mirrors into the tab so a reload mid-session is instant
   even before the API answers. */
function loadChatHistory(){
  const raw=(()=>{ try{ return chatStorage()?.getItem(CHAT_KEY) }catch(e){ return null } })();
  let local=null;
  if(raw){ try{ const parsed=JSON.parse(raw); if(Array.isArray(parsed)) local=parsed }catch(e){} }
  if(me){
    chatStoreMode='account';
    /* The account is authoritative. The tab copy is NOT used as a head start
       here: on a shared machine it could belong to the previous person to sign
       in, and showing one visitor another's conversation is worse than a flash
       of empty panel. It is kept only as an offline fallback. */
    return api('/api/agent/history').then(d=>Array.isArray(d?.history)?d.history:(local||[]))
      .catch(()=>local||[]);
  }
  chatStoreMode='guest';
  return Promise.resolve(local||[]);
}
function saveChatHistory(){
  const turns=chatHistory.slice(-CHAT_MAX);
  chatHistory=turns;
  chatSavedAt=Date.now();
  try{ chatStorage()?.setItem(CHAT_KEY, JSON.stringify(turns)) }catch(e){}
  if(me){ api('/api/agent/history',{method:'POST',body:JSON.stringify({history:turns})}).catch(()=>{}) }
}
function clearChatHistory(){
  chatHistory=[];
  try{ chatStorage()?.removeItem(CHAT_KEY) }catch(e){}
  if(me)api('/api/agent/history',{method:'DELETE'}).catch(()=>{});
}
/* A citation is the one bit of markup the answer carries: a link to the page it
   came from, so a claim can be checked instead of trusted. */
function addCitations(list){
  const box=$('#chat-messages'); if(!box||!list||!list.length)return;
  const seen={}; const links=[];
  list.forEach(c=>{ if(!c.route||seen[c.route])return; seen[c.route]=true; links.push(c) });
  if(!links.length)return;
  const row=document.createElement('div'); row.className='chat-cites';
  const fa=document.documentElement.lang==='fa';
  const label=document.createElement('span'); label.textContent=(fa?'منبع: ':'Source: '); row.append(label);
  links.slice(0,3).forEach(c=>{
    const a=document.createElement('a'); a.href=c.route; a.textContent=c.title;
    a.onclick=()=>{ if(chatOpen)toggleChat() };
    row.append(a);
  });
  box.append(row); box.scrollTop=box.scrollHeight;
}
/* Ask the agent. The browser engine is asked first: it is instant, works with
   no network, and is the same knowledge the server has. /api/agent is used when
   a model is configured server-side, because a model can phrase an answer
   better than retrieval can — but it never replaces the local answer, and a
   failure falls back to it. */
async function sendChat(text){
 text=String(text||'').trim(); if(!text)return;
 addChat(text,'user'); chatHistory.push({role:'user',text});
 const thinking=addChat('…','bot',true);
 /* A message can arrive before xiona.js has finished loading, if the visitor
    types faster than the script. Wait for it once: the engine is the fallback
    answer, and it should be ready by the time the server has replied anyway. */
 await Promise.all([wantXiona().catch(()=>{}),loadKnowledge().catch(()=>{})]);
 const engine=xionaEngine();
 const answer=engine?engine.answer(text):null;
 let reply=null, usedModel=false, serverAnswered=false;
 /* The server is asked first now, and always. It is the only side that can
    reach a language model, and a model is the only thing here that can answer
    a question the site never wrote down or reply in the language the visitor
    actually used. The local engine stays as the fallback: on the static build
    there is no server, and on the server build a provider outage must not turn
    into a refusal. */
 try{
   const res=await fetch('/api/agent',{method:'POST',headers:{'Content-Type':'application/json'},
     credentials:'same-origin',body:JSON.stringify({question:text,history:chatHistory.slice(-6)})});
   if(res.ok){
     const data=await res.json();
     /* The server's answer is used whether a model produced it or the server's
        own index did. Accepting only provider==='model' threw away the better
        answer: the server indexes products, articles, every page, the FAQ and
        the dictionary, while the browser engine may have none of it. With no
        key configured the server still answered correctly and the browser
        still showed its own empty index's refusal. */
     if(data&&data.answer){reply=data.answer;usedModel=data.provider==='model';serverAnswered=true}
   }
 }catch(e){ /* static build or offline: the local answer stands */ }
 if(!reply)reply=answer&&answer.source==='knowledge'?answer.text:null;
 if(!reply)reply=answer?answer.text:(document.documentElement.lang==='fa'
   ?'همین حالا نتوانستم به دانش خودم دست پیدا کنم؛ لطفاً دوباره بپرسید.'
   :'I could not reach my knowledge just now.');
 thinking.remove();
 addChat(reply,'bot');
 if(!serverAnswered&&answer&&answer.citations)addCitations(answer.citations);
 chatHistory.push({role:'bot',text:reply});
 saveChatHistory()}
// Responsive mobile navigation.
/* The phone menu. It drew its own link list - six English anchors, hardcoded
   here - while the header drew its own from the dictionary and the blog drew a
   third in Python. The first two disagreed in Persian, and the third was not
   translated at all. The list now comes from the same description the header
   uses, in the page's language, so there is one answer to "what is in the
   navigation".
   It also only runs where there is a menu button: the blog mounts the same
   header, so it gets this too, and the guard keeps a page without one from
   throwing before anything is drawn. */

const mobileMenuButton=$('.mobile-menu');
if(mobileMenuButton){
  /* The same list the header draws, from the same place, so the two cannot
     disagree about where a destination lives. The destinations are read from
     the page's own header spec (window.AXIA_NAV, set by headerHTML) rather
     than built here: on the blog a link is "/#/products" - the site root plus
     a hash - and "#/products" as written from here resolved to
     "/blog/#/products", which is not a page. That is why the drawer's links
     did nothing on an article. */
  /* The same label the header draws, from the same table - the menu used to
     special-case AURION back to the Latin word, so the two could disagree
     about what the entry is called. */
  const navText=key=>navLabel(key,document.documentElement.lang==='fa'?'fa':'en')
    ||(window.AXIA_T||(v=>v))(NAV_WORDS[key]||'');
  /* On the storefront there is no header spec to read, so the fallback builds
     the addresses. The blog is a real directory, not a hash route, so it is
     the one entry that must carry the deploy base: a raw "/blog/" 404s on
     GitHub Pages, which is how a freshly published post once appeared to be
     missing. That is what assetUrl is for. */
  const navDestination=key=>(window.AXIA_NAV && window.AXIA_NAV[key])
    || '#/'+key;
  mobileMenuButton.setAttribute('aria-expanded','false');
  mobileMenuButton.onclick=()=>{
    if($('.mobile-nav'))return;
    let nav=document.createElement('nav');
    nav.className='mobile-nav';
    nav.setAttribute('aria-label',(window.AXIA_T||(v=>v))('Main navigation'));
    /* A destination the administrator has switched off is not drawn here
       either. The drawer used to list every route and let applyChrome hide the
       ones it knew about by href - and it did not know about these, because the
       drawer's hrefs are built rather than written. The result was a phone menu
       offering Services on a site that has no Services page. The flags are the
       same ones the header uses, read the same way. */
    const menuItems=NAV_ORDER_MENU.filter(key=>visible(NAV_FLAGS['/'+key]||'')!==false);
    /* What each destination is, in one word, for the icon beside its name.
       A menu of four bare words at 26px is a wall; the glyph gives the eye
       something to land on first, which is what makes a phone menu readable
       without reading it. Keys are the same route keys the list is built
       from, so a destination without an entry still renders, just without a
       glyph. */
    /* `aurion` and `contact` stay in the table even though the shared list no
       longer contains them: the table is keyed by route, and a route that comes
       back gets its glyph back without anyone having to remember this line. */
    const MENU_ICONS={products:'package',services:'spark',blog:'edit',aurion:'chart',about:'info',contact:'mail'};
    const T=window.AXIA_T||(v=>v);
    nav.innerHTML=
      `<div class="mobile-nav-head">`+
        `<span class="mobile-nav-title">${esc(T('Menu'))}</span>`+
        `<button class="close-button close-mobile" aria-label="${esc(T('Close menu'))}">${ICON('close')}</button>`+
      `</div>`+
      `<div class="mobile-nav-list">`+
        menuItems.map(key=>`<a href="${navDestination(key)}">`+
          `<span class="mobile-nav-icon">${ICON(MENU_ICONS[key]||'arrow')}</span>`+
          `<span class="mobile-nav-label">${esc(navText(key))}</span>`+
          `<span class="mobile-nav-caret">${ICON('chevron','dir-icon')}</span>`+
        `</a>`).join('')+
      `</div>`;
    document.body.append(nav);
    /* The wash behind the panel is its own element, not a pseudo-element on the
       nav. A ::before would be a child of the panel's stacking context, which
       paints the scrim OVER the panel's own background - that is what turned
       the light-mode menu grey while leaving dark mode looking fine. A sibling
       behind the nav cannot do that. */
    if(!$('.mobile-scrim')){
      const scrim=document.createElement('div');
      scrim.className='mobile-scrim';
      scrim.setAttribute('aria-hidden','true');
      document.body.insertBefore(scrim,nav);
    }
    mobileMenuButton.setAttribute('aria-expanded','true');
    /* The page behind the menu must not scroll under a thumb that is trying to
       scroll the menu. The blog's old drawer did this; the storefront's did
       not, so the behaviour is now one thing instead of two. */
    document.body.style.overflow='hidden';
    const duration=matchMedia('(prefers-reduced-motion: reduce)').matches?0:440;
    let closing=false;
    /* `refocus` is false when the menu closes because the window got wide:
       the button it would focus is hidden at that width, and pulling focus to
       something invisible is worse than leaving it where the visitor put it. */
    const closeMenu=(refocus=true)=>{
      if(closing)return;
      closing=true;nav.classList.remove('is-open');
      document.body.style.overflow='';
      mobileMenuButton.setAttribute('aria-expanded','false');
      // These belong to this one opening; leaving them on window would stack
      // a new pair on every press.
      window.removeEventListener('resize',wideClose);
      window.removeEventListener('orientationchange',wideClose);
      document.removeEventListener('pointerdown',outsidePress,true);
      window.setTimeout(()=>{
        nav.remove();
        const scrim=$('.mobile-scrim');
        if(scrim)scrim.remove();
        if(refocus)mobileMenuButton.focus();
      },duration)
    };
    $('.close-mobile',nav).onclick=()=>closeMenu();
    $$('a',nav).forEach(a=>a.onclick=()=>closeMenu());
    nav.addEventListener('keydown',e=>{if(e.key==='Escape')closeMenu()});
    /* A tap outside closes it. The menu used to cover the whole screen, so
       there was no outside to tap - every press landed on the menu. As a
       floating panel there is a lot of page showing around it, and a thumb
       that reaches for the page and hits a dead scrim learns nothing. The
       scrim is `pointer-events:none`, so a press "outside" can never be
       swallowed by it; the test is simply "the press was not inside the
       nav". */
    document.addEventListener('pointerdown',outsidePress,true);
    function outsidePress(e){
      if(!nav.isConnected)return document.removeEventListener('pointerdown',outsidePress,true);
      if(nav.contains(e.target))return;
      closeMenu(false);
    }
    /* The drawer is only a drawer below 820px; above that the CSS hides it and
       the header shows the links instead. Rotating a phone into landscape - or
       a tablet into its desktop width - used to leave the menu in the DOM with
       <body> still locked: the page could not scroll, and pressing the menu
       button again hit the guard above and did nothing, so the menu was gone
       for good until a reload. The menu is closed when the window becomes
       wide, and the lock is released with it. */
    const wideClose=()=>{if(window.innerWidth>820)closeMenu(false)};
    window.addEventListener('resize',wideClose,{passive:true});
    window.addEventListener('orientationchange',wideClose,{passive:true});
    wideClose();
    requestAnimationFrame(()=>{nav.classList.add('is-open');requestAnimationFrame(()=>$('a',nav)?.focus())})
  }
}
window.openAuth=openAuth;

/* Every card and every in-page button tilts; the header controls do not.

   Doing this by hand would mean editing fifty template strings and remembering
   the rule on every new one — the kind of thing that rots the first time
   somebody adds a card. It runs instead at the end of each render: one selector
   list, one pass, and the header is excluded explicitly because a nav bar that
   tips under the pointer is a toy, not a flourish.

   data-no-tilt is the escape hatch, and the two big illustrations opt out
   through it below because their tilt is already custom. */
const TILT_SELECTORS = [
  '.category-card', '.product-card', '.package', '.stat-card', '.dash-panel',
  '.cta-band', '.contact-card', '.feature-panel', '.workflow-card',
  '.detail-visual', '.brand-pick', '.plan-table-wrap', '.faq',
  '.button:not(.button-small)', '.contact-product',
  /* The blog's cards are the same object as a product card, so they get the
     same treatment; before this the blog had the glass but none of the
     pointer response, which is most of why it felt like a different site.

     `.blog-article` used to be in this list and should never have been. The
     height ceiling in initPointerEffects() kept it from actually tilting, so
     nobody saw it move - but it marked the whole document as a tiltable
     surface, which is the wrong intent for a page of prose. The cards keep
     the effect; the column of text does not. */
  '.blog-card',
];
function applyTiltClasses(root){
  if(!root)return;
  const header=root.querySelector('.topbar');
  root.querySelectorAll(TILT_SELECTORS.join(',')).forEach(el=>{
    if(header&&header.contains(el))return;   // header controls keep their own size
    if(el.closest('.topbar'))return;
    if(el.hasAttribute('data-no-tilt'))return;
    el.classList.add('tilt-hover');
    // The light that follows the pointer is for panels, not for buttons: a
    // radial glare inside a 38px pill looks like a smudge.
    if(!el.matches('.button,.contact-product'))el.classList.add('mouse-light');
  });
}
/* Apply the classes whenever the page content changes.

   render() returns early on half its branches, and several routes build their
   markup later still (the catalog after filters, the account page after its
   fetch), so hanging this off one call site would miss most of the site. A
   MutationObserver on #app costs one callback per render — not per frame — and
   covers every path including the ones added after this was written. */
/* Where the pointer effects attach. On the storefront that is #app, which is
   replaced on every route. On the blog it is <main>, which the server
   rendered once and never replaces - but its cards still deserve the same
   response, so the root is whichever of the two exists. */
function pointerRoot(){ return app || document.querySelector('main.blog-main'); }
function startTiltWatcher(){
  const root=pointerRoot();
  if(!root)return;
  applyTiltClasses(root);
  if(startTiltWatcher.done)return;
  startTiltWatcher.done=true;
  new MutationObserver(()=>applyTiltClasses(pointerRoot()||root)).observe(root,{childList:true,subtree:true});
}
function initPointerEffects(){
 if(matchMedia('(prefers-reduced-motion: reduce)').matches)return;
 /* The blog's cards live under <main>, not #app. Resolving the root here means
    the twelve listeners below do not each need to know which page this is. */
 const surface = pointerRoot();
 if(!surface)return;
 /* Two input models, one element class.

    Mouse: the tilt follows the pointer anywhere inside the element, and
    releases on leave.

    Touch: there is no hover, so a press is what starts it. The tilt tracks the
    finger while it is down and springs back on release. That is the only way
    this effect can exist on a phone, and it is also the right one — a card that
    tilts when you touch it feels like a card; a card that tilts on scroll
    position would be noise.

    Both write the same three custom properties, so there is one drawing path. */
 const fine=matchMedia('(hover:hover) and (pointer:fine)').matches;
 const coarse=matchMedia('(pointer:coarse)').matches;
 // Cards get a bigger angle than buttons: a 16-degree tip on a 100px pill
 // would look broken, on a 340px card it looks deliberate.
 const strength=el=>{
   if(el.hasAttribute('data-no-tilt'))return 0;
   if(el.classList.contains('hero-logo')||el.classList.contains('aurion-logo-hover'))return 28;
   // A pill 38px tall tipping 16 degrees looks broken; 7 is a press, not a
   // tumble. Cards get the full angle.
   if(el.matches('.button,.btn,.icon-button,.contact-product,.brand-pick'))return 7;
   return 16;
 };

 /* How big is too big to tilt.
    A card that is 340px wide tips convincingly; the same rotation applied to a
    full-width CTA band or a tall plan table is not a card being handled, it is
    the page leaning - the whole layout shifts against itself and the effect
    reads as a rendering glitch. The limits are on the element's own box, so
    they hold at every breakpoint and for containers added later.

    620px wide covers a two-up card at 1440px and everything smaller. The
    height limit started at 320px, which was exactly the height of a product
    card *without* a cover - so a blog card with a cover image crossed it and
    silently stopped tilting. The element kept its `tilt-hover` class, its
    handlers kept firing, and `tiltTo` returned early on every move: the effect
    was dead while everything around it looked wired up.

    460px is a card with a cover and three lines of text. Taller than that is
    a full-width panel, which still stays flat - it keeps its hover border and
    shadow, which is the part that reads as feedback. */
 const TILT_MAX_W=620;
 const TILT_MAX_H=460;

 function tiltTo(el,clientX,clientY){
   const r=el.getBoundingClientRect();
   if(!r.width||!r.height)return;
   /* Logos are exempt: they are small, and the tilt is the point of them. */
   const isLogo=el.classList.contains('hero-logo')||el.classList.contains('aurion-logo-hover');
   if(!isLogo&&(r.width>TILT_MAX_W||r.height>TILT_MAX_H)){
     /* Still light the panel, just do not tip it. */
     if(el.classList.contains('mouse-light')){
       el.classList.add('is-lit');
       el.style.setProperty('--light-x',((clientX-r.left)/r.width*100).toFixed(1)+'%');
       el.style.setProperty('--light-y',((clientY-r.top)/r.height*100).toFixed(1)+'%');
     }
     return;
   }
   const k=strength(el);
   const nx=(clientX-r.left)/r.width-.5, ny=(clientY-r.top)/r.height-.5;
   el.classList.add('is-tilting');
   el.style.setProperty('--tilt-x',(nx*k).toFixed(2)+'deg');
   el.style.setProperty('--tilt-y',(-ny*k*0.8).toFixed(2)+'deg');
   if(el.classList.contains('mouse-light')){
     el.classList.add('is-lit');
     el.style.setProperty('--light-x',((clientX-r.left)/r.width*100).toFixed(1)+'%');
     el.style.setProperty('--light-y',((clientY-r.top)/r.height*100).toFixed(1)+'%');
   }
 }
 function reset(el){
   el.style.setProperty('--tilt-x','0deg');
   el.style.setProperty('--tilt-y','0deg');
   el.classList.remove('is-tilting','is-lit');
 }

 if(fine){
   surface.addEventListener('pointerover',e=>{
     if(e.pointerType==='touch')return;
     const el=e.target.closest('.tilt-hover');
     if(!el||!surface.contains(el))return;
     let frame=0,pending=null;
     if(!el.dataset.tiltBound){
       el.dataset.tiltBound='1';
       el.addEventListener('pointermove',ev=>{
         if(ev.pointerType==='touch')return;
         pending=ev;
         if(frame)return;
         frame=requestAnimationFrame(()=>{frame=0;if(pending)tiltTo(el,pending.clientX,pending.clientY)});
       },{passive:true});
       el.addEventListener('pointerleave',()=>reset(el),{passive:true});
       el.addEventListener('pointercancel',()=>reset(el),{passive:true});
     }
   },{passive:true});
 }

 if(coarse){
   // Capture phase, because a press on a link must still tilt before the link
   // navigates away, and a press on a card must not be swallowed by its child.
   let active=null;
   const start=e=>{
     const el=e.target.closest('.tilt-hover');
     if(!el||!surface.contains(el))return;
     active=el;
     tiltTo(el,e.clientX,e.clientY);
   };
   const move=e=>{
     if(!active)return;
     // Only while the finger is still down; a scroll gesture releases it.
     if(e.buttons===0&&e.pointerType==='touch')return;
     tiltTo(active,e.clientX,e.clientY);
   };
   const end=()=>{if(active){reset(active);active=null}};
   surface.addEventListener('pointerdown',start,{passive:true});
   surface.addEventListener('pointermove',move,{passive:true});
   surface.addEventListener('pointerup',end,{passive:true});
   surface.addEventListener('pointercancel',end,{passive:true});
   // `scroll` does not bubble, so a listener on #app would never fire. The
   // window captures it from the scrolling element instead. A finger that
   // scrolls the page has stopped pressing the card, so the tilt is released.
   window.addEventListener('scroll',()=>{if(active){reset(active);active=null}},{passive:true,capture:true});
 }
}
/* Both of these are about the storefront's cards and the tilt they carry. The
   blog has no cards, and reaching for them on a page that has none throws
   before the header is ever drawn. */
/* Both of these are about the cards on the page and the tilt they carry. The
   storefront has #app, the blog has <main>; whichever is present is the root,
   and a page with neither skips them. */
if(pointerRoot()){initPointerEffects();startTiltWatcher();}
/* The article page's own small behaviours - reading progress, the contents
   rail, copy-link. They resolve their own elements and no-op where there are
   none, so this is safe on the storefront and on the blog index too. */
initArticleExtras();

/* -------------------------------------------------------------------------
   Product brands

   The brand buttons on the Websites tab let a visitor open the catalog the way
   a specific product presents itself: its logo in the header, its colour, its
   name in the title. A brand is offered only when the catalog holds a published
   product for it — the mapping is by slug and by title — so a button never
   leads to an empty page.
   ------------------------------------------------------------------------- */

/* A brand may have no image at all: the shipped brands deliberately carry none
   and an operator uploads their own. Drawing nothing left an empty square, so
   this returns the markup for either the uploaded picture or a monogram built
   from the brand's initial and its accent colour — always something to look at,
   and never a broken-image icon. `kind` is 'logo' or 'mark'. */
function brandGlyph(brand, kind = 'logo') {
  if (!brand) return '';
  const path = kind === 'logo' ? (brand.logo || brand.mark || '') : (brand.mark || brand.logo || '');
  const name = brandName(brand) || brand.name || '';
  if (path) {
    return `<img src="${esc(assetUrl(path))}" alt="${esc(name)}" draggable="false" loading="lazy" decoding="async">`;
  }
  /* The initial is the first letter in the language being read, so a Persian
     visitor sees «آ» for آریا rather than an «A» that belongs to neither. */
  const initial = (name.trim()[0] || '·').toUpperCase();
  return `<span class="brand-glyph" style="--glyph-accent:${esc(brand.accent || '#1f5fa8')}" aria-hidden="true">${esc(initial)}</span>`;
}

function brandCatalog() {
  return Array.isArray(window.AXIA_BRANDS) ? window.AXIA_BRANDS : [];
}

/* The category the site brands belong to. A brand is a website identity — its
   logo, its name in the header, its accent colour — so it starts a website and
   nothing else. Naming the category in one place means the brand strip, the
   brand filter and the per-product brand lookup cannot disagree about it. */
const BRAND_CATEGORY = 'websites';

/* A product belongs to a brand when its slug starts with the brand id or its
   title carries the brand name. Both are checked so an admin can add a product
   either way and still have the button work.

   The category is checked first: without it, a product merely *named* after a
   brand — an application called "Mino Mobile" — appeared as that brand's work
   and the brand strip offered a door into the applications tab that the brand
   has nothing in. */
function brandMatches(brand, product, productSlug) {
  if (product && product.category && String(product.category) !== BRAND_CATEGORY) return false;
  const slug = String(productSlug || product?.slug || '').toLowerCase();
  const title = String(product?.title || '').toLowerCase();
  return slug === brand.id || slug.startsWith(brand.id + '-') ||
         new RegExp('(^|[^a-z])' + brand.id + '([^a-z]|$)', 'i').test(title) ||
         title.includes(String(brand.nameFa || ''));
}

// The brand a product belongs to, or null for an ordinary AXIASOFT product.
function brandForProduct(product) {
  if (!product) return null;
  return brandCatalog().find((b) => brandMatches(b, product)) || null;
}

// Brands that currently have something to show.
function availableBrands() {
  const list = brandCatalog();
  return list.filter((b) => products.some((p) => brandMatches(b, p)));
}

function currentBrand() {
  if (activeBrand) return activeBrand;
  const saved = localStorage.getItem(BRAND_STORAGE);
  if (!saved) return null;
  const found = brandCatalog().find((b) => b.id === saved);
  return found && availableBrands().some((b) => b.id === found.id) ? found : null;
}

function brandName(brand) {
  if (!brand) return 'AXIASOFT';
  return document.documentElement.lang === 'fa' ? (brand.nameFa || brand.name) : brand.name;
}

/* Applying a brand is deliberately limited to presentation: the logo, the
   accent variables and the document title. Nothing about the product data, the
   order flow or the account changes. */
/* Asset URLs must keep whatever prefix the site is served under. GitHub Pages
   serves this build from /AxiaPlatform/, so a hard-coded "/brand/x.png" 404s
   there — which is exactly what happened to the header logo. */
function assetUrl(path) {
  const raw = String(path || '');
  const base = (window.AXIA_STATIC && window.AXIA_STATIC.base)
    || document.currentScript?.dataset?.base
    || '';
  // A path the build already prefixed with the deploy base — a product cover
  // written by tools/build_static.py, for instance — must be returned as it is.
  // Prefixing it again produced /AxiaPlatform/AxiaPlatform/brand/… and the
  // image 404ed. Checking the base rather than the leading '/' also keeps a
  // genuinely root-relative '/brand/x.png' working, because that is exactly
  // what the base-prefixed form looks like once the base is '/' or '/sub/'.
  if (base && raw.startsWith(base.replace(/\/$/, '') + '/')) return raw;
  const clean = raw.replace(/^\//, '');
  if (base) return base.replace(/\/$/, '') + '/' + clean;
  // Fall back to the deployed sub-path, derived from this page's own address.
  // The language directories sit beside the blog: /en/blog/ is the English
  // blog, and the storefront it belongs to is the site root, not /en/ - a
  // folder that holds nothing but blog/. Trimming to /blog/ left the /en/ in
  // front of it, so the account page resolved to /en/#/account, a directory
  // listing. The prefix is stripped together with the blog it wraps.
  const here = location.pathname;
  for (const marker of ['/admin/', '/blog/']) {
    if (!here.includes(marker)) continue;
    let home = here.slice(0, here.indexOf(marker) + 1);
    // /en/ is the English *blog*; its storefront is still the site root, so
    // the language directory is stripped along with the blog it holds. A site
    // that also publishes /en/ as a storefront reaches this only from a page
    // outside both directories, below.
    if (home === '/en/') home = '/';
    return home + clean;
  }
  return '/' + clean;
}

function applyBrand() {
  const brand = currentBrand();
  const root = document.documentElement;
  if (!brand) {
    root.removeAttribute('data-brand');
    root.style.removeProperty('--brand-accent');
    root.style.removeProperty('--brand-accent-soft');
    const mark = $('#brand-mark img');
    if (mark) mark.src = assetUrl('brand/axiasoft-original.webp');
    const word = $('#brand-wordmark');
    if (word) word.hidden = false;
    const name = $('#brand-name');
    if (name) { name.hidden = true; name.textContent = ''; }
    const label = $('.brand-eyebrow');
    if (label) label.textContent = 'AXIASOFT';
    setSiteTitle();
    return;
  }
  root.setAttribute('data-brand', brand.id);
  root.style.setProperty('--brand-accent', brand.accent);
  root.style.setProperty('--brand-accent-soft', brand.accentSoft);
  const mark = $('#brand-mark img');
  if (mark && !mark.src.endsWith(brand.mark)) mark.src = assetUrl(brand.mark);
  // The brand marks are bare symbols (no lettering), so the AXIASOFT wordmark
  // is swapped for the brand's own name rather than simply hidden — hiding it
  // left a header with a bird and no company name at all.
  const word = $('#brand-wordmark');
  if (word) word.hidden = true;
  const name = $('#brand-name');
  if (name) { name.hidden = false; name.textContent = brandName(brand); }
  const label = $('.brand-eyebrow');
  if (label) label.textContent = brandName(brand);
  /* Still the site's name, not the brand's: choosing a brand restyles the
     page and swaps the header lockup, but the visitor is on AXIASOFT, and a
     tab that renamed itself on a click would make it look like they had
     navigated somewhere else. */
  setSiteTitle();
}

function setBrand(id) {
  const brand = brandCatalog().find((b) => b.id === id);
  if (!brand) return;
  if (localStorage.getItem(BRAND_STORAGE) === id) {
    // Pressing the active brand again returns to the AXIASOFT catalog.
    clearBrand();
    return;
  }
  localStorage.setItem(BRAND_STORAGE, id);
  activeBrand = null;
  applyBrand();
  showBrand();
}

function clearBrand() {
  localStorage.removeItem(BRAND_STORAGE);
  activeBrand = null;
  applyBrand();
  showBrand();
}

/* Choosing a brand should show that brand's catalog immediately. Setting the
   hash alone does not re-render when the visitor is already on /products, so
   the catalog is drawn here and the hash is corrected afterwards. */
function showBrand() {
  location.hash = '#/products';
  app.innerHTML = catalog();
  bindFilters();
  applyChrome();
}

/* The tab buttons are re-bound after any render that replaces the catalog, and
   choosing a brand does exactly that. */
/* ------------------------------------------------------------- preview ---- */
/* A product's preview used to cost the visitor the site: the button opened the
   GitHub repository in a new tab, and the built-in concept demo was a card at
   the bottom of the detail page. The preview belongs *in* the site now — a
   fullscreen layer the visitor can browse without leaving AXIASOFT.

   The layer is one fixed element with three stacked parts: a slim toolbar that
   carries the product name, an "open on GitHub" escape hatch and the close
   button; the frame itself; and a loading veil that lifts when the frame
   reports it has loaded. The frame is an <iframe> with sandbox="allow-scripts
   allow-same-origin allow-popups" — enough for a real site to run, not enough
   for it to reach back into this page's storage or navigate the top window. */
let previewSlug = null;

function previewProduct(slug) {
  return products.find((p) => p.slug === slug) || null;
}

/* Where a product's preview actually points. A valid https link is the real
   thing; without one the product gets the built-in concept page, which is a
   document this build writes to data/preview/<slug>.html. Both are loaded into
   the same frame, so the visitor's experience is identical either way. */
function previewSrc(p) {
  const live = safePreview(p.github_url);
  if (live) return live;
  const path = 'data/preview/' + encodeURIComponent(p.slug) + '.html';
  return assetUrl(path);
}

function openPreview(slug, pushHash) {
  const p = previewProduct(slug);
  if (!p) {
    toast('That product preview is not available.');
    return;
  }
  closePreview(false);
  previewSlug = slug;
  const fa = document.documentElement.lang === 'fa';
  const src = previewSrc(p);
  const live = safePreview(p.github_url);
  const layer = document.createElement('section');
  layer.className = 'preview-layer';
  layer.id = 'preview-layer';
  layer.setAttribute('role', 'dialog');
  layer.setAttribute('aria-modal', 'true');
  layer.setAttribute('aria-label', (fa ? 'پیش‌نمایش ' : 'Preview of ') + p.title);
  layer.innerHTML = `
    <header class="preview-bar">
      <div class="preview-bar-title"><span class="preview-bar-dot"></span><strong>${esc(p.title)}</strong><span class="preview-bar-slug">${esc(p.slug)}</span></div>
      <div class="preview-bar-actions">
        ${live ? `<a class="preview-btn" href="${esc(live)}" target="_blank" rel="noopener noreferrer">${fa ? 'بازکردن در زبانهٔ تازه' : 'Open in a new tab'}${ICON('arrow','dir-icon')}</a>` : ''}
        <a class="preview-btn" href="#/products/${esc(p.slug)}" data-preview-details>${fa ? 'جزئیات محصول' : 'Product details'}</a>
        <button class="preview-btn preview-close" data-preview-close aria-label="${fa ? 'بستن پیش‌نمایش' : 'Close preview'}">${ICON('close')}</button>
      </div>
    </header>
    <div class="preview-stage">
      <div class="preview-loading" data-preview-loading><span class="preview-spinner"></span><span>${fa ? 'در حال بارگذاری پیش‌نمایش…' : 'Loading the preview…'}</span></div>
      <iframe class="preview-frame-live" data-preview-frame src="${esc(src)}" title="${esc(p.title)}"
        loading="eager" referrerpolicy="no-referrer"
        sandbox="allow-scripts allow-same-origin allow-popups allow-forms allow-popups-to-escape-sandbox"></iframe>
    </div>`;
  document.body.append(layer);
  document.body.classList.add('preview-open');
  const frame = $('[data-preview-frame]', layer);
  const veil = $('[data-preview-loading]', layer);
  const reveal = () => { if (veil) veil.remove(); layer.classList.add('is-ready'); };
  if (frame) {
    frame.addEventListener('load', reveal, { once: true });
    /* A site that sends X-Frame-Options: DENY renders as an empty browser error
       page and fires no useful event, and the failure is invisible from here —
       the frame is cross-origin, so its contentDocument stays unreadable. The
       only honest move is to say so on the timer: lift the veil, but leave a
       note naming the escape hatch that has been in the toolbar all along. */
    setTimeout(() => {
      if (!layer.classList.contains('is-ready')) {
        reveal();
        if (live) {
          const note = document.createElement('p');
          note.className = 'preview-blocked';
          note.innerHTML = (fa ? 'این سایت اجازهٔ نمایش درون‌برنامه‌ای نمی‌دهد. ' : 'This site does not allow being shown inside another page. ')
            + `<a href="${esc(live)}" target="_blank" rel="noopener noreferrer">${fa ? 'در زبانهٔ تازه باز کنید' : 'Open it in a new tab'}${ICON('arrow','dir-icon')}</a>`;
          layer.append(note);
        }
      }
    }, 6000);
  }
  layer.addEventListener('click', (event) => {
    if (event.target.closest('[data-preview-close]') || event.target.closest('[data-preview-details]')) {
      closePreview();
    }
  });
  document.addEventListener('keydown', previewKeys);
  if (pushHash !== false && location.hash !== '#/preview/' + slug) location.hash = '#/preview/' + slug;
  $('[data-preview-close]', layer)?.focus();
}

function closePreview(dropHash = true) {
  const layer = $('#preview-layer');
  if (layer) layer.remove();
  document.body.classList.remove('preview-open');
  document.removeEventListener('keydown', previewKeys);
  previewSlug = null;
  if (dropHash && location.hash.startsWith('#/preview/')) {
    /* Back to the catalog rather than stripping the hash. Stripping it left the
       page empty: no hash means the home route, but the viewer was opened over
       the catalog, so the visitor lost their place. replaceState is used so the
       history keeps one stop instead of gaining one that points at a closed
       layer. */
    history.replaceState(null, '', '#/products');
    render();
    applyChrome();
  }
}

/* Escape closes, and focus is kept inside the layer while it is open — the
   storefront behind it is visually covered and should not take a Tab. */
function previewKeys(event) {
  const layer = $('#preview-layer');
  if (!layer) return;
  if (event.key === 'Escape') { event.preventDefault(); closePreview(); return; }
  if (event.key !== 'Tab') return;
  const focusable = $$('a[href],button:not([disabled]),iframe,[tabindex]:not([tabindex="-1"])', layer);
  if (!focusable.length) return;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
  else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
}

/* The category drawer.

   A drawer rather than a dropdown menu because the list can be long: the
   operator defines the categories in the console, so a site with eight of them
   would make a menu taller than the viewport. The drawer scrolls, it is a real
   dialog for assistive technology, and it takes the same category ids the tab
   row used to - the filter, the URL and the grid are unchanged.

   Everything is built from `site.categories`, which is the operator's list, so
   a category added or renamed in the console appears here without a code
   change - and one with nothing published behind it is left out rather than
   offering a door onto an empty grid. */
function catalogDrawer(items, active){
  const rows=items.map(it=>{
    const on=it.id===active?' is-active':'';
    const now=it.id===active?' aria-current="true"':'';
    return `<button type="button" class="drawer-item${on}" role="option" aria-selected="${it.id===active?'true':'false'}" data-filter="${esc(it.id)}"${now}>
      <span class="drawer-item-name">${esc(it.label)}</span>
      ${it.note ? `<span class="drawer-item-note">${esc(it.note)}</span>` : `<span class="drawer-item-count">${it.count}</span>`}
    </button>`;
  }).join('');
  /* A list box, not a dialog.

     This is the same surface the tab row used to be - a way to pick one
     category - so it behaves like a menu: it opens next to its button on a
     desktop and above the bottom edge on a phone, it does not dim the page, it
     does not stop the page scrolling, and a tap anywhere outside closes it.
     It used to be marked up as a modal dialog, which it never was: the page
     behind it stayed visible and clickable, and the scrim only darkened
     something the visitor was still meant to be using. */
  return `<div class="drawer-layer" id="catalog-drawer">
    <div class="drawer" role="listbox" aria-labelledby="drawer-title" tabindex="-1">
      <div class="drawer-head">
        <div><div class="eyebrow">${esc(AXIA_T('Category'))}</div><h2 id="drawer-title">${esc(AXIA_T('Browse by category'))}</h2></div>
        <button type="button" class="close-button" data-drawer-close aria-label="${esc(AXIA_T('Close'))}">${ICON('close')}</button>
      </div>
      <p class="drawer-note">${esc(AXIA_T('Everything in the catalog, grouped the way the console groups it.'))}</p>
      <div class="drawer-list" role="presentation">${rows}</div>
    </div>
  </div>`;
}
/* Where the panel is measured from.

   On a phone the drawer is a sidebar and has no anchor to sit under - it
   covers the screen and slides in from the edge, which is right. On a desktop
   there is a visible button ("Browse by category") with a caret pointing at
   it, and the panel appearing clear across the screen from that caret is the
   thing that reads as a bug. So on a wide screen the panel is placed against
   the button: its inline-start edge lines up with the button's, and it opens
   downward from the button's lower edge.

   The position is written as CSS custom properties in viewport pixels, not as
   a fixed offset: the button sits in a centred container whose width changes
   with the window, and in Persian the whole layout mirrors, so an absolute
   `left: 200px` would be wrong in half the cases. The panel reads these in
   its own rule; below the breakpoint the rule is not applied at all and the
   panel keeps its full-height sidebar geometry. */
const DRAWER_ANCHOR_MIN=821;   // the same breakpoint the header uses
function anchorDrawerToButton(layer, btn){
  /* Below the breakpoint the panel is a bottom sheet and needs no anchor. */
  if(window.innerWidth < DRAWER_ANCHOR_MIN)return;
  /* On a desktop the anchored rule is also what makes the layer visible
     (`display:block`), so bailing out when the button is missing left the
     panel undisplayed - "there is no drawer at all". A button that cannot be
     measured now falls back to a centred panel near the top of the window
     rather than to nothing. */
  if(!btn){
    const style=layer.style;
    style.setProperty('--drawer-anchor-top','96px');
    style.setProperty('--drawer-anchor-start','50%');
    style.setProperty('--drawer-anchor-width','320px');
    layer.dataset.anchored='';
    layer.dataset.floating='';
    return;
  }
  const r=btn.getBoundingClientRect();
  /* A button that has not been laid out yet - zero width and height - would
     give a panel 0px wide. */
  if(!r.width||!r.height){
    const style=layer.style;
    style.setProperty('--drawer-anchor-top','96px');
    style.setProperty('--drawer-anchor-start','50%');
    style.setProperty('--drawer-anchor-width','320px');
    layer.dataset.anchored='';
    layer.dataset.floating='';
    return;
  }
  /* `inset-inline-start` in the stylesheet is measured from whichever edge the
     page starts on, so the number has to be too. In Persian the page starts on
     the right, and the button's distance from that edge is its `right` inset
     from the window, not its `left`. Using `left` for both would put the panel
     on the wrong side of the button in exactly half the site. */
  const rtl=document.documentElement.dir==='rtl';
  const start=rtl ? (window.innerWidth-r.right) : r.left;
  const style=layer.style;
  style.setProperty('--drawer-anchor-top',`${Math.round(r.bottom+8)}px`);
  style.setProperty('--drawer-anchor-start',`${Math.round(start)}px`);
  style.setProperty('--drawer-anchor-width',`${Math.round(r.width)}px`);
  layer.dataset.anchored='';
}
/* ------------------------------------------------------------ article extras
   Three small behaviours the rebuilt article page expects. None of them is
   required for the page to read: without this file the article is still a
   complete document with a working contents list (the anchors are real links)
   and a working share link (they are real URLs). These add the live parts.

   1. the reading progress hairline
   2. the contents rail marking where the reader is
   3. "copy link", which cannot be a plain anchor

   All three are inert on a page that has none of the elements, so this runs on
   every route without a guard. */
function initArticleExtras(){
  const prose=document.querySelector('.blog-prose');
  if(!prose)return;

  /* --- progress ------------------------------------------------------- */
  const bar=document.querySelector('.blog-progress span');
  if(bar){
    let queued=false;
    const paint=()=>{
      queued=false;
      const box=prose.getBoundingClientRect();
      const start=window.scrollY+box.top;
      const span=Math.max(1,box.height-window.innerHeight*0.5);
      const done=Math.min(1,Math.max(0,(window.scrollY-start+window.innerHeight*0.3)/span));
      bar.style.width=(done*100).toFixed(1)+'%';
    };
    const onScroll=()=>{if(!queued){queued=true;requestAnimationFrame(paint)}};
    window.addEventListener('scroll',onScroll,{passive:true});
    window.addEventListener('resize',onScroll,{passive:true});
    paint();
  }

  /* --- contents ------------------------------------------------------- */
  const links=[...document.querySelectorAll('.blog-toc a')];
  if(links.length){
    const byId=new Map(links.map(a=>[a.getAttribute('href').slice(1),a]));
    const marks=[...byId.keys()].map(id=>document.getElementById(id)).filter(Boolean);
    let current=null;
    const sync=()=>{
      /* The heading in play is the last one whose top has passed the reading
         line - a fifth of the way down the viewport, which is where the eye
         actually sits. */
      const line=window.innerHeight*0.2;
      let active=null;
      for(const mark of marks){
        if(mark.getBoundingClientRect().top<=line)active=mark.id;
      }
      if(active===current)return;
      current=active;
      links.forEach(a=>a.classList.toggle('is-current',a.getAttribute('href')==='#'+active));
    };
    window.addEventListener('scroll',sync,{passive:true});
    sync();
  }

  /* --- copy link ------------------------------------------------------ */
  const copy=document.querySelector('.blog-copy-link');
  if(copy){
    copy.addEventListener('click',async()=>{
      const url=copy.dataset.copy||location.href;
      const done=copy.dataset.done||'Copied';
      try{
        if(navigator.clipboard&&navigator.clipboard.writeText){
          await navigator.clipboard.writeText(url);
        }else{
          /* The clipboard API needs a secure context. On plain http the old
             selection trick still works, and a share button that silently
             does nothing is worse than one that uses a deprecated API. */
          const field=document.createElement('textarea');
          field.value=url;field.setAttribute('readonly','');
          field.style.cssText='position:fixed;top:-1000px;opacity:0';
          document.body.append(field);field.select();
          document.execCommand('copy');field.remove();
        }
        const before=copy.textContent;
        copy.textContent=done;
        copy.classList.add('is-done');
        setTimeout(()=>{copy.textContent=before;copy.classList.remove('is-done')},1800);
      }catch(err){/* a blocked clipboard is not an error worth a dialog */}
    });
  }
}

/* ---------------------------------------------------------- dragging a sheet
   The phone drawer is a sheet on the bottom edge with a grab handle drawn on
   it, and the handle was a promise the panel did not keep: it said "drag me"
   and nothing happened. A sheet you cannot push back down is worse than one
   with no handle, because the handle is itself an instruction.

   The drag is deliberately narrow in scope:

     * it only exists below the anchor breakpoint, i.e. only where the panel is
       a sheet. On a desktop the panel hangs under its button and has no edge
       to be pushed off, so a vertical drag there means nothing;
     * it only starts on the handle or the header. The list below is a scroll
       region, and a drag that begins in a scroll region has to be a scroll -
       taking it for a dismissal would make the list impossible to read on a
       phone with eight categories in it;
     * it tracks the finger one-to-one until release, then commits or snaps
       back against the same threshold the eye expects: a third of the panel,
       or a flick. Distance alone would ignore a short fast throw; velocity
       alone would ignore a slow deliberate push.

   Nothing here is modal. The page stays live behind the sheet, and letting go
   without passing the threshold leaves the drawer exactly as it was.
*/
const DRAWER_DRAG_COMMIT=0.32;    // share of the panel's height
const DRAWER_DRAG_FLICK=0.55;     // px per ms - a quick throw, not a nudge
function bindDrawerDrag(layer, panel, close){
  const head=panel.querySelector('.drawer-head');
  let dragging=false, startY=0, lastY=0, lastT=0, offset=0, velocity=0;
  /* A press that began on a control is a press, not a drag: the close button
     sits inside the header and must stay a tap target. */
  const onControl=el=>!!(el && el.closest && el.closest('button,a,input,textarea,select'));

  function begin(e){
    if(window.innerWidth>=DRAWER_ANCHOR_MIN)return;   // not a sheet here
    if(e.button!==undefined && e.button!==0)return;   // primary pointer only
    /* The handle is a pseudo-element, so a press on it reports the panel as
       the target - that is why `target===panel` is part of the test and not
       just the header. */
    const inHandle=e.target===panel;
    const inHead=head && head.contains(e.target);
    if(!inHandle && !inHead)return;
    if(onControl(e.target))return;
    dragging=true; startY=e.clientY; lastY=e.clientY; lastT=performance.now();
    offset=0; velocity=0;
    panel.classList.add('is-dragging');
    /* Capture keeps the move events coming to this panel even when the finger
       outruns it, which is what stops the sheet being left mid-air with the
       pointer already off it. */
    if(panel.setPointerCapture && e.pointerId!==undefined){
      try{panel.setPointerCapture(e.pointerId)}catch(_){}
    }
    e.preventDefault();
  }

  function move(e){
    if(!dragging)return;
    const now=performance.now();
    const delta=e.clientY-lastY;
    const span=Math.max(1, now-lastT);
    velocity=delta/span;                 // px per ms, last sampled
    lastY=e.clientY; lastT=now;
    /* Downward only. The sheet is already against the bottom edge, so an
       upward drag has nowhere to go; clamping keeps the panel from detaching
       into the page and exposing a gap under it. */
    offset=Math.max(0, e.clientY-startY);
    panel.style.transform=`translateY(${offset}px)`;
  }

  function end(e){
    if(!dragging)return;
    dragging=false;
    panel.classList.remove('is-dragging');
    if(panel.releasePointerCapture && e && e.pointerId!==undefined){
      try{panel.releasePointerCapture(e.pointerId)}catch(_){}
    }
    const height=panel.getBoundingClientRect().height || 1;
    const farEnough=offset > height*DRAWER_DRAG_COMMIT;
    const flicked=velocity > DRAWER_DRAG_FLICK && offset > 12;
    if(farEnough || flicked){
      /* Do not clear the inline transform here. `close` drops `is-open` first
         and only then clears the drag transform, so the sheet keeps going
         down from where the finger left it. Clearing first would let it snap
         up to 0 for a frame before the exit started - a visible bounce in the
         wrong direction. */
      close(false);
      return;
    }
    /* Not far enough: snap home. Clearing the inline transform lets the
       sheet's own transition carry it back, which is the same curve it opens
       with, so a cancelled drag looks like a decision reversed rather than a
       second animation. */
    panel.style.transform='';
    offset=0;
  }

  panel.addEventListener('pointerdown',begin,{passive:false});
  panel.addEventListener('pointermove',move,{passive:true});
  panel.addEventListener('pointerup',end);
  panel.addEventListener('pointercancel',end);
  /* If the panel is closed mid-drag by some other path (Escape, a route
     change), the inline transform must not outlive it. */
  return ()=>{ panel.style.transform=''; panel.classList.remove('is-dragging'); };
}

function openCatalogDrawer(items, active){
  if($('#catalog-drawer'))return;
  document.body.insertAdjacentHTML('beforeend', catalogDrawer(items, active));
  const btn=$('#catalog-drawer-btn');
  const layer=$('#catalog-drawer');
  anchorDrawerToButton(layer, btn);
  if(btn)btn.setAttribute('aria-expanded','true');
  const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
  let closing=false;
  const onOutside=(event)=>{
    /* A press inside the panel is a choice; a press on the button that opened
       it is a toggle, and the button's own handler closes it. Everything else
       is a dismissal, and it fires on pointerdown so the panel is gone before
       the click lands on whatever was underneath. */
    if(!layer.contains(event.target) && !(btn && btn.contains(event.target))) close(false);
  };
  const close=(refocus=true)=>{
    if(closing)return;
    closing=true;
    layer.classList.remove('is-open');
    if(btn)btn.setAttribute('aria-expanded','false');
    document.removeEventListener('keydown',onKey);
    document.removeEventListener('pointerdown',onOutside,true);
    window.removeEventListener('resize',reanchor);
    /* A drag that was still in flight when something else closed the panel
       would otherwise leave an inline transform on an element that is about to
       be removed, and a `.is-dragging` class that disables its transition. */
    if(typeof endDrag==='function')endDrag();
    const done=()=>{layer.remove();if(refocus&&btn)btn.focus()};
    reduced?done():window.setTimeout(done,260);
  };
  /* Published so the trigger can toggle and a route change can dismiss: both
     live outside this closure, and a second copy of "remove the layer, reset
     aria-expanded, drop the listeners" is how the panel would get stuck open. */
  layer.__close = close;
  /* The anchor is a measurement, and a measurement of a centred button in a
     container whose width follows the window goes stale the moment the window
     changes. Re-measuring on resize keeps the panel attached to its button
     instead of sliding off it; crossing back below the breakpoint drops the
     anchoring entirely, which is what puts the phone sheet back. */
  function reanchor(){
    if(window.innerWidth < DRAWER_ANCHOR_MIN){ delete layer.dataset.anchored; return; }
    anchorDrawerToButton(layer, btn);
  }
  window.addEventListener('resize',reanchor);
  /* Escape closes. There is no Tab trap any more: the page around the panel is
     still live - that is the whole difference between this and a modal - so the
     keyboard has to be able to leave it the way it leaves any other menu. */
  function onKey(e){
    if(e.key==='Escape'){e.preventDefault();close();return}
  }
  document.addEventListener('keydown',onKey);
  document.addEventListener('pointerdown',onOutside,true);
  /* The sheet can be pushed back down by its handle or its header. `close`
     gets `refocus=false` from there: the finger that threw the sheet away is
     not asking for the keyboard to jump back to the trigger. */
  const panel=layer.querySelector('.drawer')||layer;
  const endDrag=bindDrawerDrag(layer, panel, close);
  $$('[data-drawer-close]', layer).forEach(el=>el.onclick=()=>close());
  $$('.drawer-item', layer).forEach(button=>button.onclick=()=>{
    const id=button.dataset.filter;
    close(false);
    /* Same three steps the tab row did: set the filter, keep the address in
       step so the view is shareable, then repaint the grid. The panel closes
       first so the visitor sees the page they were on change under it. */
    productFilter=id;
    go('/products'+(id==='All'?'':'?category='+encodeURIComponent(id)));
    app.innerHTML=catalog();
    bindFilters();
    applyChrome();
    window.scrollTo(0,0);
  });
  requestAnimationFrame(()=>{
    layer.classList.add('is-open');
    const current=layer.querySelector('.drawer-item.is-active')||layer.querySelector('.drawer-item');
    if(current)current.focus();
  });
}
function bindFilters() {
  /* The trigger is rebuilt with every render of the catalog, so the handler is
     attached here rather than once at boot - a listener bound to the first
     button would be gone the moment a filter repaints the grid. */
  const trigger = $('#catalog-drawer-btn');
  if (trigger) {
    trigger.onclick = () => {
      /* The button is a toggle now that the panel is not modal: pressing it
         again while the list is open should put it away, not reopen it. The
         outside-press listener covers everywhere else. */
      const open = $('#catalog-drawer');
      if (open) { if (open.__close) open.__close(); return; }
      const cats = siteCategories();
      const shown = cats.filter(c => products.some(p => p.category === c.id && !isAurion(p)));
      /* AURION is a showcase card drawn by aurionCard(), not a catalog row, so
         it has no product count. Counting rows for it printed "0" beside the
         one entry that does lead somewhere - the badge says "Showcase"
         instead, which is what the card behind it says too. */
      const items = [
        { id: 'All', label: AXIA_T('All'), count: products.filter(p => !isAurion(p)).length },
        ...shown.map(c => ({ id: c.id, label: c.label,
          count: products.filter(p => !isAurion(p) && p.category === c.id).length })),
        ...(visible('show_aurion')
          ? [{ id: AURION_TAB, label: navLabel('aurion', document.documentElement.lang) || 'AURION',
               note: AXIA_T('Showcase') }]
          : []),
      ];
      openCatalogDrawer(items, productFilter);
    };
  }
}

/* The brand row, as a belt that travels.

   It used to be a wrapping grid: four brands fitted one row, a fifth started a
   second one that was half empty, and a site with eight brands made the
   catalogue page noticeably longer before the visitor had seen a single
   product. The complaint was that the section was "too much scrolling and its
   marquee does not run" - and the reason no marquee ran is that there was
   never one here. The moving element on this page was the trust strip under
   the hero; the brand tiles simply stacked.

   So: one line, moving, the same technique the trust strip uses. Two identical
   halves and a translate of exactly 50%, which is what makes the loop
   invisible - at -50% the second half sits precisely where the first one
   started, so the jump back cannot be seen. Copies per half are decided after
   layout by paceBrandMarquee(), because four tiles are narrower than a monitor.

   Two things are deliberately different from the trust strip. The tiles are
   BUTTONS, so this cannot use pointer-events: none, and the belt therefore
   pauses on hover and on focus-within - a visitor reaching for a brand must be
   able to land on it. And the duplicate halves are marked aria-hidden and
   taken out of the tab order, so a keyboard user does not walk the same four
   brands twice. */
function brandBelt(cards, fa){
  if (!cards.length) return '';
  const one = cards.join('');
  /* data-brand-copy carries the exact markup the pacer will repeat, for the
     same reason the trust strip does: a second join() is a second place for the
     markup and the copy to disagree. It is an attribute, not parsed HTML, and
     the pacer puts it back through innerHTML only into this element. */
  const safe = one.replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');
  return `<div class="brand-belt" data-brand-copy="${safe}">
    <div class="brand-track">${one}${one}</div>
  </div>`;
}
/* How many copies, and how fast. Same measurement as paceTrustMarquee() and for
   the same two reasons: a half narrower than the window shows the seam, and a
   fixed duration over a track that changed length is a different speed. */
const BRAND_SPEED_PX_PER_S = 34;
function paceBrandMarquee(root){
  const scope = root && root.querySelector ? root : document;
  const belt = scope.querySelector('.brand-belt');
  const track = belt && belt.querySelector('.brand-track');
  if (!belt || !track) return;
  const one = belt.dataset.brandCopy;
  if (!one) return;
  /* How many tiles one copy holds. Read once from the markup the template
     wrote, before the track is rebuilt: perHalf counts COPIES, not tiles, and
     confusing the two is how the duplicate half ended up with only its first
     tile reachable. */
  const perCopy = track.children.length / 2;
  if (!perCopy) return;
  const viewport = belt.clientWidth || document.documentElement.clientWidth || 0;
  let perHalf = 1;
  const rebuild = () => {
    track.innerHTML = one.repeat(perHalf) + one.repeat(perHalf);
    const tilesPerHalf = perCopy * perHalf;
    [...track.children].forEach((el, i) => {
      if (i >= tilesPerHalf) {
        /* The duplicate. Hidden from assistive tech and skipped by Tab, so a
           keyboard user walks the row once rather than twice. */
        el.setAttribute('aria-hidden', 'true');
        el.setAttribute('tabindex', '-1');
      } else {
        el.removeAttribute('aria-hidden');
        el.removeAttribute('tabindex');
      }
    });
  };
  while (perHalf < 64) {
    rebuild();
    /* Stop as soon as one half covers the belt: any more is a longer track
       moving at the same speed, which is only wasted paint. With no layout
       (a hidden strip, a test renderer) the first pass stands. */
    if (!viewport || track.scrollWidth / 2 >= viewport) break;
    perHalf += 1;
  }
  const travel = track.scrollWidth / 2;
  if (travel) {
    track.style.setProperty('--brand-duration', `${Math.round(travel / BRAND_SPEED_PX_PER_S)}s`);
  }
  /* Only one brand has nothing to loop: one tile cannot travel past a copy of
     itself, and a belt holding a single tile would slide it out of view and
     back for no reason. Everything else moves.

     This deliberately does NOT stop when the row happens to fit the window.
     The report was that the marquee "does not run", and a row that sits still
     on the operator's own monitor reads as broken however well the reasoning
     holds - the belt is part of the page's character, and a visitor who does
     not want motion has prefers-reduced-motion, which the stylesheet honours.
     The pacer only guarantees that half the track is at least a screen wide,
     so the loop never shows a seam. */
  belt.classList.toggle('is-static', perCopy < 2);
}

/* The brand strip. It renders nothing when the catalog has no branded products,
   so an empty installation shows no dead buttons. */
function brandStrip() {
  /* The strip is a websites-only control. On the applications tab, or on any
     other category, it would offer to restyle the site with a website brand
     whose products are not on the page — the visitor clicks a brand and the
     grid empties. It stays on "All", where both categories are shown. */
  if (productFilter !== 'All' && productFilter !== BRAND_CATEGORY) return '';
  const available = availableBrands();
  if (!available.length) return '';
  const active = currentBrand();
  const fa = document.documentElement.lang === 'fa';
  const cards = available.map((b) => {
    const items = products.filter((p) => brandMatches(b, p));
    const isActive = active && active.id === b.id;
    /* `tilt-hover mouse-light` is the same 3D tilt and pointer-following halo the
       service and category cards use, so the brand row feels like the same
       family of surfaces. The brand card is a <button>, so the halo pseudo
       element is suppressed when the card is disabled — these never are — and
       the tilt is skipped for coarse pointers and reduced motion by
       initPointerEffects(), which is the behaviour we want on a phone. */
    return `<button class="brand-pick tilt-hover mouse-light${isActive ? ' is-active' : ''}" type="button"
              data-brand-pick="${esc(b.id)}" aria-pressed="${isActive ? 'true' : 'false'}"
              title="${esc(fa ? b.taglineFa : b.tagline)}">
        <span class="brand-pick-logo">${brandGlyph(b, 'logo')}</span>
        <span class="brand-pick-copy">
          <strong>${esc(fa ? b.nameFa : b.name)}</strong>
          <small>${esc(fa ? b.taglineFa : b.tagline)}</small>
        </span>
        <span class="brand-pick-count">${String(items.length)}</span>
      </button>`;
  });
  const row = brandBelt(cards, fa);
  return `<section class="brand-picker" aria-label="${esc(fa ? 'برندهای محصول' : 'Product brands')}">
    <div class="brand-picker-head">
      <div>
        <div class="eyebrow">${esc(fa ? 'برندهای سایت' : 'Site brands')}</div>
        <h2>${esc(fa ? 'با کدام برند شروع کنیم؟' : 'Which brand should it launch under?')}</h2>
      </div>
      ${active ? `<button class="button button-quiet button-small" type="button" data-brand-clear>${esc(fa ? 'نمایش همه' : 'Show all')}</button>` : ''}
    </div>
    ${row}
  </section>`;
}

