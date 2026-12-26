const $ = i => document.getElementById(i), store = chrome.storage.local;
const say = (t, bad) => { $('msg').textContent = t; $('msg').className = bad ? 'bad' : ''; };
const open = it => { chrome.tabs.create({url: GM.url(it)}); window.close(); };

function row(name, right, done, fn) {
  const b = document.createElement('button'), n = document.createElement('b'), s = document.createElement('span');
  b.className = 'row'; n.textContent = name; s.textContent = right; if (done) s.className = 'ok'; b.append(n, s); b.onclick = fn; return b;
}
async function draw() {
  const {data, state, voice} = await store.get(['data', 'state', 'voice']);
  $('setup').hidden = !!data; $('main').hidden = !data;
  if (!data) return;
  const S = Object.assign(GM.fresh(), state), today = GM.ymd(new Date()), by = Object.fromEntries(data.items.map(x => [x.id, x]));
  const ids = GM.daily(data, S, today), done = ids.filter(i => S.srs[i]?.t === today), k = GM.streak(S, today);
  $('title').textContent = data.title || 'GrandMind';
  $('sub').textContent = `${data.cycle ? `Cycle ${data.cycle} · ` : ''}${data.items.length} positions${k ? ` · ${k}-day streak` : ''}`;
  const next = ids.find(i => S.srs[i]?.t !== today) || ids[0];
  $('today').hidden = !ids.length;
  $('today').textContent = done.length === ids.length ? 'Today\u2019s 10 done. Go again' : done.length ? `Continue Today\u2019s 10 (${done.length}/${ids.length})` : 'Start Today\u2019s 10';
  $('today').onclick = async () => { await store.set({state: S, queue: ids}); open(by[next]); };
  const L = data.items.filter(x => x.kind === 'lesson').sort((a, b) => b.cycle - a.cycle || (b.sk.length > 0) - (a.sk.length > 0));
  $('lessons').replaceChildren(...L.map(l => row(l.title, S.read[l.id] ? 'done' : l.sk.length && l.cycle === data.cycle ? 'focus' : '', S.read[l.id], async () => { await store.set({queue: L.map(x => x.id)}); open(l); })));
  $('focus').replaceChildren(...data.focus.map(f => { const p = data.items.filter(x => x.kind === 'puzzle' && x.sk.includes(f.id)), n = p.filter(x => S.solved[x.id]).length;
    return p.length ? row(f.name, `${n}/${p.length}`, n === p.length, async () => { await store.set({queue: p.map(x => x.id)}); open(p.find(x => !S.solved[x.id]) || p[0]); }) : ''; }).filter(Boolean));
  $('fh').hidden = !$('focus').children.length; $('voice').checked = voice !== false;
}
async function sync(source) {
  say('Loading your lessons\u2026'); const r = await chrome.runtime.sendMessage({type: 'sync', source});
  if (r.error) return say(r.error, true);
  say(`${r.count} positions loaded.`); draw();
}
$('load').onclick = () => sync($('src').value); $('src').onkeydown = e => { if (e.key === 'Enter') sync($('src').value); };
$('refresh').onclick = () => sync();
$('change').onclick = async () => { const {source} = await store.get('source'); $('src').value = source || ''; $('setup').hidden = false; $('main').hidden = true; say(''); };
$('voice').onchange = e => store.set({voice: e.target.checked});
$('file').onchange = async e => {
  try { const d = JSON.parse(await e.target.files[0].text()); if (!GM.valid(d)) throw 0; await store.set({data: d, source: '', synced: Date.now()}); say(`${d.items.length} positions loaded.`); draw(); }
  catch { say('That file is not a GrandMind lesson file.', true); }
};
draw();
