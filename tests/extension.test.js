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
test('links and sources', () => {
  assert.equal(GM.url(item), 'https://lichess.org/analysis/standard/r3kb1r/ppp3pp/2n1Nn2/3pp3/8/2P1P3/PP3PPP/RN1K1B1R_b_kq_-_2_10?color=black&gm=a%20b');
  for (const s of ['anna/chess', 'https://github.com/anna/chess', ' https://github.com/anna/chess.git ']) assert.equal(GM.sourceUrl(s), 'https://raw.githubusercontent.com/anna/chess/HEAD/history/data/practice.json');
  for (const s of ['', 'anna', 'https://evil.example/x.json', 'javascript:alert(1)']) assert.equal(GM.sourceUrl(s), null);
  assert.equal(GM.valid({version: 1, items: [item]}), true); assert.equal(GM.valid({version: 1, items: [{}]}), false);
});
