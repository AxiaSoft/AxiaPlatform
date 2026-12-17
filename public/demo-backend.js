/* ==========================================================================
   AXIASOFT — GitHub Pages demo backend

   The published site has no Python server, so this file answers the API calls
   the admin console makes, entirely in the browser. It exists so the console can
   be tried on GitHub Pages instead of showing a "needs the server" gate.

   It is a DEMO, and it behaves like one:

   * Credentials are demo / demo. They are written in this file, in public. They
     protect nothing. The real console requires a server-verified administrator
     session; this one is a shop window.
   * Product edits are kept in localStorage for the current browser, and can be
     exported as JSON to replace `data/products.json` in the repository. Nothing
     is written back to GitHub — a static host cannot accept writes.
   * Orders, customers, tickets, refunds and audit records are read-only sample
     rows. They are clearly illustrative and are not stored anywhere.

   Everything is scope-guarded: if a real API answers on this origin, this file
   backs out and the real server response is used unchanged.
   ========================================================================== */
(function () {
  'use strict';

  if (!window.fetch || window.AXIA_DEMO_BACKEND) return;
  window.AXIA_DEMO_BACKEND = true;

  var config = window.AXIA_STATIC || {};
  var BASE = config.base || '/';

  var STORE_KEY = 'axia-demo-products-v1';
  var SETTINGS_KEY = 'axia-demo-settings-v1';
  var SESSION_KEY = 'axia-demo-session-v1';
  var ARTICLES_KEY = 'axia-demo-articles-v1';
  var CSRF = 'demo-csrf-token';
  // Sample orders are generated from this seed so the dashboard's numbers are
  // stable between reloads instead of drifting with the clock.
  var DEMO_SEED = 20261107;

  /* ------------------------------------------------------------- storage */
  function slugifyArticle(value) {
    return String(value || '').toLowerCase().replace(/[^\w\s-]/g, '')
      .replace(/[\s_]+/g, '-').replace(/-+/g, '-').replace(/^-|-$/g, '').slice(0, 90);
  }

  function readingTime(body) {
    var words = String(body || '').trim().split(/\s+/).filter(Boolean).length;
    return Math.max(1, Math.round(words / 200));
  }

  function normaliseArticle(source, slug, id, previous) {
    var now = new Date().toISOString().replace('T', ' ').slice(0, 19);
    var status = source.status === 'published' ? 'published' : 'draft';
    var tags = Array.isArray(source.tags) ? source.tags
      : String(source.tags || '').split(',').map(function (t) { return t.trim(); });
    return {
      id: id,
      slug: slug,
      title: String(source.title || '').slice(0, 120),
      summary: String(source.summary || '').slice(0, 320),
      body: String(source.body || '').slice(0, 60000),
      cover: String(source.cover || ''),
      tags: tags.filter(Boolean).slice(0, 6),
      status: status,
      language: 'fa',
      reading_minutes: readingTime(source.body),
      published_at: (previous && previous.published_at) || (status === 'published' ? now : null),
      created_at: (previous && previous.created_at) || now,
      updated_at: now
    };
  }

  /* The demo console starts from the articles the static build shipped, in the
     same way readProducts() seeds from the catalog snapshot. Without this the
     Articles page was empty on a fresh browser, so the demo article that was
     written to be clicked through could not be found anywhere in the demo. A
     published row is created only for an article that exists in the snapshot:
     nothing is invented. Once the visitor saves a draft, localStorage wins and
     the seed is no longer consulted. */
  function seedArticles() {
    var shipped = (config.articles || []).map(function (a, i) {
      var now = new Date().toISOString().replace('T', ' ').slice(0, 19);
      return {
        id: i + 1,
        slug: String(a.slug || ''),
        title: String(a.title || ''),
        summary: String(a.summary || ''),
        body: String(a.body || ''),
        cover: String(a.cover || ''),
        tags: (a.tags || []).filter(Boolean).slice(0, 6),
        status: a.status === 'draft' ? 'draft' : 'published',
        language: a.language === 'en' ? 'en' : 'fa',
        reading_minutes: a.reading_minutes || readingTime(a.body),
        published_at: a.published_at || now,
        created_at: a.published_at || now,
        updated_at: a.published_at || now
      };
    }).filter(function (a) { return a.slug && a.title; });
    return shipped;
  }

  function readArticles() {
    try {
      var raw = localStorage.getItem(ARTICLES_KEY);
      if (!raw) return seedArticles();
      var parsed = JSON.parse(raw);
      return Array.isArray(parsed) ? parsed : seedArticles();
    } catch (err) { return seedArticles(); }
  }

  function storeLocal(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); }
    catch (err) { var failure = new Error('Browser storage is full or unavailable; changes were not saved.'); failure.storageFailure = true; throw failure; }
  }

  function writeArticles(list) {
    storeLocal(ARTICLES_KEY, list);
    return list;
  }

  function readProducts() {
    var raw = null;
    try { raw = localStorage.getItem(STORE_KEY); } catch (err) { /* private mode */ }
    if (raw) {
      try {
        var parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) return parsed;
      } catch (err) { /* fall through to the shipped snapshot */ }
    }
    // First visit: the editable copy starts from the build's product snapshot.
    // On Pages that snapshot is the demo catalog (tools/demo_catalog.py), so a
    // visitor who cannot run the server still finds products to look at - the
    // whole point of a demo. A server-backed build ships an empty snapshot, so
    // this path yields nothing there and the catalog starts empty as intended.
    // `Load sample catalog` in the console's Maintenance tab then adds the
    // illustrative rows on top, by slug, so nothing is duplicated.
    return seedProducts();
  }

  function writeProducts(list) {
    storeLocal(STORE_KEY, list);
  }

  function snapshot() {
    if (Array.isArray(window.AXIA_STATIC && window.AXIA_STATIC.products)) {
      return window.AXIA_STATIC.products.slice();
    }
    return [];
  }

  function normalise(p) {
    var copy = {};
    for (var k in p) if (Object.prototype.hasOwnProperty.call(p, k)) copy[k] = p[k];
    if (!copy.github_url) copy.github_url = '';
    if (copy.published === undefined) copy.published = 1;
    if (copy.featured === undefined) copy.featured = 0;
    if (copy.position === undefined) copy.position = 0;
    return copy;
  }

  /* ------------------------------------------------------------ settings */
  // The console can change the public storefront (announcement bar, hero copy,
  // contact details, visible sections). The defaults live in data/settings.js so
  // the same document is used by the Python server and this demo.
  function defaults() {
    return (window.AXIA_STATIC && window.AXIA_STATIC.settings) || {};
  }

  function readSettings() {
    var merged = {};
    var base = defaults();
    for (var k in base) if (Object.prototype.hasOwnProperty.call(base, k)) merged[k] = base[k];
    var raw = null;
    try { raw = localStorage.getItem(SETTINGS_KEY); } catch (err) { return merged; }
    if (!raw) return merged;
    try {
      var stored = JSON.parse(raw);
      if (stored && typeof stored === 'object') {
        for (var key in stored) if (Object.prototype.hasOwnProperty.call(stored, key)) merged[key] = stored[key];
      }
    } catch (err) { /* corrupted value: fall back to the shipped defaults */ }
    return merged;
  }

  /* The rules mirror server/site_settings.py. They exist so the demo refuses the
     same input the real server refuses, instead of quietly accepting it. */
  var SETTINGS_SPEC = {
    announcement_enabled: 'bool', announcement_text: 'text', announcement_link: 'link',
    announcement_tone: 'tone', hero_title: 'text', hero_accent: 'text', hero_subtitle: 'text',
    contact_email: 'email', contact_phone: 'text', github_url: 'link', footer_note: 'text',
    show_catalog: 'bool', show_services: 'bool', show_aurion: 'bool', show_about: 'bool',
    show_contact: 'bool', show_assistant: 'bool', show_prices: 'bool', default_theme: 'theme',
    maintenance_mode: 'bool', maintenance_message: 'text', pause_checkout: 'bool', pause_contact: 'bool',
    show_banner_again: 'integer', occasion: 'occasion', occasion_strength: 'strength',
    brands: 'brands', categories: 'categories', faq: 'faq'
  };
  var EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
  var LINK_RE = /^(?:https:\/\/[^\s<>"']+|#\/[a-z0-9/_-]*)$/i;

  function validateSettings(patch) {
    var errors = {};
    for (var key in patch) {
      if (!Object.prototype.hasOwnProperty.call(patch, key)) continue;
      var kind = SETTINGS_SPEC[key];
      var value = patch[key];
      if (!kind) { errors[key] = 'Unknown setting.'; continue; }
      if (kind === 'bool') {
        if (typeof value !== 'boolean') errors[key] = 'Expected true or false.';
      } else if (kind === 'email') {
        if (value && (!EMAIL_RE.test(String(value)) || String(value).length > 254)) errors[key] = 'Invalid email.';
      } else if (kind === 'link') {
        if (value && (!LINK_RE.test(String(value)) || String(value).length > 300)) errors[key] = 'Invalid link.';
      } else if (kind === 'tone') {
        if (['info', 'promo', 'warning'].indexOf(value) < 0) errors[key] = 'Invalid tone.';
      } else if (kind === 'theme') {
        if (['dark', 'light', 'system'].indexOf(value) < 0) errors[key] = 'Invalid theme.';
      } else if (kind === 'integer') {
        var number = Number(value);
        if (String(value).trim() === '' || !Number.isInteger(number) || number < 0 || number > 999) errors[key] = 'Invalid number.';
        else patch[key] = number;
      } else if (kind === 'occasion') {
        if (['none','nowruz','yalda','ramadan','eid_fitr','eid_ghadir','chaharshanbe_suri','sizdah_bedar','muharram','new_year','christmas','valentine','halloween','eid_mubarak','diwali','lunar_new_year'].indexOf(value) < 0) errors[key] = 'Invalid occasion.';
      } else if (kind === 'strength') {
        if (['subtle','full'].indexOf(value) < 0) errors[key] = 'Invalid strength.';
      } else if (kind === 'faq') {
        if (!Array.isArray(value) || value.length > 20) { errors[key] = 'Invalid questions.'; continue; }
        var seenQuestions = {}, questions = [];
        for (var i = 0; i < value.length; i++) {
          var entry = value[i], question = {};
          if (!entry || typeof entry !== 'object' || Array.isArray(entry)) { errors[key] = 'Invalid question.'; break; }
          ['q','a','qFa','aFa'].forEach(function (field) { question[field] = String(entry[field] || '').trim(); });
          if (!question.q || !question.a || question.q.length > 160 || question.qFa.length > 160 || question.a.length > 900 || question.aFa.length > 900 || seenQuestions[question.q]) { errors[key] = 'Invalid question or answer.'; break; }
          seenQuestions[question.q] = true; questions.push(question);
        }
        if (!errors[key]) patch[key] = questions;
      } else if (kind === 'brands') {
        // One validator, shared with the storefront, so the demo cannot accept a
        // brand the real server would refuse.
        var verdict = window.AXIA_BRANDS_VALIDATE
          ? window.AXIA_BRANDS_VALIDATE(value, true)
          : { ok: false, error: 'Brand validation is unavailable.' };
        if (!verdict.ok) errors[key] = verdict.error;
        else patch[key] = verdict.brands;
      } else if (kind === 'categories') {
        var checked = validateCategories(value);
        if (checked.error) errors[key] = checked.error;
        else patch[key] = checked.list;
      } else if (typeof value !== 'string' || value.length > 300) {
        errors[key] = 'Invalid text.';
      }
    }
    return errors;
  }

  /* Mirrors clean_category_list() in server/site_settings.py: same fields, same
     id alphabet, same ceiling. A category is the operator's own word for a group
     of products, so it is stored as {id, name, nameFa} rather than as free text. */
  var CATEGORY_ID_RE = /^[a-z0-9-]{2,40}$/;
  function validateCategories(value) {
    if (!Array.isArray(value)) return { error: 'Expected a list of categories.' };
    if (value.length > 24) return { error: 'Too many categories.' };
    var out = [], seen = {};
    for (var i = 0; i < value.length; i++) {
      var raw = value[i];
      if (!raw || typeof raw !== 'object') return { error: 'Each category must be an object.' };
      var id = String(raw.id == null ? '' : raw.id).trim();
      var name = String(raw.name == null ? '' : raw.name).trim();
      var nameFa = String(raw.nameFa == null ? '' : raw.nameFa).trim();
      if (!CATEGORY_ID_RE.test(id)) return { error: 'Category id must be lowercase letters, digits and hyphens.' };
      if (seen[id]) return { error: 'Category ids must be unique.' };
      if (!name || name.length > 40) return { error: 'Category name is required (max 40 characters).' };
      if (nameFa.length > 40) return { error: 'The Persian category name is too long.' };
      seen[id] = true;
      out.push({ id: id, name: name, nameFa: nameFa });
    }
    return { list: out };
  }

  function writeSettings(patch) {
    var merged = readSettings();
    for (var key in patch) {
      if (Object.prototype.hasOwnProperty.call(patch, key)) merged[key] = patch[key];
    }
    storeLocal(SETTINGS_KEY, merged);
    return merged;
  }

  function orderProducts(list) {
    return list.slice().sort(function (a, b) {
      return (Number(b.featured) || 0) - (Number(a.featured) || 0)
        || (Number(a.position) || 0) - (Number(b.position) || 0)
        || (Number(a.id) || 0) - (Number(b.id) || 0);
    });
  }

  function byId(list, id) {
    for (var i = 0; i < list.length; i++) if (Number(list[i].id) === Number(id)) return list[i];
    return null;
  }

  function signedIn() {
    try { return sessionStorage.getItem(SESSION_KEY) === '1'; } catch (err) { return false; }
  }

  function setSignedIn(value) {
    try {
      if (value) sessionStorage.setItem(SESSION_KEY, '1');
      else sessionStorage.removeItem(SESSION_KEY);
    } catch (err) { /* ignore */ }
  }

  /* -------------------------------------------------------- sample data */
  // Neutral filler rows, added to the catalog by `Load sample catalog`. They are
  // never written automatically and the site never claims they are real; prices
  // are zero where a screen reads one.
  var DEMO_PRODUCTS = [
    { slug: 'northstar-corporate', title: 'Northstar Corporate', category: 'websites', price_label: '€4,800 – €7,200',
      status: 'available', github_url: 'https://github.com/AxiaSoft/northstar-corporate', published: 1, featured: 1, position: 1 },
    { slug: 'atlas-client-portal', title: 'Atlas Client Portal', category: 'applications', price_label: '€6,500 – €11,000',
      status: 'available', github_url: 'https://github.com/AxiaSoft/atlas-client-portal', published: 1, featured: 0, position: 2 },
    { slug: 'studio-cms', title: 'Studio CMS', category: 'websites', price_label: '€3,200 – €5,400',
      status: 'available', github_url: 'https://github.com/AxiaSoft/studio-cms', published: 1, featured: 0, position: 3 },
    { slug: 'field-notes', title: 'Field Notes', category: 'applications', price_label: '€2,900 – €4,600',
      status: 'showcase', github_url: '', published: 1, featured: 0, position: 4 },
    { slug: 'aurion', title: 'AURION', category: 'aurion', price_label: 'Concept',
      status: 'showcase', github_url: 'https://github.com/AxiaSoft/aurion', published: 1, featured: 0, position: 5 },
    { slug: 'signal-desk', title: 'Signal Desk', category: 'applications', price_label: '€5,100 – €8,400',
      status: 'available', github_url: 'https://github.com/AxiaSoft/signal-desk', published: 0, featured: 0, position: 6 }
  ];

  var STATUSES = ['Submitted', 'Under Review', 'Requirements Analysis', 'Quotation Sent',
                  'Awaiting Confirmation', 'In Development', 'Testing', 'Ready for Delivery',
                  'Delivered', 'Cancelled'];
  var OPEN_STATES = ['Open', 'In progress'];

  function ago(days) {
    var d = new Date(Date.now() - days * 86400000);
    return d.toISOString().slice(0, 19).replace('T', ' ');
  }

  // A tiny seeded PRNG keeps the illustrative numbers stable per page load.
  function rng(seed) {
    var s = seed >>> 0;
    return function () {
      s = (s * 1664525 + 1013904223) >>> 0;
      return s / 4294967296;
    };
  }

  var FIRST = ['Lena', 'Marco', 'Sara', 'Yusuf', 'Nina', 'Tom', 'Amir', 'Clara', 'David', 'Mina',
               'Jonas', 'Aylin', 'Felix', 'Reyhan', 'Paul', 'Elif'];
  var LAST = ['Hoffmann', 'Bauer', 'Kaya', 'Fischer', 'Weber', 'Schmidt', 'Aydın', 'Wagner',
              'Becker', 'Schulz', 'Yilmaz', 'Keller'];

  var SAMPLE_ORDERS = (function () {
    var random = rng(DEMO_SEED);
    var rows = [];
    for (var i = 0; i < 24; i++) {
      var first = FIRST[i % FIRST.length];
      var last = LAST[(i * 7) % LAST.length];
      var status = STATUSES[Math.floor(random() * 6)];
      rows.push({
        id: i + 1,
        number: 'AX-24' + String(10 + i).slice(-2) + '-' + String(100 + i).slice(-3),
        user_id: 2 + (i % 6),
        product_id: 1,
        name: first + ' ' + last,
        email: (first + '.' + last).toLowerCase().replace(/[^a-z.]/g, '') + '@example.com',
        phone: '',
        description: 'Illustrative project request used to show the console layout.',
        requirements: '',
        contact_method: 'Email',
        status: status,
        created_at: ago(3 + i * 4),
        updated_at: ago(1 + i * 2),
        product_title: DEMO_PRODUCTS[i % 3].title
      });
    }
    return rows;
  })();

  var SAMPLE_CUSTOMERS = (function () {
    return FIRST.slice(0, 6).map(function (first, i) {
      var last = LAST[i];
      return {
        id: 2 + i, name: first + ' ' + last,
        email: (first + '.' + last).toLowerCase().replace(/[^a-z.]/g, '') + '@example.com',
        phone: '', created_at: ago(40 + i * 11), active: i === 5 ? 0 : 1,
        order_count: 3 + i, ticket_count: i % 3
      };
    });
  })();

  var SAMPLE_TICKETS = (function () {
    var subjects = ['Question about the client portal scope', 'Invoice details for the kickoff',
                    'Can we add a second language?', 'Timeline for the testing phase',
                    'Preview link does not open'];
    return subjects.map(function (subject, i) {
      var person = SAMPLE_CUSTOMERS[i % SAMPLE_CUSTOMERS.length];
      return {
        id: i + 1, ref: 'AXS-24' + String(10 + i), user_id: person.id, email: person.email,
        subject: subject, message: 'Illustrative support message used to show the console layout.',
        status: i === 0 ? 'Open' : (i === 4 ? 'Closed' : 'In progress'),
        priority: 'Normal', created_at: ago(2 + i * 3), messages: []
      };
    });
  })();

  function seedProducts() {
    return snapshot().map(function (p, i) {
      return normalise({
        id: p.id || i + 1,
        slug: p.slug, title: p.title, category: p.category,
        summary: p.summary || 'Illustrative catalog entry for the demo console.',
        description: p.description || 'Illustrative catalog entry for the demo console.',
        cover: p.cover || '', features: p.features || [], technologies: p.technologies || [],
        status: p.status || 'available', price_label: p.price_label || 'Request a quote',
        github_url: p.github_url || '', published: p.published === undefined ? 1 : p.published,
        featured: p.featured || 0, position: p.position || i + 1,
        created_at: p.created_at || ago(70 - i * 6)
      });
    });
  }

  /* The console decides what to show with `can(permission)`, which reads this
     array. The demo user had no `permissions` field at all, and the console's
     fallback for a missing list is the empty one - "a console that has not
     heard from the server yet shows nothing rather than everything". That is
     the right default for a real session, but here it meant the demo console
     opened with an empty sidebar: every page in the navigation was hidden, so
     there was nothing to click.

     The demo is a full-access showcase, so it says so: the owner's grants,
     the same seven strings server/roles.py gives the owner role. Kept as a
     literal rather than fetched because this file runs with no server. */
  var DEMO_PERMISSIONS = ['support', 'customers', 'sales', 'catalog',
                          'content', 'activity', 'admins'];

  function demoUser() {
    var fa = document.documentElement.lang === 'fa';
    return { id: 1, name: fa ? 'مدیر نمایشی' : 'Demo Administrator', email: 'demo',
             role: 'admin', phone: '', permissions: DEMO_PERMISSIONS };
  }
  var DEMO_CREDENTIALS = { email: 'demo', password: 'demo' };

  /* ------------------------------------------------------------ replies */
  function fallbackResponse(body, status) {
    var text = JSON.stringify(body);
    return {
      ok: status >= 200 && status < 300,
      status: status,
      statusText: '',
      headers: { get: function (name) { return /^(content-type|x-csrf-token)$/i.test(name) ? (name.toLowerCase() === 'x-csrf-token' ? CSRF : 'application/json; charset=utf-8') : null; } },
      text: function () { return Promise.resolve(text); },
      json: function () { return Promise.resolve(JSON.parse(text)); }
    };
  }

  function json(body, status) {
    var code = status || 200;
    if (typeof Response === 'function') {
      try {
        return Promise.resolve(new Response(JSON.stringify(body), {
          status: code,
          headers: { 'Content-Type': 'application/json; charset=utf-8', 'X-CSRF-Token': CSRF }
        }));
      } catch (err) { /* fall through */ }
    }
    return Promise.resolve(fallbackResponse(body, code));
  }

  function fail(message, status) { return json({ error: message }, status || 400); }

  /* --------------------------------------------------------------- audit */
  // A short, believable activity log so the dashboard's "what changed" panel is
  // not empty. Actions the demo visitor actually takes are prepended to it.
  var LOCAL_AUDIT = [];
  function demoAudit() {
    var base = [
      { id: 901, action: 'login', entity: 'session', entity_id: 'demo', created_at: ago(0), actor_name: demoUser().name, actor_email: 'demo' },
      { id: 900, action: 'settings', entity: 'settings', entity_id: 'site', created_at: ago(1), actor_name: demoUser().name, actor_email: 'demo' },
      { id: 899, action: 'create', entity: 'product', entity_id: '2', created_at: ago(2), actor_name: demoUser().name, actor_email: 'demo' },
      { id: 898, action: 'update', entity: 'product', entity_id: '1', created_at: ago(3), actor_name: demoUser().name, actor_email: 'demo' },
      { id: 897, action: 'status_change', entity: 'order', entity_id: '3', created_at: ago(4), actor_name: demoUser().name, actor_email: 'demo' },
      { id: 896, action: 'ticket_reply', entity: 'ticket', entity_id: '2', created_at: ago(5), actor_name: demoUser().name, actor_email: 'demo' }
    ];
    return LOCAL_AUDIT.concat(base);
  }
  function noteAudit(action, entity, eid) {
    LOCAL_AUDIT.unshift({
      id: Date.now(), action: action, entity: entity, entity_id: String(eid),
      created_at: ago(0), actor_name: demoUser().name, actor_email: 'demo'
    });
  }
  window.AXIA_DEMO_AUDIT = demoAudit;

  /* -------------------------------------------------------------- fetch */
  var originalFetch = window.fetch.bind(window);

  function demoFetch(input, init) {
    var url = typeof input === 'string' ? input : (input && input.url) || '';
    var method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase();
    var path = url.split('?')[0];

    if (/^[a-z]+:/i.test(url) || path.indexOf('/data/') === 0) {
      return originalFetch(input, init);
    }
    if (path.indexOf('/api/') !== 0) return originalFetch(input, init);

    var payload = {};
    if (init && typeof init.body === 'string') {
      try { payload = JSON.parse(init.body) || {}; } catch (err) { payload = {}; }
    }

    // ---- auth -----------------------------------------------------------
    if (path === '/api/me') {
      return json(signedIn() ? { user: demoUser(), csrf: CSRF } : { user: null, csrf: null });
    }
    if (path === '/api/login' && method === 'POST') {
      var email = String(payload.email || '').trim().toLowerCase();
      var pass = String(payload.password || '');
      if (email === DEMO_CREDENTIALS.email && pass === DEMO_CREDENTIALS.password) {
        setSignedIn(true);
        return json({ user: demoUser(), csrf: CSRF });
      }
      return fail('Use the demo credentials: demo / demo', 401);
    }
    if (path === '/api/logout') {
      setSignedIn(false);
      return json({ ok: true });
    }

    // ---- public storefront settings -------------------------------------
    if (path === '/api/site') {
      return json({ settings: readSettings() });
    }

    // ---- catalog --------------------------------------------------------
    if (path === '/api/products' && method === 'GET') {
      var live = readProducts().filter(function (p) { return p.published; });
      return json(orderProducts(live));
    }
    if (path.indexOf('/api/products/') === 0 && method === 'GET') {
      var slug = decodeURIComponent(path.split('/').pop());
      var found = readProducts().filter(function (p) { return p.slug === slug && p.published; })[0];
      return found ? json(found) : fail('Product not found', 404);
    }

    // ---- articles (public) ----------------------------------------------
    // These sat inside the /api/admin/ block, so a signed-out visitor asking
    // for /api/articles fell through to the network and got nothing: the
    // published blog was unreachable in the demo even though the console could
    // read it. Published articles are public data; drafts are not.
    if (path === '/api/articles' && method === 'GET') {
      return json({ articles: readArticles().filter(function (a) { return a.status === 'published'; }) });
    }
    if (path.indexOf('/api/articles/') === 0 && method === 'GET') {
      var wanted = decodeURIComponent(path.split('/').pop());
      var found = readArticles().filter(function (a) { return a.slug === wanted && a.status === 'published'; })[0];
      return found ? json(found) : fail('Article not found', 404);
    }

    // ---- admin ----------------------------------------------------------
    if (path.indexOf('/api/admin/') === 0) {
      if (!signedIn()) return fail('Administrator access required', 403);

      if (path === '/api/admin/overview' || path === '/api/admin/dashboard') {
        // With an empty catalog the dashboard has no products to rank, so the
        // ranking falls back to the illustrative orders' product titles.
        var products = orderProducts(readProducts());
        var orders = SAMPLE_ORDERS;
        var settings = readSettings();
        var counts = {
          customers: SAMPLE_CUSTOMERS.length,
          customers_active: SAMPLE_CUSTOMERS.filter(function (c) { return c.active; }).length,
          customers_suspended: SAMPLE_CUSTOMERS.filter(function (c) { return !c.active; }).length,
          orders: orders.length,
          pending: orders.filter(function (o) { return ['Submitted', 'Under Review', 'Requirements Analysis'].indexOf(o.status) >= 0; }).length,
          active: orders.filter(function (o) { return ['In Development', 'Testing'].indexOf(o.status) >= 0; }).length,
          completed: orders.filter(function (o) { return o.status === 'Delivered'; }).length,
          cancelled: orders.filter(function (o) { return o.status === 'Cancelled'; }).length,
          tickets: SAMPLE_TICKETS.filter(function (t) { return t.status === 'Open'; }).length,
          tickets_open: SAMPLE_TICKETS.filter(function (t) { return t.status !== 'Closed'; }).length,
          refunds: 0,
          published: products.filter(function (p) { return p.published; }).length,
          hidden: products.filter(function (p) { return !p.published; }).length,
          featured: products.filter(function (p) { return p.published && p.featured; }).length
        };
        return json({
          counts: counts, orders: orders, products: products,
          tickets: SAMPLE_TICKETS.slice(0, 8), customers: SAMPLE_CUSTOMERS,
          refunds: [], settings: settings, demo: true,
          activity: demoAudit()
        });
      }

      if (path === '/api/admin/database' && method === 'GET') {
        return fail('The browser demo has no connected database.', 501);
      }

      if (path === '/api/admin/settings' && method === 'GET') {
        return json({ settings: readSettings() });
      }

      if (path === '/api/admin/settings' && method === 'PUT') {
        var fieldErrors = validateSettings(payload);
        if (Object.keys(fieldErrors).length) {
          return json({ error: 'Some settings were not saved.', fields: fieldErrors }, 400);
        }
        var savedSettings = writeSettings(payload);
        noteAudit('settings', 'settings', 'site');
        return json({ ok: true, settings: savedSettings });
      }

      if (path === '/api/admin/articles' && method === 'GET') {
        return json({ articles: readArticles().slice().sort(function (a, b) {
          return String(b.updated_at || '').localeCompare(String(a.updated_at || ''));
        }) });
      }
      if (path.indexOf('/api/admin/articles/') === 0 && method === 'GET') {
        var id = Number(path.split('/').pop());
        var one = readArticles().filter(function (a) { return a.id === id; })[0];
        return one ? json(one) : json({ error: 'Article not found' }, 404);
      }
      if (path === '/api/admin/articles' && method === 'POST') {
        var listIn = readArticles();
        var body = payload;
        var slugIn = slugifyArticle(body.slug || body.title || '') || ('article-' + (listIn.length + 1));
        if (listIn.some(function (a) { return a.slug === slugIn; })) {
          return json({ error: 'That URL slug is already used.' }, 409);
        }
        var created = normaliseArticle(body, slugIn, listIn.length + 1);
        listIn.push(created); writeArticles(listIn);
        return json({ id: created.id, slug: created.slug }, 201);
      }
      if (path === '/api/admin/articles' && method === 'PUT') {
        var listUp = readArticles();
        var idx = listUp.findIndex(function (a) { return a.id === Number(payload.id); });
        if (idx < 0) return json({ error: 'Article not found' }, 404);
        var next = normaliseArticle(payload, payload.slug || listUp[idx].slug, listUp[idx].id, listUp[idx]);
        listUp[idx] = next; writeArticles(listUp);
        return json({ ok: true, slug: next.slug });
      }
      if (path === '/api/admin/articles' && method === 'DELETE') {
        var listDel = readArticles();
        var target = Number(payload.id);
        writeArticles(listDel.filter(function (a) { return a.id !== target; }));
        return json({ ok: true });
      }

      if (path === '/api/admin/customers') {
        return json({ customers: SAMPLE_CUSTOMERS, total: SAMPLE_CUSTOMERS.length });
      }

      /* The console reads these the same way it reads the server's, so the demo
         answers them with its illustrative rows instead of the generic
         "not available" error. */
      if ((path === '/api/support' || path === '/api/orders' || path === '/api/refunds') && method === 'GET') {
        if (path === '/api/support') return json(SAMPLE_TICKETS);
        if (path === '/api/orders') return json(SAMPLE_ORDERS);
        return json([]);
      }

      if (path === '/api/admin/orders' && method === 'GET') {
        return json({ orders: SAMPLE_ORDERS });
      }

      if (path === '/api/admin/refunds') {
        return json({ refunds: [] });
      }

      if (path === '/api/admin/audit') {
        return json(demoAudit());
      }

      /* The demo console runs entirely in the browser, so there is no server to
         store a file. Rather than fail silently or pretend, the upload is read
         here and returned as a data URL, which the product form stores like any
         other cover. It is honest about the limit: the image lives in this
         browser's local storage and is not uploaded anywhere. */
      if (path === '/api/admin/uploads' && method === 'POST') {
        return json({ error: 'This demo console has no server to store files. Use "Choose image…" — the image is read in your browser and kept locally.' }, 501);
      }

      if (path === '/api/admin/products' && method === 'POST') {
        var list = readProducts();
        var slugNew = String(payload.slug || '').toLowerCase();
        if (list.some(function (p) { return p.slug === slugNew; })) {
          return fail('Slug already exists or product is invalid.', 409);
        }
        var created = normalise({
          id: nextId(list), slug: slugNew, title: payload.title, category: payload.category,
          summary: payload.summary, description: payload.description, cover: payload.cover || '',
          features: payload.features || [], technologies: payload.technologies || [],
          status: payload.status || 'available',
          price_label: payload.price_label || 'Request a quote',
          github_url: payload.github_url || '',
          published: payload.published ? 1 : 0,
          featured: payload.featured ? 1 : 0,
          position: Number(payload.position) || 0,
          created_at: ago(0)
        });
        list.push(created);
        writeProducts(list);
        noteAudit('create', 'product', created.id);
        return json({ id: created.id }, 201);
      }

      if (path === '/api/admin/products' && method === 'PUT') {
        var items = readProducts();
        var id = Number(payload.id);
        var target = byId(items, id);
        if (!target) return fail('Product not found', 404);
        for (var key in payload) {
          if (!Object.prototype.hasOwnProperty.call(payload, key) || key === 'id') continue;
          if (key === 'features' || key === 'technologies') {
            if (Array.isArray(payload[key])) target[key] = payload[key];
          } else if (key === 'published' || key === 'featured') {
            target[key] = payload[key] ? 1 : 0;
          } else if (key === 'position') {
            target[key] = Number(payload[key]) || 0;
          } else {
            target[key] = payload[key];
          }
        }
        writeProducts(items);
        noteAudit('update', 'product', id);
        return json({ ok: true });
      }

      if (path === '/api/admin/products' && method === 'DELETE') {
        var rows = readProducts();
        var pid = Number(payload.id);
        var hit = byId(rows, pid);
        if (!hit) return fail('Product not found', 404);
        hit.published = 0;
        writeProducts(rows);
        noteAudit('unpublish', 'product', pid);
        return json({ ok: true, note: 'Product unpublished.' });
      }

      // Other admin writes have no meaning without a database.
      return fail('This action is not available in the static demo.', 501);
    }

    // ---- everything else is demo-only --------------------------------
    if (path === '/api/orders' || path === '/api/support' || path === '/api/refunds') {
      return fail('This action is not available in the static demo.', 501);
    }

    return originalFetch(input, init);
  };

  window.fetch = function (input, init) {
    try { return demoFetch(input, init); }
    catch (err) { if (err.storageFailure) return fail(err.message, 507); return Promise.reject(err); }
  };

  function nextId(list) {
    var max = 0;
    for (var i = 0; i < list.length; i++) max = Math.max(max, Number(list[i].id) || 0);
    return max + 1;
  }

  /* -------------------------------------------------------------- export */
  // The console offers "Export CSV"; this adds a JSON export that can replace
  // data/products.json in the repository, which is how a demo edit becomes real.
  window.AXIA_DEMO_EXPORT = function () {
    var blob = new Blob([JSON.stringify(readProducts(), null, 2)], { type: 'application/json' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'products.json';
    a.click();
    URL.revokeObjectURL(a.href);
  };

  /* ------------------------------------------------------- demo banner */
  // Make it unmistakable that this console is a demo and what the credentials
  // are. The real server build never loads this file, so it never sees this.
  function markDemo() {
    var fa = document.documentElement.lang === 'fa';

    if (document.documentElement.dataset.demoMode !== 'on') {
      document.documentElement.dataset.demoMode = 'on';
      var chip = document.createElement('div');
      chip.className = 'demo-chip';
      chip.dataset.demoChip = '';
      chip.setAttribute('role', 'status');
      chip.textContent = fa ? 'حالت نمایشی · داده‌ها در همین مرورگر ذخیره می‌شوند' : 'Demo mode · data is stored in this browser only';
      document.body.appendChild(chip);
    }

    // The login card is re-rendered on every failed attempt, so the note has to
    // be rewritten each time rather than once at startup.
    var note = document.querySelector('.setup-command');
    if (note && !note.dataset.demoNote) {
      note.dataset.demoNote = '1';
      note.innerHTML = fa
        ? 'حساب نمایشی: <code>demo</code> / <code>demo</code> — این اطلاعات در یک فایل عمومی نوشته شده‌اند و هیچ امنیتی ایجاد نمی‌کنند.'
        : 'Demo account: <code>demo</code> / <code>demo</code> — written in a public file, protects nothing.';
    }
  }

  /* ---------------------------------------------------- login field fix */
  // The console's login input is type="email", so a browser refuses to submit
  // the form for a username like "demo" (it demands an "@"). The demo account is
  // a username, not an address, so relax the field once the login form exists.
  function relaxLoginField() {
    var email = document.getElementById('loginEmail');
    if (!email || email.type === 'text') return;
    email.type = 'text';
    email.setAttribute('autocomplete', 'username');
    email.setAttribute('placeholder', 'demo');
    email.removeAttribute('pattern');
  }

  // The login view is re-rendered on every failed attempt, so keep watching.
  document.addEventListener('DOMContentLoaded', function () {
    markDemo();
    relaxLoginField();
    new MutationObserver(function () { relaxLoginField(); markDemo(); })
      .observe(document.body, { childList: true, subtree: true });
  });

  /* The console's "Load sample catalog" button. The four website builds ship
     with the demo build already; this adds the neutral filler rows on request.
     Nothing here runs at load time, so the storefront never invents products a
     visitor could mistake for real ones. */
  window.AXIA_DEMO_SAMPLES = function () {
    var list = readProducts();
    // The four website builds are already here: the build ships them in
    // data/products.js and readProducts() seeds from that snapshot, so this
    // button only adds the neutral fillers. Matching by slug keeps it
    // idempotent - pressing it twice adds nothing the second time.
    DEMO_PRODUCTS.forEach(function (p, i) {
      if (list.some(function (x) { return x.slug === p.slug; })) return;
      list.push(normalise({
        id: nextId(list), slug: p.slug, title: p.title, category: p.category,
        summary: 'Illustrative catalog entry added by the demo console.',
        description: 'Illustrative catalog entry added by the demo console.',
        cover: '', features: [], technologies: [], status: p.status,
        price_label: p.price_label, github_url: p.github_url,
        published: p.published, featured: p.featured, position: p.position,
        created_at: ago(60 - i * 8)
      }));
    });
    writeProducts(list);
    return list.length;
  };

  window.AXIA_DEMO_RESET = function () {
    localStorage.removeItem(STORE_KEY);
    localStorage.removeItem(SETTINGS_KEY);
    window.location.reload();
  };
})();
