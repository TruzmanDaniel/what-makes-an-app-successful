// Node half of test_scrapers.py: tests facundoolano's google-play-scraper and app-store-scraper.
// Same rules as the Python script (see its docstring): no search/suggest, one minimal flagged call
// for robots-disallowed endpoints, >= 3 s between Play/iTunes requests and 5 s before
// apps.apple.com, reviewer identity dropped. Prints one JSON result to stdout and saves raw
// outputs to _raw/outputs/.
//
// Usage (normally called by test_scrapers.py):  node 01_data_collection/GooglePlay/existing_sources/test_scrapers_node.mjs gps-node
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const RAW = join(HERE, '_raw');
const NODE_MODULES = join(RAW, 'node', 'node_modules');
const COUNTRY = 'es';
const LANG = 'en';

const PLAY_APPS = ['com.spotify.music', 'com.duolingo', 'com.mojang.minecraftpe',
  'org.wikipedia', 'com.supercell.clashroyale', 'com.ichi2.anki'];
const IOS_APPS = [324684580, 570060128, 479516143, 324715238, 1053012308, 373493387];
const SIMILAR_PROBES_PLAY = ['com.spotify.music', 'com.ichi2.anki'];
const SIMILAR_PROBES_IOS = [324684580, 373493387];
// Decoded developer ids (see DEVELOPER_PROBES_PLAY in test_scrapers.py): Spotify by name, Supercell numeric
const DEVELOPER_PROBES_PLAY = ['Spotify AB', '6715068722362591614'];
const REVIEWER_IDENTITY_FIELDS = new Set(['userName', 'userImage', 'userUrl', 'author', 'avatar']);

const GAPS_MS = { play: 3000, itunes: 3000, 'apps.apple.com': 5000 };
const lastRequest = {};
async function pace (host) {
  const wait = GAPS_MS[host] - (Date.now() - (lastRequest[host] || 0));
  if (wait > 0) await new Promise((resolve) => setTimeout(resolve, wait));
  lastRequest[host] = Date.now();
}

function describe (value) {
  const empty = value === null || value === undefined || value === '' ||
    (Array.isArray(value) && value.length === 0) ||
    (typeof value === 'object' && value !== null && !Array.isArray(value) && Object.keys(value).length === 0);
  let example;
  if (typeof value === 'string') example = value.slice(0, 80).replace(/\n/g, ' ');
  else if (Array.isArray(value)) example = `list[${value.length}]` + (value.length ? ` e.g. ${JSON.stringify(value[0]).slice(0, 60)}` : '');
  else if (value && typeof value === 'object') example = `dict[${Object.keys(value).slice(0, 6).join(', ')}]`;
  else example = String(value).slice(0, 80);
  const type = value === null || value === undefined ? 'NoneType' : Array.isArray(value) ? 'list' : typeof value;
  return { empty, type, example };
}

function stripIdentity (item) {
  if (Array.isArray(item)) return item.map(stripIdentity);
  if (item && typeof item === 'object') {
    return Object.fromEntries(Object.entries(item)
      .filter(([key]) => !REVIEWER_IDENTITY_FIELDS.has(key))
      .map(([key, value]) => [key, stripIdentity(value)]));
  }
  return item;
}

function recorder (library) {
  const calls = [];
  const fields = [];
  async function call (fn, target, run, { robotsDisallowed = false, reviewLike = false } = {}) {
    const started = Date.now();
    const record = { library, function: fn, target: String(target), robots_disallowed: robotsDisallowed };
    let payload = null;
    try {
      payload = await run();
      if (reviewLike) payload = stripIdentity(payload);
      const items = Array.isArray(payload) ? payload : null;
      Object.assign(record, { ok: true, seconds: (Date.now() - started) / 1000, n_items: items ? items.length : null });
      const sample = items ? items[0] : payload;
      if (sample && typeof sample === 'object' && !Array.isArray(sample)) {
        fields.push({ function: fn, target: String(target), fields: Object.fromEntries(Object.entries(sample).map(([k, v]) => [k, describe(v)])) });
      }
      if (items && items.length === 0) record.note = 'returned an empty list';
    } catch (error) {
      Object.assign(record, { ok: false, seconds: (Date.now() - started) / 1000, error: `${error.name}: ${String(error.message).slice(0, 300)}` });
    }
    calls.push(record);
    if (payload !== null && payload !== undefined) {
      mkdirSync(join(RAW, 'outputs'), { recursive: true });
      writeFileSync(join(RAW, 'outputs', `${library}__${fn}__${String(target).replace(/\//g, '_')}.json`), JSON.stringify(payload, null, 1));
    }
    return payload;
  }
  const result = () => ({ library, date: new Date().toISOString().slice(0, 10), country: COUNTRY, lang: LANG, calls, fields });
  return { call, result };
}

