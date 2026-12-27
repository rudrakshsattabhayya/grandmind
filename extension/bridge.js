/* Connects a GrandMind coach page to the extension. Other pages on github.io are left alone, and a
   coach page is only connected after the person agrees, once per site. */
(async () => {
if (globalThis.grandmindBridge || !document.querySelector('meta[name="grandmind-coach"]')) return;
globalThis.grandmindBridge = true;
const store = chrome.storage.local, post = m => postMessage({gm: 'ext', ...m}, location.origin), send = m => chrome.runtime.sendMessage(m).catch(() => null);
const FROM_PAGE = ['lessons', 'progress', 'queue', 'analyse', 'stop'];
let live = false;
async function start() {
  live = true; await send({type: 'check'}); const {state, fresh, job} = await store.get(['state', 'fresh', 'job']);
  post({type: 'ready', version: chrome.runtime.getManifest().version, state, fresh, job});
}
chrome.storage.onChanged.addListener(c => { if (!live) return; const m = {}; for (const k of ['state', 'fresh', 'job']) if (c[k]) m[k] = c[k].newValue; if (Object.keys(m).length) post({type: 'update', ...m}); });
addEventListener('message', async e => {
  const m = e.data; if (e.source !== window || e.origin !== location.origin || m?.gm !== 'page') return;
  if (m.type === 'hello') { if (live) start(); return; }
  if (!live || !FROM_PAGE.includes(m.type)) return;
  const {gm, ...msg} = m; if (m.type === 'lessons') msg.page = location.origin + location.pathname;
  const r = await send(msg); if (r?.error) post({type: 'problem', text: r.error});
});
const {trusted = []} = await store.get('trusted');
if (trusted.includes(location.origin)) return start();
const host = document.createElement('div'), root = host.attachShadow({mode: 'closed'});
root.innerHTML = `<style>div{position:fixed;right:16px;bottom:16px;z-index:2147483647;max-width:340px;background:#1e1a17;color:#f4ece2;font:15px/1.45 system-ui,sans-serif;padding:16px;border-radius:12px;box-shadow:0 4px 24px rgba(0,0,0,.4)}
b{display:block;margin-bottom:4px}p{margin:0 0 12px}button{font:inherit;font-weight:600;min-height:42px;padding:0 14px;border-radius:8px;border:1px solid #6b5f54;background:none;color:inherit;cursor:pointer;margin-inline-end:8px}.y{background:#2459e0;border-color:#2459e0;color:#fff}</style>
<div role="dialog" aria-label="Connect GrandMind"><b>Connect this coach page?</b><p></p><button class="y">Connect</button><button class="n">Not now</button></div>`;
root.querySelector('p').textContent = `${location.host} can then send lessons to the GrandMind extension, see your puzzle progress and start an analysis of your new games. Only connect your own page.`;
root.querySelector('.y').onclick = async e => { if (!e.isTrusted) return; await store.set({trusted: [...trusted, location.origin]}); host.remove(); start(); };
root.querySelector('.n').onclick = () => host.remove();
document.body.append(host);
})();
