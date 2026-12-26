/* The coach on the Lichess analysis board.
   Runs only on lichess.org/analysis, and only when the address names one of the person's own lessons
   (?gm=...). It never runs on game pages and never comments on any other position. */
(async () => {
const id = new URLSearchParams(location.search).get('gm');
if (!id) return;
const store = chrome.storage.local, today = () => GM.ymd(new Date());
let {data, state, voice, queue} = await store.get(['data', 'state', 'voice', 'queue']);
const S = Object.assign(GM.fresh(), state); voice = voice !== false;
const save = () => store.set({state: S});
let item = data?.items.find(x => x.id === id);

/* ---------- the board, read from the page ---------- */
const wrap = () => document.querySelector('.analyse__board .cg-wrap');
const flipped = () => wrap()?.classList.contains('orientation-black');
const LET = {pawn: 'p', knight: 'n', bishop: 'b', rook: 'r', queen: 'q', king: 'k'};
function read() {
  const bd = wrap()?.querySelector('cg-board'); if (!bd) return null;
  const size = bd.getBoundingClientRect().width / 8; if (!size) return null;
  const a = Array(64).fill('.'), fl = flipped();
  for (const p of bd.querySelectorAll('piece')) {
    if (p.classList.contains('ghost') || p.classList.contains('fading')) continue;
    if (p.classList.contains('dragging') || p.classList.contains('anim')) return null;      // mid-move
    const m = p.style.transform.match(/translate\(([-\d.]+)px(?:,\s*([-\d.]+)px)?/); if (!m) return null;
    let f = Math.round(m[1] / size), r = 7 - Math.round((m[2] || 0) / size); if (fl) { f = 7 - f; r = 7 - r; }
    const role = Object.keys(LET).find(k => p.classList.contains(k)); if (!role || f < 0 || f > 7 || r < 0 || r > 7) return null;
    a[r * 8 + f] = p.classList.contains('white') ? LET[role].toUpperCase() : LET[role];
  }
  return a.join('');
}
const key = k => document.dispatchEvent(new KeyboardEvent('keydown', {key: k, code: k, bubbles: true}));

/* ---------- arrows, in Lichess's own style ---------- */
const COL = {green: '#15781B', red: '#882020', blue: '#003088', yellow: '#e68f00', grey: '#4a4a4a'};
const NS = 'http://www.w3.org/2000/svg';
let shapes = [], svg = null;
const el = (n, at, ...kids) => { const e = document.createElementNS(NS, n); for (const k in at) e.setAttribute(k, at[k]); e.append(...kids); return e; };
function xy(s) { const i = GM.sq(s), f = i % 8, r = i >> 3; return flipped() ? [7.5 - f, r + .5] : [f + .5, 7.5 - r]; }
function drawShapes() {
  const c = wrap()?.querySelector('cg-container'); if (!c) return;
  svg?.remove(); svg = el('svg', {viewBox: '0 0 8 8', class: 'gm-shapes'});
  svg.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:9;overflow:visible';
  for (const s of shapes) {
    const [x2, y2] = xy(s.to || s.at), g = el('g', {opacity: s.badge ? 1 : .8});
    if (s.from) {
      const [x1, y1] = xy(s.from), L = Math.hypot(x2 - x1, y2 - y1), ux = (x2 - x1) / L, uy = (y2 - y1) / L, w = s.thin ? .11 : .16, h = w * 2.6;
      const ex = x2 - ux * (.12 + h), ey = y2 - uy * (.12 + h);
      g.append(el('line', {x1, y1, x2: ex, y2: ey, stroke: COL[s.c], 'stroke-width': w, 'stroke-linecap': 'round'}),
        el('polygon', {fill: COL[s.c], points: `${x2 - ux * .12},${y2 - uy * .12} ${ex - uy * h * .6},${ey + ux * h * .6} ${ex + uy * h * .6},${ey - ux * h * .6}`}));
    } else if (s.badge) {
      const cx = Math.min(7.8, x2 + .42), cy = Math.max(.2, y2 - .42), t = el('text', {x: cx, y: cy + .085, 'text-anchor': 'middle', 'font-size': .26, 'font-weight': 700, fill: '#fff', 'font-family': 'sans-serif'}); t.textContent = s.badge;
      g.append(el('circle', {cx, cy, r: .21, fill: COL[s.c]}), t);
    } else g.append(el('circle', {cx: x2, cy: y2, r: .45, fill: 'none', stroke: COL[s.c], 'stroke-width': .07}));
    svg.append(g);
  }
  c.append(svg);
}
const show = (...a) => { shapes = a.filter(Boolean); drawShapes(); };
const arrow = (u, c, thin) => u && {from: u.slice(0, 2), to: u.slice(2, 4), c, thin};
const badge = (u, b, c) => ({at: u.slice(2, 4), badge: b, c});

/* While the person is thinking, Lichess's engine must not give the answer away. */
const css = document.createElement('style');
css.textContent = `html.gm-solving :is(.ceval,.pv_box,.eval-gauge,.explorer-box){visibility:hidden!important}
html.gm-solving main.analyse:is(.gauge-on,[data-active-mode]) .cg-shapes{visibility:hidden!important}`;
document.head.append(css);
const solving = on => document.documentElement.classList.toggle('gm-solving', on);

/* ---------- voice ---------- */
let waiting = null, last = '';
function speak(t) {
  last = t; speechSynthesis.cancel(); if (!voice || !t) return;
  if (!navigator.userActivation?.hasBeenActive) { waiting = t; return; }      // browsers stay silent until the first click
  waiting = null;
  for (const s of GM.speakable(t).match(/[^.!?]+[.!?]*/g) || []) { const u = new SpeechSynthesisUtterance(s.trim()); u.lang = 'en-US'; speechSynthesis.speak(u); }
}
for (const e of ['pointerup', 'keydown']) addEventListener(e, () => { if (waiting) setTimeout(() => { if (waiting) speak(waiting); }, 50); }, true);
addEventListener('pagehide', () => speechSynthesis.cancel());

/* ---------- panel ---------- */
const host = document.createElement('div'); host.id = 'grandmind'; const root = host.attachShadow({mode: 'open'});
root.innerHTML = `<style>
:host{all:initial;position:absolute;z-index:90}
*{box-sizing:border-box}.p{--bg:#fff;--ink:#1e1a17;--mute:#6b625a;--line:#ddd5cb;--soft:#f3efea;--good:#23683f;--bad:#b32e25;height:100%;display:flex;flex-direction:column;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif;border-radius:10px;box-shadow:0 2px 14px rgba(0,0,0,.3);overflow:hidden}
.p.dark{--bg:#262421;--ink:#e6e0d9;--mute:#a79e94;--line:#453f39;--soft:#322e2a;--good:#6fd39a;--bad:#ff8a7c}
header{display:flex;align-items:center;gap:6px;padding:8px 8px 8px 16px;background:#1e1a17;color:#f4ece2;flex:none}header b{flex:1;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
header button{background:none;border:0;color:inherit;min-width:40px;min-height:36px;padding:0 8px;font-size:14px}
main{padding:16px;overflow:auto;flex:1}h2{font-size:21px;line-height:1.2;margin:2px 0 10px}p{margin:0 0 10px}.ctx{font-size:13px;color:var(--mute)}.ctx a{color:inherit}
.say{background:var(--soft);border-radius:10px;padding:12px 14px;margin:0 0 12px}.say.good b:first-child{color:var(--good)}.say.bad b:first-child{color:var(--bad)}
.key{font-size:13px;color:var(--mute);display:flex;flex-wrap:wrap;gap:4px 14px;margin-bottom:12px}.key i{display:inline-block;width:18px;height:4px;border-radius:2px;margin-inline-end:5px;vertical-align:middle}
footer{padding:12px 16px 16px;display:flex;flex-wrap:wrap;gap:8px;flex:none;border-top:1px solid var(--line)}
button{font:inherit;font-size:15px;font-weight:600;color:var(--ink);background:none;border:1px solid var(--line);border-radius:8px;padding:0 14px;min-height:42px;cursor:pointer}button.pri{background:#2459e0;border-color:#2459e0;color:#fff}
button:focus-visible,a:focus-visible{outline:3px solid #6f9bff;outline-offset:1px}.min main,.min footer{display:none}
</style><div class="p"><header><b></b><button id="v"></button><button id="m" aria-label="Hide the coach">Hide</button></header><main aria-live="polite"></main><footer></footer></div>`;
document.body.append(host);
const box = root.querySelector('.p'), $ = s => root.querySelector(s); let min = false;
const vbtn = () => { $('#v').textContent = voice ? 'Voice on' : 'Voice off'; $('#v').setAttribute('aria-pressed', voice); };
$('#v').onclick = () => { voice = !voice; store.set({voice}); vbtn(); if (voice) speak(last); else { waiting = null; speechSynthesis.cancel(); } }; vbtn();
$('#m').onclick = () => { min = !min; box.classList.toggle('min', min); $('#m').textContent = min ? 'Show coach' : 'Hide'; place(); };
function place() {
  const b = wrap()?.getBoundingClientRect(), t = document.querySelector('.analyse__tools')?.getBoundingClientRect(), y = scrollY, st = host.style;
  box.classList.toggle('dark', !document.documentElement.classList.contains('light') && !document.body.classList.contains('light'));
  if (b && t && t.left >= b.right - 2 && t.width >= 240) {           // beside the board, over the move list
    Object.assign(st, {position: 'absolute', left: t.left + scrollX + 'px', top: t.top + y + 'px', bottom: 'auto', width: t.width + 'px', height: min ? 'auto' : Math.max(320, b.height) + 'px'});
  } else Object.assign(st, {position: 'fixed', left: '0', top: 'auto', bottom: '0', width: '100%', height: min ? 'auto' : '36vh'});
}
/* parts: strings and nodes; every text from the lesson file goes in as text, never as HTML */
const node = (tag, cls, ...kids) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...kids); return e; };
function panel({head, title, body = [], buttons = [], voiceText}) {
  $('header b').textContent = head; $('main').replaceChildren(...(title ? [node('h2', '', title)] : []), ...body, ...(item ? [context()] : []));
  $('footer').replaceChildren(...buttons.filter(Boolean).map(([t, fn, pri]) => { const b = node('button', pri ? 'pri' : '', t); b.onclick = fn; return b; }));
  $('footer').style.display = buttons.length ? '' : 'none'; $('main').scrollTop = 0; place();
  if (voiceText !== undefined) speak(voiceText);
}
function context() {
  const g = item.g, p = node('p', 'ctx', `Your game against ${g.opp}, ${g.date}, move ${g.no}. `);
  if (/^https:\/\/(lichess\.org|www\.chess\.com)\//.test(g.link || '')) { const a = node('a', '', 'Open the game'); a.href = g.link; a.target = '_blank'; a.rel = 'noopener'; p.append(a); }
  return p;
}
const legend = (...k) => node('div', 'key', ...k.map(([c, t]) => { const i = node('i'); i.style.background = c === 'grey' ? '#8a8a8a' : COL[c]; return node('span', '', i, t); }));
const say = (cls, strong, text) => node('div', 'say ' + cls, node('b', '', strong), text ? ' ' + text : '');

/* ---------- nothing to teach yet ---------- */
if (!item) {
  const setup = (msg = '') => {
    const inp = node('input'); inp.placeholder = 'owner/repo'; inp.setAttribute('aria-label', 'GitHub repository');
    inp.style.cssText = 'font:inherit;width:100%;padding:9px;border:1px solid var(--line);border-radius:8px;background:none;color:inherit';
    const load = async src => { panel({head: 'GrandMind', title: 'Loading your lessons\u2026'}); const r = await chrome.runtime.sendMessage({type: 'sync', source: src});
      if (r.error) return setup(r.error);
      data = (await store.get('data')).data; if (data.items.some(x => x.id === id)) location.reload(); else setup('Your lessons are loaded, but this one isn\u2019t among them. Open one from the GrandMind button in the toolbar.'); };
    inp.onkeydown = e => { e.stopPropagation(); if (e.key === 'Enter') load(inp.value); };
    panel({head: 'GrandMind', title: data ? 'This lesson isn\u2019t loaded yet' : 'Load your lessons', body: [node('p', '', msg || (data ? 'It may be newer than your last update.' : 'Enter the GitHub repository where your coach saved them. You only do this once.')), ...(data && !msg ? [] : [inp])],
      buttons: [data && !msg ? ['Check for new lessons', () => load(), true] : ['Load my lessons', () => load(inp.value), true]]});
  };
  setup(); addEventListener('resize', place); setInterval(place, 1000); return;
}

/* ---------- the lesson ---------- */
const lesson = item.kind === 'lesson', name = u => item.moves[u][0], num = `${item.g.no}.${item.me === 'b' ? '..' : ''}`;
const Q = (Array.isArray(queue) && queue.includes(id) ? queue : lesson ? data.items.filter(x => x.kind === 'lesson').map(x => x.id) : GM.daily(data, S, today())).filter(i => data.items.some(x => x.id === i));
const at = Q.indexOf(id), head = lesson ? `Lesson ${at + 1} of ${Q.length}` : at < 0 ? 'Practice' : `Puzzle ${at + 1} of ${Q.length}`;
let phase = 'loading', tries = 0, helped = false, seen = null, odd = 0, movedSince = false;
const goto = i => { location.href = GM.url(data.items.find(x => x.id === i)); };
const nextBtn = pri => at >= 0 && at + 1 < Q.length ? [lesson ? 'Next lesson' : 'Next puzzle', () => goto(Q[at + 1]), pri] : null;
/* Take the move back with Lichess's own Home key. If the board hasn't moved at all, reload the position instead. */
const back = () => { const was = read(); key('Home'); setTimeout(() => { if (was && read() === was && GM.locate(item, was) !== 'start' && phase !== 'study' && !movedSince) location.reload(); }, 900); movedSince = false; };
const lastMove = () => arrow(item.last, 'grey', true);

function recall() {
  phase = 'recall'; solving(true); show(arrow(item.played, 'blue'));
  const t = `In your game you played ${num}${name(item.played)}. Play it again, and see how your opponent could answer.`;
  panel({head, title: item.title, body: [node('p', '', t), legend(['blue', 'your move in the game'])], buttons: [['Skip to the better move', solve]], voiceText: `${item.title}. ${t}`});
}
function refuted() {
  phase = 'refuted'; const u = item.played, m = item.moves[u], t = GM.whyWrong(item, u);
  show(arrow(u, 'red', true), arrow(m[2], 'yellow'), badge(u, '?', 'red'));
  panel({head, title: item.title, body: [say('bad', name(u), ''), node('p', '', t), legend(['red', 'your move'], ['yellow', 'their best reply'])], buttons: [['Find the better move', () => { solve(); back(); }, true]], voiceText: t});
}
function solve() {
  phase = 'solve'; solving(true); show(lastMove());
  const t = lesson ? 'Now find the better move. Play it on the board.' : `You're ${GM.side(item.me)}. ${item.task}`;
  panel({head, title: lesson ? 'Find the better move' : t, body: [node('p', '', lesson ? `You're ${GM.side(item.me)}. Play it on the board.` : 'Play your move on the board.'), ...(item.last ? [legend(['grey', 'their last move'])] : [])],
    buttons: [['Hint', hint], ['Show answer', reveal]], voiceText: t});
}
function hint() {
  helped = true; const s = item.sol.slice(0, 2), piece = Object.keys(LET).find(k => LET[k] === GM.placement(item.fen)[GM.sq(s)].toLowerCase()), t = `Look at your ${piece} on ${s}.`;
  if (phase === 'wrong') back(); phase = 'solve'; show(lastMove(), {at: s, c: 'green'});
  panel({head, title: 'Hint', body: [node('p', '', t)], buttons: [['Show answer', reveal]], voiceText: t});
}
function wrong(u) {
  phase = 'wrong'; tries++; const t = GM.whyWrong(item, u), r = item.moves[u][2];
  show(arrow(u, 'red', true), arrow(r, 'yellow'), badge(u, '?', 'red'));
  panel({head, title: 'Not this one', body: [say('bad', name(u), ''), node('p', '', t), legend(['red', 'your move'], ...(r ? [['yellow', 'their best reply']] : []))],
    buttons: [['Try again', () => { solve(); back(); }, true], ['Hint', hint], tries > 1 && ['Show answer', reveal]], voiceText: `Not this one. ${t}`});
}
function finish(good) {
  if (lesson) S.read[id] = today(); else { GM.grade(S, id, good, today()); if (S.solved[id] !== 'first') S.solved[id] = good ? 'first' : 'later'; }
  save();
}
const explain = () => lesson ? item.text : item.why + (item.g.played ? ' ' + item.g.played : '');
const after = () => [['Step through it', study], nextBtn(true), at + 1 >= Q.length && at >= 0 && ['Finish', done, true]];
function right(u) {
  phase = 'done'; const first = !tries && !helped; finish(first); solving(false); show(arrow(u, 'green'), badge(u, '\u2713', 'green'));
  const best = u !== item.sol && item.moves[item.sol][1] - item.moves[u][1] >= 30 ? ` The engine likes ${name(item.sol)} slightly more.` : '';
  panel({head, title: lesson ? item.title : first ? 'First try. Well done!' : 'That\u2019s it!', body: [say('good', `${name(u)} works.`, best), node('p', '', explain())], buttons: after(), voiceText: `${name(u)}. ${first ? 'Well done!' : 'That\u2019s it.'} ${explain()}`});
}
function reveal() {
  helped = true; finish(false); const was = phase; phase = 'done'; solving(false); if (was === 'wrong' || was === 'refuted') back();
  show(arrow(item.sol, 'green'));
  panel({head, title: `The move is ${name(item.sol)}`, body: [node('p', '', explain())], buttons: after(), voiceText: `The move is ${name(item.sol)}. ${explain()}`});
}
/* Hand over to Lichess: load both lines as its own move tree, with its own arrows and comments. */
function study() {
  const ta = document.querySelector('.copyables .pgn textarea'), b = document.querySelector('.copyables .pgn button');
  if (!ta || !b) return;
  phase = 'study'; show(); solving(false); speechSynthesis.cancel(); ta.value = item.pgn; ta.dispatchEvent(new Event('input', {bubbles: true})); b.click(); setTimeout(() => key('Home'), 150);
  panel({head, title: 'Step through it', body: [node('p', '', 'Lichess now has both lines: the better move first, and your game move as a side line. Use the arrow keys, or hide this panel to see the move list.'), legend(['green', 'your better moves'], ['red', 'the game move'], ['yellow', 'their replies'])],
    buttons: [['Next move', () => key('ArrowRight'), true], ['Back', () => key('ArrowLeft')], ['Solve it again', () => location.reload()], nextBtn()]});
}
function done() {
  phase = 'over'; show(); const k = GM.streak(S, today()), first = Q.filter(i => S.solved[i] === 'first').length;
  const t = lesson ? 'That was the last lesson. Now practise the same ideas in Today\u2019s 10.' : `You finished this set, with ${first} of ${Q.length} solved on the first try.${k > 1 ? ` That\u2019s ${k} days in a row.` : ''} The ones you missed come back tomorrow.`;
  const d = GM.daily(data, S, today()), nx = d.find(i => S.srs[i]?.t !== today());
  panel({head: 'Finished', title: 'Good work', body: [node('p', '', t)], buttons: [nx && ['Today\u2019s 10', async () => { await store.set({state: S, queue: d}); goto(nx); }, true]], voiceText: t});
}

/* ---------- watch the board ---------- */
function tick() {
  if (!host.isConnected) document.body.append(host);
  const c = wrap()?.querySelector('cg-container'); if (c && (!svg || svg.parentNode !== c || svg.dataset.f !== String(flipped()))) { drawShapes(); if (svg) svg.dataset.f = flipped(); }
  const pl = read(); if (!pl) return;
  const w = GM.locate(item, pl);
  if (phase === 'loading') { if (w === 'start') lesson && item.played ? recall() : solve(); else if (++odd === 40) panel({head, title: 'This board shows another position', buttons: [['Load the position', () => goto(id), true]]}); return; }
  if (w === seen) return;
  if (w === 'start') movedSince = true;
  if (w === null && ++odd < 6) return;                            // let animations settle
  odd = 0; const from = seen; seen = w;
  if (w === null) return;
  if (w === 'start') { if (phase === 'wrong' || phase === 'refuted') solve(); return; }
  if (from === null && phase !== 'recall' && phase !== 'solve') return;
  if (phase === 'recall' && w === item.played) return refuted();
  if (phase === 'recall' || phase === 'solve') return item.ok.includes(w) ? right(w) : wrong(w);
}
panel({head, title: 'Setting up the board\u2026'});
setInterval(tick, 120); addEventListener('resize', place); setInterval(place, 1000);
})();
