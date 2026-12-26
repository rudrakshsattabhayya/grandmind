/* Finding the mistakes in new games. No browser parts, so it can be tested with Node.
   The numbers follow the coach's own rules (references/method.md). */
(root => {
const node = typeof module !== 'undefined';
const GM = node ? require('./core.js') : root.GM, {Chess} = node ? new Function(require('fs').readFileSync(__dirname + '/vendor/chess.js', 'utf8') + ';return ChessJS')() : root.ChessJS;
const VAL = {p: 1, n: 3, b: 3, r: 5, q: 9, k: 0};

const wp = cp => { cp = Math.max(-1500, Math.min(1500, cp)); return 50 + 50 * (2 / (1 + Math.exp(-0.00368208 * cp)) - 1); };
const acc = drop => Math.max(0, Math.min(100, 103.1668 * Math.exp(-0.04354 * drop) - 3.1669));
const headers = pgn => Object.fromEntries([...pgn.matchAll(/^\[(\w+) "(.*)"\]\s*$/gm)].map(m => [m[1], m[2]]));
const split = txt => txt.replace(/\r\n/g, '\n').split(/^(?=\[Event )/m).map(s => s.trim()).filter(s => s.startsWith('[Event '));
const played = h => `${(h.UTCDate || h.Date || '0000.00.00').replace(/-/g, '.')} ${h.UTCTime || '00:00:00'}`;
const link = h => h.Link || (/^http/.test(h.Site || '') ? h.Site : '');
const hash = s => { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return (h >>> 0).toString(16).padStart(8, '0'); };

/* The two sites draw the lines between formats differently. */
function format(tc, site) {
  const m = /^(\d+)(?:\+(\d+))?$/.exec(tc || ''); if (!m) return 'daily';
  const t = +m[1] + 40 * +(m[2] || 0), [bz, rp] = site === 'lichess' ? [480, 1500] : [600, Infinity];
  return t < 180 ? 'bullet' : t < bz ? 'blitz' : t < rp ? 'rapid' : 'classical';
}
/* Finished standard games by this account, in these formats, newer than `after` and not analysed yet; newest first. */
function pick(pgns, {site, user, formats, after = '', seen = []}) {
  const me = user.toLowerCase(), old = new Set(seen);
  return pgns.map(pgn => ({pgn, h: headers(pgn)})).filter(({h}) => {
    if (!/^(1-0|0-1|1\/2-1\/2)$/.test(h.Result || '') || h.FEN || h.SetUp === '1' || (h.Variant && h.Variant !== 'Standard')) return false;
    return [h.White, h.Black].some(n => (n || '').toLowerCase() === me) && formats.includes(format(h.TimeControl, site)) && played(h) > after && !old.has(link(h));
  }).map(g => ({...g, site, user, at: played(g.h), link: link(g.h), format: format(g.h.TimeControl, site)})).sort((a, b) => a.at < b.at ? 1 : -1);
}

const material = (c, me) => c.board().flat().reduce((s, p) => s + (p ? (p.color === me ? 1 : -1) * VAL[p.type] : 0), 0);
const move = (c, u) => { try { return c.move({from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4]}); } catch { return null; } };
/* A line in notation, and what it does to `me`'s material. */
function follow(fen, ucis, me, max = 8, show = 3) {
  const c = new Chess(fen), m0 = material(c, me), out = [];
  for (const [k, u] of ucis.slice(0, max).entries()) {
    const n = c.moveNumber(), w = c.turn() === 'w', m = move(c, u); if (!m) break;
    if (k < show) out.push((w ? `${n}. ` : k ? '' : `${n}... `) + m.san);
  }
  return {line: out.join(' '), gain: c.isCheckmate() ? 0 : material(c, me) - m0};
}
/* One entry of an item's move table, from the engine's view of the position after the move (score for the side to move). */
function entry(fen, uci, after, me) {
  const c = new Chess(fen), m = move(c, uci); if (!m) return null;
  if (c.isCheckmate()) return [m.san, 9999, null, '', 0];
  if (c.isGameOver()) return [m.san, 0, null, '', 0];
  const cp = Math.abs(after.cp) >= 9000 ? -Math.sign(after.cp) * (Math.abs(after.cp) - (after.cp < 0 ? 1 : 0)) : -after.cp, f = follow(c.fen(), after.pv, me);
  return [m.san, cp, after.pv[0] || null, f.line, f.gain];
}
const legal = fen => new Chess(fen).moves({verbose: true}).map(m => m.lan ?? m.from + m.to + (m.promotion || ''));
const good = (cp, best) => wp(cp) >= wp(best) - 6 && !(best >= 9000 && cp < 9000);
const pgnLine = (fen, better, bad, notes) => {
  const run = (ucis, col, note) => { const c = new Chess(fen), o = []; ucis.slice(0, 6).every((u, k) => { const n = c.moveNumber(), w = c.turn() === 'w', m = move(c, u); if (!m) return false;
    o.push(`${w ? n + '.' : n + '...'} ${m.san} {[%cal ${k % 2 ? 'Y' : col}${u.slice(0, 4)}]${k ? '' : ' ' + note}}`); return true; }); return o; };
  const a = run(better, 'G', notes[0]), b = run(bad, 'R', notes[1]);
  return `[Event "Your latest games"]\n[SetUp "1"]\n[FEN "${fen}"]\n[Result "*"]\n\n${a[0] || ''} ${b.length ? `(${b.join(' ')})` : ''} ${a.slice(1).join(' ')} *`;
};

const LOST = [[8, 'the queen'], [5, 'a rook'], [3, 'a piece'], [2, 'two pawns'], [1, 'a pawn']];
function headline(san, best, now, gain, gift) {
  if (now <= -9000) return `${san} allowed checkmate`;
  if (best >= 9000) return `${san} missed a forced checkmate`;
  const l = LOST.find(x => -gain >= x[0]);
  if (l && -gain >= 2) return `${san} lost ${l[1]}`;
  if (gift) return `${san} let their mistake go`;
  return wp(best) >= 60 ? `${san} gave the advantage away` : `${san} turned the game against you`;
}

/* evaluate(fen, {nodes|depth}) -> {cp (for the side to move), pv: [uci]}. Returns {game, items}. */
async function analyse(g, evaluate, {max = 3, stopped = () => false} = {}) {
  const c = new Chess(); c.loadPgn(g.pgn.replace(/\{[^}]*\}/g, '')); const H = c.history({verbose: true}), white = g.h.White.toLowerCase() === g.user.toLowerCase(), me = white ? 'w' : 'b';
  const fens = [H[0]?.before, ...H.map(m => m.after)].filter(Boolean); if (H.length < 2) return {game: null, items: []};
  const E = await Promise.all(fens.map(async f => { if (stopped()) return null; const p = new Chess(f); return p.isCheckmate() ? {cp: -10000, pv: []} : p.isGameOver() ? {cp: 0, pv: []} : evaluate(f, {nodes: 10000}); }));
  if (E.includes(null) || stopped()) return null;
  const mine = k => (fens[k].split(' ')[1] === me ? 1 : -1) * E[k].cp, uci = m => m.lan ?? m.from + m.to + (m.promotion || '');
  let sum = 0, n = 0, blunders = 0; const bad = [];
  H.forEach((m, k) => { if (m.color !== me) return; const a = wp(mine(k)), b = wp(mine(k + 1)), drop = Math.max(0, a - b), prev = k ? wp(mine(k - 1)) : 50;
    sum += acc(drop); n++; if (drop >= 20) blunders++; if (drop >= 15 && a >= 20) bad.push({k, drop, gift: a - prev >= 20 && a >= 60}); });
  const items = [], gi = {opp: white ? g.h.Black : g.h.White, date: GM.nice(g.at), link: g.link}, res = g.h.Result === '1/2-1/2' ? 'draw' : (g.h.Result === '1-0') === white ? 'win' : 'loss';
  for (const {k, gift} of bad.sort((x, y) => y.drop - x.drop)) {
    if (items.length >= max || stopped()) break;
    const fen = fens[k], u = uci(H[k]), A = await evaluate(fen, {depth: 15}), B = await evaluate(fens[k + 1], {depth: 15}); if (!A.pv.length) continue;
    const sol = A.pv[0], bad_ = entry(fen, u, B, me), ok = entry(fen, sol, await evaluate(after(fen, sol), {depth: 14}), me);
    if (!bad_ || !ok || sol === u || wp(A.cp) - wp(bad_[1]) < 15) continue;                       // a closer look says it was fine
    ok[1] = A.cp; const no = new Chess(fen).moveNumber(), dot = me === 'w' ? '.' : '...', best = follow(fen, A.pv, me, 8, 4), title = headline(bad_[0], A.cp, bad_[1], bad_[4], gift);
    const it = {id: `new-${hash(g.link || g.at)}-${k}`, kind: 'fresh', fen, me, last: k ? uci(H[k - 1]) : null, played: u, sol, ok: [sol], moves: {[u]: bad_, [sol]: ok}, sk: [], title, ply: k, g: {...gi, no}};
    it.text = `You played ${no}${dot}${bad_[0]}. ${GM.whyWrong(it, u)} ${ok[0]} was the move${best.line.includes(' ', 5) ? `: ${best.line}` : ''} (${GM.score(A.cp)}).`;
    it.pgn = pgnLine(fen, A.pv, [u, ...B.pv], [`The better move (${GM.score(A.cp)}).`, `Your move in the game (${GM.score(bad_[1])}).`]);
    items.push(it);
  }
  items.sort((a, b) => a.ply - b.ply);
  return {game: {link: g.link, at: g.at, ...gi, site: g.site, format: g.format, result: res, acc: Math.round(sum / n), blunders, moves: n, color: me, items: items.map(i => i.id)}, items};
}
/* The move that leads from one position to the next, in notation, or null if they aren't neighbours. */
function stepFrom(a, b) { const key = f => f.split(' ').slice(0, 2).join(' '), m = new Chess(a).moves({verbose: true}).find(m => key(m.after) === key(b)); return m ? m.san : null; }
const after = (fen, u) => { const c = new Chess(fen); move(c, u); return c.fen(); };

const api = {wp, acc, headers, split, format, pick, follow, entry, legal, good, after, stepFrom, analyse, hash, played};
if (node) module.exports = api; else root.GAMES = api;
})(typeof self !== 'undefined' ? self : this);
