/* Shared logic, without any page or browser parts, so it can be tested with Node. */
(root => {
const FILES = 'abcdefgh';
const sq = s => (s.charCodeAt(1) - 49) * 8 + s.charCodeAt(0) - 97;

/* A placement is a 64-character string, a1 first, '.' for an empty square. */
function placement(fen) {
  const a = Array(64).fill('.');
  fen.split(' ')[0].split('/').forEach((row, r) => { let f = 0; for (const c of row) { if (c > '0' && c < '9') f += +c; else a[(7 - r) * 8 + f++] = c; } });
  return a.join('');
}
function play(pl, u) {
  const a = [...pl], f = sq(u.slice(0, 2)), t = sq(u.slice(2, 4)), p = a[f];
  if (p === '.') return pl;
  if (p.toLowerCase() === 'k' && Math.abs(f - t) === 2) { const rf = t > f ? f + 3 : f - 4; a[(f + t) / 2] = a[rf]; a[rf] = '.'; }
  if (p.toLowerCase() === 'p' && f % 8 !== t % 8 && a[t] === '.') a[t + (p === 'P' ? -8 : 8)] = '.';
  a[t] = u[4] ? (p === 'P' ? u[4].toUpperCase() : u[4]) : p; a[f] = '.';
  return a.join('');
}
/* What is on the board: 'start', the uci of the move just played, or null for anything else. */
function locate(item, pl) {
  const s = placement(item.fen);
  if (pl === s) return 'start';
  for (const u of item.legal || Object.keys(item.moves)) if (play(s, u) === pl) return u;
  return null;
}

const side = c => c === 'w' ? 'White' : 'Black';
const other = c => c === 'w' ? 'b' : 'w';
const LOSS = [[8, 'your queen'], [5, 'a rook'], [3, 'a piece'], [2, 'two pawns'], [1, 'a pawn']];
function fmt(cp) { if (Math.abs(cp) < 5) cp = 0; return (cp > 0 ? '+' : cp < 0 ? '\u2212' : '') + (Math.abs(cp) / 100).toFixed(1); }

/* A score in words where numbers mean nothing: +1.2, mate in 3 */
function score(cp) { const n = 10000 - Math.abs(cp); return Math.abs(cp) < 9000 ? fmt(cp) : cp > 0 ? `mate in ${n}` : n ? `you get mated in ${n}` : 'mated'; }
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const nice = s => { const [y, m, d] = s.slice(0, 10).split('.'); return `${+d} ${MON[m - 1]} ${y}`; };

/* Why a wrong move is wrong, from the engine's reply to it. */
function whyWrong(item, u) {
  const [san, cp, reply, line, gain] = item.moves[u], best = item.moves[item.sol][1];
  const them = side(other(item.me)), r = (line || '').replace(/^\d+\.(\.\.)?\s*/, '').split(' ')[0];
  if (cp <= -9000) { const n = 10000 + cp; return n <= 1 && r ? `After ${san}, ${r} is checkmate.` : `${san} lets ${them} force checkmate in ${n}, starting with ${r}.`; }
  if (best >= 9000 && cp < 9000) return `${san} lets the checkmate slip away.` + (r ? ` ${them} answers ${r}.` : '');
  const l = LOSS.find(x => -gain >= x[0]);
  if (l && r) return `${them} answers ${r}, and you lose ${l[1]} (${fmt(cp)}).`;
  if (cp >= 60) return `${san} is playable (${fmt(cp)}), but there is a clearly stronger move.`;
  return (r ? `${them} answers ${r}. ` : '') + (cp <= -60 ? `${them} is better (${fmt(cp)}).` : `Your advantage is gone (${fmt(cp)}).`);
}

/* Chess notation as words, for the voice. */
const PIECE = {K: 'king', Q: 'queen', R: 'rook', B: 'bishop', N: 'knight'};
const SAN = '(?:O-O(?:-O)?|[KQRBN][a-h]?[1-8]?x?[a-h][1-8]|[a-h]x[a-h][1-8]|[a-h][1-8])(?:=[QRBN])?[+#]?';
const PAIR = new RegExp(`(?<![A-Za-z])(${SAN})\\s+(?=(?:\\d+\\.(?:\\.\\.)?\\s*)?${SAN}(?![A-Za-z0-9]))`, 'g');
function speakable(t) {
  return t.replace(PAIR, '$1, ').replace(/\+(?=\s+(?:gives?|gave)\b)/g, '').replace(/\s*\([+\-\u2212]?\d+\.\d+\)/g, '')
    .replace(/\b\d+\.(?:\.\.)?\s*(?=[KQRBNOa-h])/g, '')
    .replace(/\bO-O-O\b/g, 'castles queenside').replace(/\bO-O\b/g, 'castles kingside')
    .replace(/\b([KQRBN])([a-h]?[1-8]?)(x?)([a-h][1-8])/g, (_, p, d, x, s) => `${PIECE[p]}${d ? ' from ' + (d.length > 1 ? d : /\d/.test(d) ? 'rank ' + d : 'the ' + d + ' file') : ''} ${x ? 'takes' : 'to'} ${s}`)
    .replace(/\b([a-h])x([a-h][1-8])/g, '$1 takes $2')
    .replace(/([a-h][1-8])=([QRBN])/g, (_, s, p) => `${s}, promoting to a ${PIECE[p]}`)
    .replace(/([a-h][1-8]|side|queen|rook|bishop|knight)\+/g, '$1, check').replace(/([a-h][1-8]|side|queen|rook|bishop|knight)#/g, '$1, checkmate')
    .replace(/\s+/g, ' ').trim();
}

/* Spaced repetition: the same rules as the coach page. */
const GAP = [1, 2, 4, 8, 16, 32];
const ymd = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const addDays = (s, n) => { const [y, m, d] = s.split('-').map(Number); return ymd(new Date(y, m - 1, d + n)); };
const fresh = () => ({srs: {}, log: {}, solved: {}, read: {}, daily: {d: '', ids: []}});
function grade(S, id, good, today) {
  const o = S.srs[id] || {b: 0};
  if (o.t === today) return;                                   // graded once a day
  const b = good ? Math.min(o.b + 1, 5) : 0;
  S.srs[id] = {b, d: addDays(today, GAP[b]), t: today}; S.log[today] = (S.log[today] || 0) + 1;
}
function streak(S, today) { let d = S.log[today] ? today : addDays(today, -1), n = 0; while (S.log[d]) { n++; d = addDays(d, -1); } return n; }
function daily(data, S, today) {
  const P = data.items.filter(x => x.kind === 'puzzle'), by = new Set(P.map(p => p.id));
  if (S.daily.d === today && S.daily.ids.length && S.daily.ids.every(i => by.has(i))) return S.daily.ids;
  const due = P.filter(p => S.srs[p.id] && S.srs[p.id].d <= today).sort((a, b) => S.srs[a.id].b - S.srs[b.id].b);
  const focus = (data.focus || []).map(f => f.id), groups = {};
  P.filter(p => !S.srs[p.id]).forEach(p => { const f = p.sk.find(x => focus.includes(x)), k = f ? '0' + f : '1' + p.th; (groups[k] = groups[k] || []).push(p); });
  const g = Object.keys(groups).sort().map(k => groups[k]), mix = [];
  for (let k = 0; g.some(x => x[k]); k++) g.forEach(x => x[k] && mix.push(x[k]));
  S.daily = {d: today, ids: due.slice(0, 10).concat(mix).slice(0, 10).map(p => p.id)};
  return S.daily.ids;
}

const url = it => `https://lichess.org/analysis/standard/${it.fen.replace(/ /g, '_')}?color=${it.me === 'w' ? 'white' : 'black'}&gm=${encodeURIComponent(it.id)}`;

/* Progress from the page and from Lichess is one record: whatever happened last for a puzzle counts. */
function merge(a, b) {
  const o = Object.assign(fresh(), a), RANK = {shown: 1, later: 2, first: 3}; b = Object.assign(fresh(), b);
  const out = {srs: {...o.srs}, log: {...o.log}, solved: {...o.solved}, read: {...o.read}, daily: o.daily};
  for (const i in b.srs) if (!out.srs[i] || (b.srs[i].t || '') > (out.srs[i].t || '')) out.srs[i] = b.srs[i];
  for (const d in b.log) out.log[d] = Math.max(out.log[d] || 0, b.log[d]);
  for (const i in b.solved) if ((RANK[b.solved[i]] || 0) > (RANK[out.solved[i]] || 0)) out.solved[i] = b.solved[i];
  for (const i in b.read) if (b.read[i] > (out.read[i] || '')) out.read[i] = b.read[i];
  if (b.daily.d > out.daily.d) out.daily = b.daily;
  return out;
}
function valid(d) {
  return !!d && d.version === 1 && Array.isArray(d.items) && d.items.length > 0 &&
    d.items.every(x => typeof x.id === 'string' && typeof x.fen === 'string' && x.moves && x.moves[x.sol] && Array.isArray(x.ok) && Array.isArray(x.sk));
}

const api = {sq, placement, play, locate, side, other, fmt, whyWrong, speakable, ymd, addDays, fresh, grade, streak, daily, url, valid, merge, score, nice, FILES};
if (typeof module !== 'undefined') module.exports = api; else root.GM = api;
})(typeof self !== 'undefined' ? self : this);