async function testGooglePlayNode () {
  const gplay = (await import(pathToFileURL(join(NODE_MODULES, 'google-play-scraper', 'index.js')).href)).default;
  const rec = recorder('gps-node');
  for (const appId of PLAY_APPS) {
    await pace('play');
    await rec.call('app', appId, () => gplay.app({ appId, lang: LANG, country: COUNTRY }));
  }
  for (const appId of SIMILAR_PROBES_PLAY) {
    await pace('play');
    await rec.call('similar', appId, () => gplay.similar({ appId, lang: LANG, country: COUNTRY }));
  }
  for (const devId of DEVELOPER_PROBES_PLAY) {
    await pace('play');
    await rec.call('developer(num=10)', devId, () => gplay.developer({ devId, num: 10, lang: LANG, country: COUNTRY }));
  }
  await pace('play');
  await rec.call('categories', 'all', () => gplay.categories());

  const probe = PLAY_APPS[0];
  const flagged = { robotsDisallowed: true };
  await pace('play');
  await rec.call('reviews(num=3)', probe, async () => (await gplay.reviews({ appId: probe, num: 3, sort: gplay.sort.NEWEST, lang: LANG, country: COUNTRY })).data, { ...flagged, reviewLike: true });
  await pace('play');
  await rec.call('permissions', probe, () => gplay.permissions({ appId: probe, lang: LANG, country: COUNTRY }), flagged);
  await pace('play');
  await rec.call('datasafety', probe, () => gplay.datasafety({ appId: probe, lang: LANG }), flagged);
  await pace('play');
  await rec.call('list(TOP_FREE, num=5)', 'APPLICATION', () => gplay.list({ collection: gplay.collection.TOP_FREE, category: gplay.category.APPLICATION, num: 5, lang: LANG, country: COUNTRY }), flagged);
  return rec.result();
}

async function testAppStoreNode () {
  const require = createRequire(join(NODE_MODULES, 'noop.js'));
  const store = require('app-store-scraper');
  const rec = recorder('ass-node');
  let devId = null;
  for (const id of IOS_APPS) {
    await pace('itunes');
    // ratings: true adds a second request (customer-reviews histogram page) on itunes.apple.com
    const details = await rec.call('app(ratings=true)', id, () => store.app({ id, country: COUNTRY, lang: LANG, ratings: true }));
    if (id === IOS_APPS[0] && details) devId = details.developerId;
    await pace('itunes');
  }
  for (const id of SIMILAR_PROBES_IOS) {
    await pace('apps.apple.com');
    await rec.call('similar', id, () => store.similar({ id, country: COUNTRY, lang: LANG }));
  }
  if (devId) {
    await pace('itunes');
    await rec.call('developer', devId, () => store.developer({ devId, country: COUNTRY, lang: LANG }));
  }
  await pace('itunes');
  await rec.call('ratings', IOS_APPS[0], () => store.ratings({ id: IOS_APPS[0], country: COUNTRY }));
  await pace('itunes');
  await rec.call('list(TOP_FREE_IOS, num=5)', 'all', () => store.list({ collection: store.collection.TOP_FREE_IOS, num: 5, country: COUNTRY, lang: LANG }));

  const probe = IOS_APPS[0];
  const flagged = { robotsDisallowed: true };
  await pace('itunes');
  await rec.call('reviews(page=1)', probe, async () => (await store.reviews({ id: probe, country: COUNTRY, page: 1 })).slice(0, 3), { ...flagged, reviewLike: true });
  await pace('apps.apple.com');
  await rec.call('privacy', probe, () => store.privacy({ id: probe, country: COUNTRY }), flagged);
  return rec.result();
}

const TESTS = { 'gps-node': testGooglePlayNode, 'ass-node': testAppStoreNode };
const name = process.argv[2];
if (!TESTS[name]) {
  console.error(`usage: node test_scrapers_node.mjs <${Object.keys(TESTS).join('|')}>`);
  process.exit(2);
}
process.stdout.write(JSON.stringify(await TESTS[name]()));
