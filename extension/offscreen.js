/* Stockfish, and the analysis of new games. A hidden page of the extension, because a service worker can't start an engine. */
const SIZE = Math.max(1, Math.min(3, (navigator.hardwareConcurrency || 2) - 1));
const urgent = [], batch = [], pool = [];       // moves on the lesson board go ahead of games

function engine() {
  const w = new Worker('vendor/stockfish-19-lite-single.js'); let job = null, best = null;
  const self = {busy: true, run(j) { job = j; best = {cp: 0, pv: []}; self.busy = true; w.postMessage('position fen ' + j.fen); w.postMessage(j.nodes ? `go nodes ${j.nodes}` : `go depth ${j.depth || 14} movetime ${j.movetime || 2500}`); }};
  w.onmessage = e => {
    const s = String(e.data);
    if (s.startsWith('info') && s.includes(' pv ') && !/ (upper|lower)bound /.test(s)) {
      const m = s.match(/ score (cp|mate) (-?\d+)/); if (m) best = {cp: m[1] === 'cp' ? +m[2] : Math.sign(+m[2] || -1) * (10000 - Math.abs(m[2])), pv: s.split(' pv ')[1].trim().split(' '), depth: +(s.match(/ depth (\d+)/) || [])[1]};
    } else if (s.startsWith('bestmove')) { const j = job; job = null; self.busy = false; if (!best.pv.length && !/\(none\)/.test(s)) best.pv = [s.split(' ')[1]]; j.done(best); next(); }
    else if (s === 'readyok' && !job) { self.busy = false; next(); }
  };
  w.onerror = () => { const j = job; job = null; pool.splice(pool.indexOf(self), 1); j?.fail(new Error('The engine stopped')); next(); };
  for (const c of ['uci', 'setoption name Hash value 16', 'isready']) w.postMessage(c);
  return self;
}
function next() {
  if (!pool.length) pool.push(engine());
  for (const e of pool) { if (e.busy) continue; const j = urgent.shift() || batch.shift(); if (!j) return; e.run(j); }
  if (batch.length && pool.length < SIZE) pool.push(engine());
}
const ask = (fen, opt, q = batch) => new Promise((done, fail) => { q.push({fen, ...opt, done, fail}); next(); });

/* ---------- new games ---------- */
const report = m => chrome.runtime.sendMessage({to: 'sw', type: 'report', ...m}).catch(() => {});
async function get(url, accept) {
  const r = await fetch(url, {headers: accept ? {Accept: accept} : {}});
  if (r.status === 429) throw new Error('The site asks for a pause. Try again in a minute.');
  if (!r.ok) throw new Error(r.status === 404 ? 'That account was not found.' : `${new URL(url).host} answered ${r.status}. Try again later.`);
  return r;
}
async function download({site, user, formats, after, count}) {
  if (site === 'lichess') {
    const p = new URLSearchParams({max: Math.min(count * 2, 200), perfType: formats.join(','), clocks: 'false', opening: 'true', tags: 'true'});
    if (after) p.set('since', Date.parse(after.replace(/\./g, '-').replace(' ', 'T') + 'Z'));
    return GAMES.split(await (await get(`https://lichess.org/api/games/user/${encodeURIComponent(user)}?${p}`, 'application/x-chess-pgn')).text());
  }
  const months = (await (await get(`https://api.chess.com/pub/player/${encodeURIComponent(user.toLowerCase())}/games/archives`)).json()).archives.reverse(), out = [];
  for (const u of months) {
    if (after && u.slice(-7).replace('/', '.') < after.slice(0, 7)) break;
    out.push(...(await (await get(u)).json()).games.filter(g => g.rules === 'chess' && g.pgn).map(g => g.pgn));
    if (GAMES.pick(out, {site, user, formats, after}).length >= count) break;
  }
  return out;
}
let run = null;
async function games({accounts, formats, through = {}, count, seen}) {
  const me = run = {stop: false}, stopped = () => me.stop;
  try {
    await report({job: {state: 'running', text: 'Looking for new games\u2026', done: 0, total: 0}}); let list = [];
    for (const a of accounts) { const i = a.indexOf(':'), site = a.slice(0, i), user = a.slice(i + 1), o = {site, user, formats, after: through[a.toLowerCase()] || '', count, seen}; list.push(...GAMES.pick(await download(o), o)); }
    list = list.sort((a, b) => a.at < b.at ? 1 : -1).slice(0, count);
    if (!list.length) return report({job: {state: 'done', text: 'No new finished games since your last analysis.', done: 0, total: 0}});
    let n = 0, skipped = 0;
    for (const g of list) {
      if (stopped()) break;
      await report({job: {state: 'running', text: `Analysing game ${n + 1} of ${list.length}\u2026`, done: n, total: list.length}});
      let r; try { r = await GAMES.analyse(g, (f, o) => stopped() ? null : ask(f, o), {stopped}); } catch (e) { console.error(e); skipped++; n++; continue; }
      if (!r) break; n++; if (r.game) await report({result: r});
    }
    report({job: {state: 'done', text: me.stop ? `Stopped after ${n} of ${list.length} games.` : `${n - skipped} new games analysed.` + (skipped ? ` ${skipped} could not be read.` : ''), done: n, total: list.length}});
  } catch (e) { report({job: {state: 'error', text: e instanceof TypeError ? 'Could not reach the chess sites. Check your connection.' : e.message}}); }
  finally { if (run === me) run = null; batch.length = 0; }
}
chrome.runtime.onMessage.addListener((m, _, reply) => {
  if (m.to !== 'offscreen') return;
  if (m.type === 'eval') { ask(m.fen, {depth: m.depth, movetime: m.movetime}, urgent).then(reply, e => reply({error: e.message})); return true; }
  if (m.type === 'games') { if (!run) games(m); reply(!0); }
  if (m.type === 'stop') { if (run) { run.stop = true; for (const j of batch.splice(0)) j.done(null); } reply(!!run); }
  if (m.type === 'busy') reply(!!run);
});
