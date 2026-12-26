/* node --test tests/extension.test.js : the extension's logic, without a browser */
const test = require('node:test'), assert = require('node:assert/strict');
const GM = require('../extension/core.js');
const item = {id: 'a b', me: 'b', sol: 'e8d7', ok: ['e8d7'], fen: 'r3kb1r/ppp3pp/2n1Nn2/3pp3/8/2P1P3/PP3PPP/RN1K1B1R b kq - 2 10', kind: 'puzzle', sk: [], moves: {
  e8d7: ['Kd7', 60, 'e6f8', '11. Nxf8+', 0], h7h6: ['h6', -360, 'e6c7', '11. Nxc7+ Kd7 12. Nxa8', -6], a7a6: ['a6', -9998, 'e6c7', '11. Nxc7+', 0], a7a5: ['a5', 80, 'e6c7', '11. Nxc7+', 0]}};
const after = (fen, u) => GM.play(GM.placement(fen), u);

test('castling, en passant and promotion move every piece', () => {
  assert.equal(after('4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1', 'e1g1'), GM.placement('4k3/8/8/8/8/8/8/R4RK1 b - - 1 1'));
  assert.equal(after('r3k2r/8/8/8/8/8/8/4K3 b kq - 0 1', 'e8c8'), GM.placement('2kr3r/8/8/8/8/8/8/4K3 w - - 1 2'));
  assert.equal(after('4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1', 'e5d6'), GM.placement('4k3/8/3P4/8/8/8/8/4K3 b - - 0 1'));
  assert.equal(after('4k3/8/8/8/8/8/p7/4K3 b - - 0 1', 'a2a1n'), GM.placement('4k3/8/8/8/8/8/8/n3K3 w - - 0 2'));
});
test('the board tells which move was played', () => {
  assert.equal(GM.locate(item, GM.placement(item.fen)), 'start'); assert.equal(GM.locate(item, after(item.fen, 'h7h6')), 'h7h6'); assert.equal(GM.locate(item, after(item.fen, 'g7g6')), null);
});
test('wrong moves are explained by the reply', () => {
  assert.equal(GM.whyWrong(item, 'h7h6'), 'White answers Nxc7+, and you lose a rook (\u22123.6).');
  assert.equal(GM.whyWrong(item, 'a7a6'), 'a6 lets White force checkmate in 2, starting with Nxc7+.');
  assert.match(GM.whyWrong(item, 'a7a5'), /playable \(\+0\.8\)/);
});
test('notation is read as words', () => {
  assert.equal(GM.speakable('16...Qxh6 17.Nbd7+ wins (-4.2).'), 'queen takes h6, knight from the b file to d7, check wins.');
  assert.equal(GM.speakable('O-O-O and exd8=Q#'), 'castles queenside and e takes d8, promoting to a queen, checkmate');
  assert.equal(GM.speakable('11.Nxc7+ gave check, hitting a8'), 'knight takes c7 gave check, hitting a8');
});
test('spaced repetition', () => {
  const S = GM.fresh(); GM.grade(S, 'x', true, '2026-12-31'); GM.grade(S, 'x', false, '2026-12-31');
  assert.deepEqual(S.srs.x, {b: 1, d: '2027-01-02', t: '2026-12-31'});       // the first try of the day counts
  GM.grade(S, 'x', false, '2027-01-02'); assert.equal(S.srs.x.d, '2027-01-03'); assert.equal(GM.streak(S, '2027-01-03'), 1);
  const P = [...Array(14)].map((_, i) => ({id: 'p' + i, kind: 'puzzle', th: i % 2 ? 'mate' : 'safety', sk: i > 11 ? ['avoid-fork'] : []})), T = GM.fresh();
  T.srs.p5 = {b: 2, d: '2027-01-01', t: ''}; const d = GM.daily({items: P, focus: [{id: 'avoid-fork'}]}, T, '2027-01-02');
  assert.equal(d.length, 10); assert.equal(d[0], 'p5'); assert.ok(d.indexOf('p12') === 1); assert.equal(new Set(d).size, 10);
});
test('links and lesson files', () => {
  assert.equal(GM.url(item), 'https://lichess.org/analysis/standard/r3kb1r/ppp3pp/2n1Nn2/3pp3/8/2P1P3/PP3PPP/RN1K1B1R_b_kq_-_2_10?color=black&gm=a%20b');
  assert.equal(GM.valid({version: 1, items: [item]}), true); assert.equal(GM.valid({version: 1, items: [{}]}), false);
});
test('progress from the page and from Lichess becomes one', () => {
  const a = {srs: {x: {b: 1, t: '2026-01-02', d: '2026-01-04'}, y: {b: 0, t: '2026-01-01', d: '2026-01-02'}}, log: {'2026-01-02': 2}, solved: {x: 'first'}, daily: {d: '2026-01-02', ids: ['x']}};
  const b = {srs: {y: {b: 3, t: '2026-01-03', d: '2026-01-11'}}, log: {'2026-01-02': 1, '2026-01-03': 1}, solved: {x: 'later', y: 'later'}, read: {l: '2026-01-03'}, daily: {d: '2026-01-03', ids: ['y']}};
  const m = GM.merge(a, b); assert.deepEqual(GM.merge(m, b), m);
  assert.deepEqual([m.srs.x.b, m.srs.y.b, m.solved, m.log, m.daily.ids, m.read.l], [1, 3, {x: 'first', y: 'later'}, {'2026-01-02': 2, '2026-01-03': 1}, ['y'], '2026-01-03']);
});

