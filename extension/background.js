/* Loads the lessons. They come only from the address the person entered, or a file they chose. */
importScripts('core.js');

async function sync(source) {
  const src = source ?? (await chrome.storage.local.get('source')).source;
  if (!src) return {error: 'No lessons yet. Enter where your coach saved them.'};
  const u = GM.sourceUrl(src);
  if (!u) return {error: 'Enter it as owner/repo, such as anna/grandmind.'};
  try {
    const r = await fetch(u, {cache: 'no-cache'});
    if (!r.ok) return {error: r.status === 404 ? 'No lessons found there. Check the name, and that the repository is public.' : `GitHub answered ${r.status}. Try again later.`};
    const data = await r.json();
    if (!GM.valid(data)) return {error: 'That file is not a GrandMind lesson file.'};
    await chrome.storage.local.set({source: src, data, synced: Date.now()});
    return {ok: true, count: data.items.length};
  } catch (e) { return {error: 'Could not load the lessons. Check your connection.'}; }
}
chrome.runtime.onMessage.addListener((m, _, reply) => { if (m.type === 'sync') { sync(m.source).then(reply); return true; } });
