// Live updates: poll PROJECT/studio/manifest.json and hand each changed tab to the page.
//
// The server answers with an ETag, so an unchanged manifest costs a bodyless 304. Every tab has a `rev` that the
// publishing tools raise; the page re-renders a tab only when its rev changes.

export const MANIFEST_SCHEMA = 1;
export const MANIFEST_URL = '/project/studio/manifest.json';

/** {tab: rev} of a manifest. */
export function revs(manifest) {
  const out = {};
  for (const [tab, content] of Object.entries(manifest.tabs ?? {})) out[tab] = content.rev ?? 0;
  return out;
}

/** Tabs whose rev differs from the previous look (all tabs on the first look, when `previous` is null). */
export function changedTabs(previous, next) {
  return Object.keys(next).filter((tab) => previous === null || previous[tab] !== next[tab]);
}

/**
 * New set of tabs that show an update dot: the changed tabs except the one on screen. Nothing is marked on the first
 * load (everything is new then), and a tab that is still "later" gets no dot.
 */
export function markDots(dots, changed, activeTab, initial = false, tabs = {}) {
  const out = new Set(dots);
  if (initial) return out;
  for (const tab of changed) {
    if (tab !== activeTab && tabs[tab]?.status !== 'later') out.add(tab);
  }
  return out;
}

/** New set of dots without `tab` (the user has looked at it). */
export function clearDot(dots, tab) {
  const out = new Set(dots);
  out.delete(tab);
  return out;
}

/**
 * Poll the manifest every `intervalMs` (the next poll starts when the previous one has finished).
 * onChange(tab, content, {initial}) runs once per tab whose rev changed; onStatus({ok, schemaMismatch, lastModified,
 * error}) after every poll. A 404 means a fresh project: `fresh` (a manifest with every tab "later") stands in.
 * Returns a function that stops polling.
 */
export function pollManifest(onChange, intervalMs = 2000, { onStatus = () => {}, fetchImpl = (...a) => fetch(...a),
                                                             url = MANIFEST_URL, fresh = null } = {}) {
  let etag = null;
  let previous = null;
  let timer = null;
  let stopped = false;

  function deliver(manifest) {
    const next = revs(manifest);
    const initial = previous === null;
    for (const tab of changedTabs(previous, next)) onChange(tab, manifest.tabs[tab], { initial });
    previous = next;
  }

  async function poll() {
    try {
      const response = await fetchImpl(url, { cache: 'no-store', headers: etag ? { 'If-None-Match': etag } : {} });
      if (response.status === 304) {
        onStatus({ ok: true, schemaMismatch: false, lastModified: undefined });
      } else if (response.status === 404 && fresh) {
        deliver(fresh);
        onStatus({ ok: true, schemaMismatch: false, lastModified: null });
      } else if (!response.ok) {
        onStatus({ ok: false, error: `The studio answered ${response.status}.` });
      } else {
        const manifest = await response.json();
        if (manifest?.schema !== MANIFEST_SCHEMA) {
          etag = null;                   // a 304 would otherwise read as "all fine" on the next poll
          onStatus({ ok: true, schemaMismatch: true, lastModified: null });
        } else {
          etag = response.headers.get('ETag');
          deliver(manifest);
          const modified = response.headers.get('Last-Modified');
          onStatus({ ok: true, schemaMismatch: false, lastModified: modified ? new Date(modified) : null });
        }
      }
    } catch (error) {
      onStatus({ ok: false, error: String(error) });
    }
    if (!stopped) timer = setTimeout(poll, intervalMs);
  }

  timer = setTimeout(poll, 0);
  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}
