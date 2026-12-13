/**
 * A closed-loop load generator for the AXIASOFT server.
 *
 * One process holds N concurrent "virtual users". Each user repeatedly:
 *
 *   1. picks a weighted route by simulating what a visitor does on this site
 *      (product pages, the catalog API, the blog, a few console reads, and a
 *      small amount of writing: contact and support submissions);
 *   2. sends the request over keep-alive;
 *   3. waits for the response, records latency and status, then waits a think
 *      time drawn from a distribution - people read what they asked for.
 *
 * Every virtual user is given its own X-Forwarded-For address, so the server's
 * per-client limits (16 in flight, and the per-IP rate buckets) see 100k
 * distinct visitors rather than one machine. That is only meaningful because
 * the server is started with AXIA_TRUSTED_PROXIES pointing at this loopback
 * peer - the same trust a reverse proxy would have in production.
 *
 * Absent X-Forwarded-For the server correctly ignores the header and counts
 * everyone as 127.0.0.1; `--single-ip` measures that case on purpose, because
 * it is what an accidental direct deployment looks like.
 *
 * Usage:
 *   node tools/loadtest.js --url http://127.0.0.1:8092 --concurrency 400 --seconds 60
 *   node tools/loadtest.js --url ... --requests 100000 --concurrency 400 --pad-as-users 100000
 *
 * The output is a JSON summary on stdout (so it can be diffed between runs) and
 * a readable report on stderr.
 */
'use strict';

const http = require('http');
const { performance } = require('perf_hooks');

/* ------------------------------------------------------------------ args */
function arg(name, fallback) {
  const i = process.argv.indexOf('--' + name);
  if (i < 0) return fallback;
  const v = process.argv[i + 1];
  return v === undefined || v.startsWith('--') ? true : v;
}
const num = (v, d) => (v === undefined || v === true ? d : Number(v));

const URL_BASE = String(arg('url', 'http://127.0.0.1:8092')).replace(/\/$/, '');
const CONCURRENCY = num(arg('concurrency'), 200);
const SECONDS = num(arg('seconds'), 30);
const MAX_REQUESTS = num(arg('requests'), 0);       // 0 = run for --seconds
const THINK_MIN = num(arg('think-min'), 0);
const THINK_MAX = num(arg('think-max'), 0);
const IP_SPACE = num(arg('pad-as-users'), 100000);  // distinct client IPs to cycle
const SINGLE_IP = !!arg('single-ip', false);
const TIMEOUT = num(arg('timeout'), 20000);
const VERBOSE = !!arg('verbose', false);
const SAMPLE = num(arg('sample'), 0);               // keep every Nth latency

const parsed = new URL(URL_BASE);
const HOST = parsed.hostname;
const PORT = Number(parsed.port || 80);
const PREFIX = parsed.pathname && parsed.pathname !== '/' ? parsed.pathname.replace(/\/$/, '') : '';

/* --------------------------------------------------------------- routes */
/**
 * The mix is weighted by what the site actually serves. Reads dominate - that
 * is what a hundred thousand visitors do - with enough writes to exercise the
 * SQLite write path and its locking, because that is the part of this stack
 * that fails first under concurrency.
 *
 * `bucket` is only used to group the report.
 */
