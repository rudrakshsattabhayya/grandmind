/* Keeps the lessons, progress and new games, and passes messages between the coach page, Lichess and the engine. */
importScripts('core.js');
const store = chrome.storage.local;
let chain = Promise.resolve();
const locked = fn => { const p = chain.then(fn); chain = p.catch(() => {}); return p; };        // one change at a time

let making = null;
async function engine(msg) {
  if (!await chrome.offscreen.hasDocument()) { making ??= chrome.offscreen.createDocument({url: 'offscreen.html', reasons: ['WORKERS'], justification: 'Runs the Stockfish chess engine.'}).finally(() => { making = null; }); await making; }
  return chrome.runtime.sendMessage({...msg, to: 'offscreen'});
}
const progress = state => locked(async () => { const s = GM.merge((await store.get('state')).state, state); await store.set({state: s}); return s; });

const handle = {
  /* The coach page sends its current lessons every time it opens. */
  lessons: m => locked(async () => {
    if (!GM.valid(m.data)) return {error: 'not a lesson file'};
    const {fresh = {games: [], items: []}} = await store.get('fresh'), th = m.data.through || {};
    const games = fresh.games.filter(g => g.at > (th[g.account] || '')), keep = new Set(games.flatMap(g => g.items));     // older ones are now part of the coach's own analysis
    await store.set({data: m.data, page: m.page, fresh: {games, items: fresh.items.filter(i => keep.has(i.id))}}); return {ok: true};
  }),
  progress: m => progress(m.state),
  queue: m => store.set({queue: m.ids}),
  eval: m => engine({type: 'eval', fen: m.fen, depth: m.depth, movetime: m.movetime}),
  stop: async () => await chrome.offscreen.hasDocument() ? engine({type: 'stop'}) : false,
  analyse: async m => {
    const {data, fresh} = await store.get(['data', 'fresh']), ok = ['bullet', 'blitz', 'rapid', 'classical'];
    const formats = (m.formats || []).filter(f => ok.includes(f)), accounts = (data?.accounts || []).filter(a => /^(chess\.com|lichess):[\w-]+$/.test(a));
    if (!accounts.length || !formats.length) return {error: 'Choose at least one time format.'};
    return engine({type: 'games', accounts, formats, through: data.through || {}, count: Math.max(1, Math.min(100, +m.count || 10)), seen: (fresh?.games || []).map(g => g.link)});
  },
  /* A job that was running when the browser closed isn't running any more. */
  check: async () => { const {job} = await store.get('job'); if (job?.state === 'running' && !(await chrome.offscreen.hasDocument() && await engine({type: 'busy'}))) await store.set({job: {state: 'done', text: 'The last analysis was interrupted. Start it again to continue.'}}); return true; },
  report: m => locked(async () => {
    if (m.job) await store.set({job: m.job});
    if (m.result) { const {fresh = {games: [], items: []}, data} = await store.get(['fresh', 'data']), g = m.result.game;
      g.account = (data.accounts.find(a => a.toLowerCase().startsWith(g.site + ':')) || '').toLowerCase();
      if (fresh.games.some(x => x.link === g.link)) return;
      const games = [g, ...fresh.games].sort((a, b) => a.at < b.at ? 1 : -1).slice(0, 200), by = Object.fromEntries([...m.result.items, ...fresh.items].map(i => [i.id, i]));
      await store.set({fresh: {games, items: games.flatMap(x => x.items).map(i => by[i]).filter(Boolean)}}); }      // in the order the page shows them
  }),
};
/* A coach page on the person's own domain: once they allow that one site, the bridge runs there too. */
const own = async () => (await chrome.permissions.getAll()).origins.filter(o => /^https:\/\/[^*/]+\/\*$/.test(o) && !/\/\/(api\.chess\.com|lichess\.org)\//.test(o));
const register = () => locked(async () => {
  const matches = await own(), id = 'own-domain', old = await chrome.scripting.getRegisteredContentScripts({ids: [id]});
  if (old.length) await chrome.scripting.unregisterContentScripts({ids: [id]});
  if (matches.length) await chrome.scripting.registerContentScripts([{id, matches, js: ['bridge.js'], runAt: 'document_idle'}]);
});
chrome.runtime.onInstalled.addListener(register); chrome.runtime.onStartup.addListener(register); chrome.permissions.onRemoved.addListener(register);
chrome.permissions.onAdded.addListener(async p => {
  await register();
  for (const t of await chrome.tabs.query({url: p.origins || []})) chrome.scripting.executeScript({target: {tabId: t.id}, files: ['bridge.js']}).catch(() => {});
});

chrome.runtime.onMessage.addListener((m, _, reply) => {
  if (m.to === 'offscreen' || !Object.hasOwn(handle, m.type)) return;
  Promise.resolve(handle[m.type](m)).then(r => reply(r ?? null), e => reply({error: e.message})); return true;
});