const G = require('../extension/games.js');
const pgn = (o, moves, r = '0-1') => `[Event "x"]\n${Object.entries({Site: 'https://lichess.org/abc', White: 'Anna', Black: 'bob', Result: r, UTCDate: '2026.03.02', UTCTime: '10:00:00', TimeControl: '180+2', ...o}).map(([k, v]) => `[${k} "${v}"]`).join('\n')}\n\n${moves} ${r}`;
test('new games are picked by account, format and date', () => {
  const all = [pgn({}, '1. e4 e5'), pgn({Site: 'https://lichess.org/2', TimeControl: '600'}, '1. e4'), pgn({Site: 'https://lichess.org/3', UTCDate: '2026.03.01'}, '1. e4'), pgn({Site: 'https://lichess.org/4', White: 'carl'}, '1. e4'), pgn({Site: 'https://lichess.org/5'}, '1. e4', '*'), pgn({Site: 'https://lichess.org/6', Variant: 'Atomic'}, '1. e4'), pgn({Site: 'https://lichess.org/7', UTCTime: '11:00:00'}, '1. e4')];
  const o = {site: 'lichess', user: 'anna', formats: ['blitz'], after: '2026.03.01 23:00:00'};
  assert.deepEqual(G.pick(G.split(all.join('\n\n')), o).map(g => g.link.slice(-1)), ['7', 'c']); assert.equal(G.pick(all, {...o, seen: ['https://lichess.org/7']}).length, 1);
  assert.deepEqual([G.format('300+5', 'lichess'), G.format('300+5', 'chess.com'), G.format('1/86400', 'chess.com')], ['rapid', 'blitz', 'daily']);
});
test('a mistake becomes a lesson', async () => {
  // 1.f3 e5 2.g4?? Qh4#: a stand-in engine that knows only this
  const g = G.pick([pgn({}, '1. f3 { [%clk 0:03:00] } e5 2. g4 Qh4#')], {site: 'lichess', user: 'Anna', formats: ['blitz']})[0];
  const engine = async fen => fen.includes('/6P1/5P2/PPPPP2P/') ? {cp: 9999, pv: ['d8h4']} : fen.split(' ')[1] === 'w' ? {cp: -60, pv: ['e2e4', 'b8c6']} : {cp: 60, pv: ['b8c6']};
  const r = await G.analyse(g, engine); assert.equal(r.game.result, 'loss'); assert.equal(r.game.blunders, 1); assert.equal(r.items.length, 1); const it = r.items[0];
  assert.equal(it.title, 'g4 allowed checkmate'); assert.match(it.text, /^You played 2\.g4\. After g4, Qh4# is checkmate\. e4 was the move/); assert.deepEqual([it.played, it.sol, it.last], ['g2g4', 'e2e4', 'e7e5']);
  assert.ok(GM.valid({version: 1, items: [it]})); assert.match(it.pgn, /2\. e4 \{\[%cal Ge2e4\][^}]*\} \(2\. g4 \{\[%cal Rg2g4\]/);
  assert.equal(await G.analyse(g, engine, {stopped: () => true}), null);
});
test('exploring: which move led here', () => {
  assert.equal(G.stepFrom('4k3/8/8/8/8/8/4P3/4K3 w - - 0 1', '4k3/8/8/8/4P3/8/8/4K3 b - - 0 1'), 'e4'); assert.equal(G.stepFrom('4k3/8/8/8/8/8/4P3/4K3 w - - 0 1', '4k3/8/8/4P3/8/8/8/4K3 b - - 0 1'), null);
});