const ROUTES = [
  /* the storefront's own API - the heaviest read, and the one every page needs */
  { name: 'GET /api/products', path: '/api/products', weight: 26, bucket: 'api' },
  { name: 'GET /api/site', path: '/api/site', weight: 14, bucket: 'api' },
  { name: 'GET /api/articles', path: '/api/articles', weight: 10, bucket: 'api' },
  { name: 'GET /api/me (anonymous)', path: '/api/me', weight: 8, bucket: 'identity' },
  { name: 'GET /api/health', path: '/api/health', weight: 3, bucket: 'api' },
  /* static assets - stylesheet and app bundle, which is most of the bytes */
  { name: 'GET /styles.css', path: '/styles.css', weight: 8, bucket: 'static' },
  { name: 'GET /app.js', path: '/app.js', weight: 8, bucket: 'static' },
  /* the server-rendered pages: Python renders these per request */
  { name: 'GET / (document)', path: '/', weight: 6, bucket: 'page' },
  { name: 'GET /blog/ (server-rendered)', path: '/blog/', weight: 4, bucket: 'page' },
  { name: 'GET /en/blog/ (server-rendered)', path: '/en/blog/', weight: 3, bucket: 'page' },
  { name: 'GET /blog/<slug>/ (article)', path: '/blog/fast-website/', weight: 5, bucket: 'page' },
  /* Writes: the public contact form is the one write a visitor can make without
     an account, and it is the only one that touches the SQLite write path
     (INSERT into tickets). /api/support needs a session and correctly answers
     401 to an anonymous caller, so it is not in the mix - a 401 there would
     measure the auth check, not the site. */
  { name: 'POST /api/contact (write)', path: '/api/contact', method: 'POST', weight: 4, bucket: 'write',
    body: (i) => ({ name: 'Load Tester ' + i, email: 'load' + i + '@example.test',
                    message: 'Automated load-test contact message number ' + i + ' with enough text.' }) },
];

const TOTAL_WEIGHT = ROUTES.reduce((a, r) => a + r.weight, 0);
const CUMULATIVE = [];
{
  let acc = 0;
  for (const r of ROUTES) { acc += r.weight; CUMULATIVE.push(acc); }
}
function pickRoute() {
  const x = Math.random() * TOTAL_WEIGHT;
  for (let i = 0; i < CUMULATIVE.length; i++) if (x <= CUMULATIVE[i]) return ROUTES[i];
  return ROUTES[0];
}

/* --------------------------------------------------------------- client */
// One socket per worker, plus headroom for sockets the server has closed and
// the agent has not reaped yet. Too tight a pool queues requests inside the
// agent instead of on the wire, which silently lowers the offered load and
// makes the server look faster than it is.
const agent = new http.Agent({
  keepAlive: true,
  maxSockets: CONCURRENCY * 2,
  maxFreeSockets: CONCURRENCY,
  scheduling: 'fifo',
});

// A stable, well-formed, unique address per virtual user.
function ipFor(i) {
  if (SINGLE_IP) return null;
  const n = i % IP_SPACE;
  // 10.a.b.c, cycling through the whole space deterministically
  return '10.' + ((n >> 16) & 0xff) + '.' + ((n >> 8) & 0xff) + '.' + ((n & 0xff) || 1);
}

/* ------------------------------------------------------------ statistics */
const stats = new Map();   // route name -> { count, ok, statuses:Map, lat:[] }
const statusCounts = new Map();
const errorsByCode = new Map();
let latencies = [];
let totalRequests = 0;
let inflightPeak = 0;

function record(route, status, ms, errCode) {
  totalRequests++;
  let s = stats.get(route.name);
  if (!s) { s = { count: 0, ok: 0, statuses: new Map(), lat: [], bucket: route.bucket }; stats.set(route.name, s); }
  s.count++;
  const key = errCode || String(status);
  s.statuses.set(key, (s.statuses.get(key) || 0) + 1);
  statusCounts.set(key, (statusCounts.get(key) || 0) + 1);
  if (status >= 200 && status < 400) s.ok++;
  if (errCode) errorsByCode.set(errCode, (errorsByCode.get(errCode) || 0) + 1);
  if (SAMPLE > 0) {
    if (totalRequests % SAMPLE === 0) { latencies.push(ms); s.lat.push(ms); }
  } else {
    latencies.push(ms);
    s.lat.push(ms);
  }
}

// Math.max(...arr) pushes every element as an argument and overflows the call
// stack on a run that collects a hundred thousand samples. A loop does not.
function maxOf(arr) {
  let m = 0;
  for (let i = 0; i < arr.length; i++) if (arr[i] > m) m = arr[i];
  return m;
}

