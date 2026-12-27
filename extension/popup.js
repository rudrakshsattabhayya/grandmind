const $ = i => document.getElementById(i), store = chrome.storage.local;
const open = it => { chrome.tabs.create({url: GM.url(it)}); window.close(); };

function row(name, right, done, fn) {
  const b = document.createElement('button'), n = document.createElement('b'), s = document.createElement('span');
  b.className = 'row'; n.textContent = name; s.textContent = right; if (done) s.className = 'ok'; b.append(n, s); b.onclick = fn; return b;
}
async function draw() {
  const {data, state, voice, fresh, page} = await store.get(['data', 'state', 'voice', 'fresh', 'page']);
  $('setup').hidden = !!data; $('main').hidden = !data;
  if (!data) return;
  const S = Object.assign(GM.fresh(), state), today = GM.ymd(new Date()), by = Object.fromEntries(data.items.map(x => [x.id, x]));
  const ids = GM.daily(data, S, today), done = ids.filter(i => S.srs[i]?.t === today), k = GM.streak(S, today);
  $('title').textContent = data.title || 'GrandMind';
  $('sub').textContent = `${data.cycle ? `Cycle ${data.cycle} · ` : ''}${data.items.length} positions${k ? ` · ${k}-day streak` : ''}`;
  const next = ids.find(i => S.srs[i]?.t !== today) || ids[0];
  $('today').hidden = !ids.length;
  $('today').textContent = done.length === ids.length ? 'Today\u2019s 10 done. Go again' : done.length ? `Continue Today\u2019s 10 (${done.length}/${ids.length})` : 'Start Today\u2019s 10';
  $('today').onclick = async () => { await chrome.runtime.sendMessage({type: 'progress', state: S}); await store.set({queue: ids}); open(by[next]); };
  const L = data.items.filter(x => x.kind === 'lesson').sort((a, b) => b.cycle - a.cycle || (b.sk.length > 0) - (a.sk.length > 0));
  $('lessons').replaceChildren(...L.map(l => row(l.title, S.read[l.id] ? 'done' : l.sk.length && l.cycle === data.cycle ? 'focus' : '', S.read[l.id], async () => { await store.set({queue: L.map(x => x.id)}); open(l); })));
  $('focus').replaceChildren(...data.focus.map(f => { const p = data.items.filter(x => x.kind === 'puzzle' && x.sk.includes(f.id)), n = p.filter(x => S.solved[x.id]).length;
    return p.length ? row(f.name, `${n}/${p.length}`, n === p.length, async () => { await store.set({queue: p.map(x => x.id)}); open(p.find(x => !S.solved[x.id]) || p[0]); }) : ''; }).filter(Boolean));
  const N = fresh?.items || []; $('fresh').hidden = !N.length;
  if (N.length) { $('fresh').replaceWith(row('Mistakes in your new games', `${N.filter(x => S.read[x.id]).length}/${N.length}`, false, async () => { await store.set({queue: N.map(x => x.id)}); open(N.find(x => !S.read[x.id]) || N[0]); })); }
  $('page').hidden = !page; $('page').onclick = () => { chrome.tabs.create({url: page}); window.close(); };
  $('fh').hidden = !$('focus').children.length; $('voice').checked = voice !== false;
}
$('voice').onchange = e => store.set({voice: e.target.checked});
draw();

/* On a coach page the extension can't see yet (one with its own domain), offer to connect it. */
(async () => {
  const [tab] = await chrome.tabs.query({active: true, currentWindow: true}); if (!/^https:/.test(tab?.url || '')) return;
  const {origin, host} = new URL(tab.url), {trusted = []} = await store.get('trusted');
  if (host.endsWith('.github.io') || (trusted.includes(origin) && await chrome.permissions.contains({origins: [origin + '/*']}))) return;
  const [r] = await chrome.scripting.executeScript({target: {tabId: tab.id}, func: () => !!document.querySelector('meta[name="grandmind-coach"]')}).catch(() => []);
  if (!r?.result) return;
  $('connect').hidden = false; $('connect').textContent = `Connect ${host}`;
  /* the background takes over once Chrome's own question is answered, even if this window has closed by then */
  $('connect').onclick = () => { store.set({trusted: [...new Set([...trusted, origin])]}); chrome.permissions.request({origins: [origin + '/*']}).then(ok => { if (ok) window.close(); }); };
})();
