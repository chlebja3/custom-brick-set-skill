// What the user has on screen: a Svelte store mirrored to PROJECT/studio/state.json (PUT /api/state, debounced).

import { get, writable } from 'svelte/store';

export const STATE_SCHEMA = 1;
export const STATE_URL = '/project/studio/state.json';

function isPlainObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

/** A copy of `base` with `patch` merged in: objects merge key by key, anything else (arrays, null) replaces. */
export function mergeDeep(base, patch) {
  const out = { ...base };
  for (const [key, value] of Object.entries(patch)) {
    out[key] = isPlainObject(value) && isPlainObject(base?.[key]) ? mergeDeep(base[key], value) : value;
  }
  return out;
}

/**
 * state: the store. save(patch): merge at once; once the saved state is loaded, PUT the whole state `delayMs` after the
 * last patch (a failed PUT is retried once after `retryMs`; the local state is kept either way). Nothing is sent before
 * load() has read state.json, so an early click can never overwrite saved choices; load() retries with growing waits
 * (from `loadRetryMs`, at most `loadRetryMaxMs`) until it succeeds. status: 'idle' | 'saving' | 'saved' | 'error'.
 * ready: true once the saved state is loaded (a tab that restores what was on screen waits for it).
 */
export function createStateClient({ fetchImpl = (...a) => fetch(...a), delayMs = 400, retryMs = 1500,
                                    loadRetryMs = 1000, loadRetryMaxMs = 15000 } = {}) {
  const state = writable({ schema: STATE_SCHEMA });
  const status = writable('idle');
  const ready = writable(false);
  let timer = null;
  let unsaved = {};          // patches made before load() finished, applied on top of the loaded state
  let loaded = false;

  async function put() {
    const response = await fetchImpl('/api/state', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...get(state), schema: STATE_SCHEMA }),
    });
    if (!response.ok) throw new Error(`The studio refused the state (${response.status}).`);
  }

  async function send(isRetry = false) {
    timer = null;
    status.set('saving');
    try {
      await put();
      status.set('saved');
    } catch (error) {
      if (isRetry) {
        console.warn('Could not save what is on screen:', error);
        status.set('error');
      } else if (timer === null) {
        timer = setTimeout(() => send(true), retryMs);
      }
    }
  }

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(() => send(), delayMs);
  }

  function save(patch) {
    state.update((current) => mergeDeep(current, patch));
    if (loaded) schedule();
    else unsaved = mergeDeep(unsaved, patch);
  }

  async function readStored() {
    for (let wait = loadRetryMs; ; wait = Math.min(wait * 2, loadRetryMaxMs)) {
      try {
        const response = await fetchImpl(STATE_URL, { cache: 'no-store' });
        if (response.status === 404) return { schema: STATE_SCHEMA };
        if (response.ok) {
          const stored = await response.json();
          return isPlainObject(stored) ? stored : { schema: STATE_SCHEMA };
        }
        console.warn(`Could not read the saved state (${response.status}); trying again.`);
      } catch (error) {
        console.warn('Could not read the saved state; trying again.', error);
      }
      await new Promise((resolve) => setTimeout(resolve, wait));
    }
  }

  async function load() {
    const stored = await readStored();
    state.set(mergeDeep(stored, unsaved));
    const pending = Object.keys(unsaved).length > 0;
    loaded = true;
    unsaved = {};
    ready.set(true);
    if (pending) schedule();
  }

  return { state, status, ready, save, load };
}

const client = createStateClient();

export const state = client.state;
export const saveStatus = client.status;
export const stateReady = client.ready;
export const saveState = client.save;
export const loadState = client.load;