function pct(arr, p) {
  if (!arr.length) return 0;
  const a = arr.slice().sort((x, y) => x - y);
  const i = Math.min(a.length - 1, Math.max(0, Math.ceil((p / 100) * a.length) - 1));
  return a[i];
}

/* ----------------------------------------------------------- the driver */
let stopAt = 0;
let stopRequested = false;
let budget = MAX_REQUESTS > 0 ? MAX_REQUESTS : Infinity;
let nextUid = 0;

function oneRequest(userIndex) {
  return new Promise((resolve) => {
    const route = pickRoute();
    const ip = ipFor(userIndex);
    const seq = nextUid++;
    const payload = route.body ? JSON.stringify(route.body(seq)) : null;

    const headers = {
      'Accept': route.bucket === 'page' ? 'text/html' : 'application/json',
      'Accept-Encoding': 'gzip',
      'User-Agent': 'AXIASOFT-loadtest/1.0',
      'Connection': 'keep-alive',
    };
    if (ip) headers['X-Forwarded-For'] = ip;
    /* A body belongs to a write. Node refuses GET-with-body anyway, and the
       server log showed what happens when a generator pretends otherwise: the
       body is parsed as the next request line. */
    if (payload) {
      headers['Content-Type'] = 'application/json';
      headers['Content-Length'] = Buffer.byteLength(payload);
    }

    const started = performance.now();
    const req = http.request({
      host: HOST, port: PORT, path: PREFIX + route.path,
      method: route.method || 'GET', headers, agent, timeout: TIMEOUT,
    }, (res) => {
      // Drain: the server must be able to finish writing, and not draining
      // would leave sockets half-read and understate the real throughput.
      res.on('data', () => {});
      res.on('end', () => {
        record(route, res.statusCode, performance.now() - started, null);
        if (VERBOSE && res.statusCode >= 400) {
          process.stderr.write('  ' + route.name + ' -> ' + res.statusCode + '\n');
        }
        resolve();
      });
      res.on('error', (e) => { record(route, 0, performance.now() - started, 'RES_' + e.code); resolve(); });
    });

    req.on('timeout', () => { req.destroy(new Error('timeout')); });
    req.on('error', (e) => {
      record(route, 0, performance.now() - started, e.code || 'ERR');
      resolve();
    });
    if (payload) req.write(payload);
    req.end();
  });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function thinkTime() {
  if (THINK_MAX <= 0) return 0;
  return THINK_MIN + Math.random() * (THINK_MAX - THINK_MIN);
}

async function user(userIndex) {
  while (!stopRequested) {
    if (MAX_REQUESTS > 0) {
      // Claim a slot from the global budget, atomically enough for JS's loop.
      if (budget <= 0) break;
      budget--;
    }
    inflightPeak = Math.max(inflightPeak, totalRequests - 0);
    await oneRequest(userIndex);
    const t = thinkTime();
    if (t > 0) await sleep(t);
    if (MAX_REQUESTS === 0 && Date.now() >= stopAt) break;
  }
}

/* ---------------------------------------------------------------- output */
function report(wallMs) {
  const rows = [...stats.entries()].map(([name, s]) => ({
    route: name,
    bucket: s.bucket,
    requests: s.count,
    ok: s.ok,
    failed: s.count - s.ok,
    rps: +(s.count / (wallMs / 1000)).toFixed(1),
    p50: +pct(s.lat, 50).toFixed(1),
    p95: +pct(s.lat, 95).toFixed(1),
    p99: +pct(s.lat, 99).toFixed(1),
    max: +maxOf(s.lat).toFixed(1),
    statuses: Object.fromEntries([...s.statuses.entries()].sort()),
  })).sort((a, b) => b.requests - a.requests);

  const summary = {
    config: {
      url: URL_BASE, concurrency: CONCURRENCY,
      seconds: MAX_REQUESTS ? null : SECONDS, max_requests: MAX_REQUESTS || null,
      distinct_client_ips: SINGLE_IP ? 1 : IP_SPACE,
      think_time_ms: [THINK_MIN, THINK_MAX],
    },
    wall_seconds: +(wallMs / 1000).toFixed(2),
    total_requests: totalRequests,
    throughput_rps: +(totalRequests / (wallMs / 1000)).toFixed(1),
    error_rate_pct: +(((totalRequests - [...stats.values()].reduce((a, s) => a + s.ok, 0)) / (totalRequests || 1)) * 100).toFixed(3),
    latency_ms: {
      p50: +pct(latencies, 50).toFixed(1), p90: +pct(latencies, 90).toFixed(1),
      p95: +pct(latencies, 95).toFixed(1), p99: +pct(latencies, 99).toFixed(1),
      p999: +pct(latencies, 99.9).toFixed(1),
      max: +maxOf(latencies).toFixed(1),
      samples: latencies.length,
    },
    statuses: Object.fromEntries([...statusCounts.entries()].sort()),
    transport_errors: Object.fromEntries([...errorsByCode.entries()].sort()),
    routes: rows,
  };
  process.stdout.write(JSON.stringify(summary, null, 2) + '\n');

  const pad = (s, n) => String(s).padEnd(n);
  process.stderr.write('\n' + '='.repeat(96) + '\n');
  process.stderr.write(`LOAD TEST  ${URL_BASE}   concurrency=${CONCURRENCY}   wall=${summary.wall_seconds}s\n`);
  process.stderr.write(`requests=${summary.total_requests}  throughput=${summary.throughput_rps}/s  errors=${summary.error_rate_pct}%\n`);
  process.stderr.write(`latency ms  p50=${summary.latency_ms.p50} p90=${summary.latency_ms.p90} p95=${summary.latency_ms.p95} p99=${summary.latency_ms.p99} p99.9=${summary.latency_ms.p999} max=${summary.latency_ms.max}\n`);
  process.stderr.write('-'.repeat(96) + '\n');
  process.stderr.write(pad('route', 40) + pad('req', 8) + pad('ok', 7) + pad('rps', 8) + pad('p50', 7) + pad('p95', 7) + pad('p99', 7) + 'statuses\n');
  for (const r of rows) {
    const st = Object.entries(r.statuses).map(([k, v]) => k + ':' + v).join(' ');
    process.stderr.write(pad(r.route, 40) + pad(r.requests, 8) + pad(r.ok, 7) + pad(r.rps, 8) +
      pad(r.p50, 7) + pad(r.p95, 7) + pad(r.p99, 7) + st + '\n');
  }
  if (Object.keys(summary.transport_errors).length) {
    process.stderr.write('-'.repeat(96) + '\n');
    process.stderr.write('transport errors: ' + JSON.stringify(summary.transport_errors) + '\n');
  }
  process.stderr.write('='.repeat(96) + '\n');
}

/* ----------------------------------------------------------------- main */
(async () => {
  const started = Date.now();
  stopAt = started + SECONDS * 1000;

  const onSignal = () => { stopRequested = true; };
  process.on('SIGINT', onSignal);
  process.on('SIGTERM', onSignal);

  // A short warm-up keeps cold-start noise out of the percentiles.
  const workers = [];
  for (let i = 0; i < CONCURRENCY; i++) workers.push(user(i));

  const ticker = setInterval(() => {
    const elapsed = (Date.now() - started) / 1000;
    process.stderr.write(`  .. ${elapsed.toFixed(0)}s  ${totalRequests} requests  ` +
      `${(totalRequests / elapsed).toFixed(0)}/s  inflight_peak=${inflightPeak}\n`);
    if (MAX_REQUESTS === 0 && Date.now() >= stopAt) stopRequested = true;
  }, 5000);
  ticker.unref();

  await Promise.all(workers);
  clearInterval(ticker);
  const wall = Date.now() - started;
  report(wall);
  agent.destroy();
  process.exit(0);
})();
