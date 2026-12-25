import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { get } from 'svelte/store';
import { createStateClient, mergeDeep } from './state.js';

const ok = () => ({ ok: true, status: 200, json: async () => ({ ok: true }) });
const missing = () => ({ ok: false, status: 404, json: async () => ({}) });

/** fetch stub: GET state.json answers `onGet()` (default 404), PUT answers `onPut()` (default 200). */
function server({ onGet = missing, onPut = ok } = {}) {
  return vi.fn(async (url, init = {}) => (init.method === 'PUT' ? onPut() : onGet()));
}
const puts = (fetchImpl) => fetchImpl.mock.calls.filter((c) => c[1]?.method === 'PUT');

async function loaded(options) {
  const client = createStateClient(options);
  await client.load();
  return client;
}

describe('mergeDeep', () => {
  it('merges objects, replaces arrays and scalars, keeps the inputs untouched', () => {
    const base = { figures: { Anna: { combo: { hair: 'H1', head: 'F1' } } }, box: { styles: ['A', 'B'] } };
    const merged = mergeDeep(base, { figures: { Anna: { combo: { hair: 'H2' } }, Ben: { combo: {} } }, box: { styles: ['C'] } });
    expect(merged).toEqual({ figures: { Anna: { combo: { hair: 'H2', head: 'F1' } }, Ben: { combo: {} } }, box: { styles: ['C'] } });
    expect(base.figures.Anna.combo.hair).toBe('H1');
  });
  it('null replaces a value', () => {
    expect(mergeDeep({ scene: { compare: 'v2' } }, { scene: { compare: null } })).toEqual({ scene: { compare: null } });
  });
});

describe('state client', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('is ready only once the saved state has been read', async () => {
    const client = createStateClient({ fetchImpl: server() });
    expect(get(client.ready)).toBe(false);
    await client.load();
    expect(get(client.ready)).toBe(true);
  });

  it('debounces 400 ms and merges the patches into one PUT of the whole state', async () => {
    const fetchImpl = server();
    const client = await loaded({ fetchImpl });
    client.save({ tutorial: { page: 2 } });
    client.save({ figures: { Anna: { combo: { hair: 'H1' } } } });
    await vi.advanceTimersByTimeAsync(300);
    client.save({ figures: { Ben: { combo: { hair: 'H4' } } } });
    await vi.advanceTimersByTimeAsync(399);
    expect(puts(fetchImpl)).toHaveLength(0);
    await vi.advanceTimersByTimeAsync(1);
    expect(puts(fetchImpl)).toHaveLength(1);
    const [url, init] = puts(fetchImpl)[0];
    expect([url, init.method, init.headers['Content-Type']]).toEqual(['/api/state', 'PUT', 'application/json']);
    expect(JSON.parse(init.body)).toEqual({ schema: 1, tutorial: { page: 2 },
      figures: { Anna: { combo: { hair: 'H1' } }, Ben: { combo: { hair: 'H4' } } } });
    expect(get(client.status)).toBe('saved');
  });

  it('shows the change at once, before the PUT', () => {
    const client = createStateClient({ fetchImpl: vi.fn(async () => ok()) });
    client.save({ box: { open: true } });
    expect(get(client.state).box).toEqual({ open: true });
  });

  it('a failed PUT keeps the local state and is retried once', async () => {
    const onPut = vi.fn().mockRejectedValueOnce(new TypeError('Failed to fetch')).mockResolvedValueOnce(ok());
    const fetchImpl = server({ onPut });
    const client = await loaded({ fetchImpl, retryMs: 1500 });
    client.save({ tutorial: { page: 5 } });
    await vi.advanceTimersByTimeAsync(400);
    expect(puts(fetchImpl)).toHaveLength(1);
    expect(get(client.state).tutorial).toEqual({ page: 5 });
    await vi.advanceTimersByTimeAsync(1500);
    expect(puts(fetchImpl)).toHaveLength(2);
    expect(JSON.parse(puts(fetchImpl)[1][1].body).tutorial).toEqual({ page: 5 });
    expect(get(client.status)).toBe('saved');
  });

  it('gives up after the one retry, still keeps the state, and says so', async () => {
    const fetchImpl = server({ onPut: () => ({ ok: false, status: 400, json: async () => ({ errors: ['bad'] }) }) });
    const client = await loaded({ fetchImpl, retryMs: 1500 });
    client.save({ tutorial: { page: 5 } });
    await vi.advanceTimersByTimeAsync(10000);
    expect(puts(fetchImpl)).toHaveLength(2);
    expect(get(client.status)).toBe('error');
    expect(get(client.state).tutorial).toEqual({ page: 5 });
  });

  it('loads state.json; a 404 is an empty state', async () => {
    const stored = { schema: 1, tutorial: { page: 3 } };
    let client = createStateClient({ fetchImpl: vi.fn(async () => ({ ok: true, status: 200, json: async () => stored })) });
    await client.load();
    expect(get(client.state)).toEqual(stored);
    client = createStateClient({ fetchImpl: vi.fn(async () => ({ ok: false, status: 404 })) });
    await client.load();
    expect(get(client.state)).toEqual({ schema: 1 });
  });

  it('sends nothing before the saved state is loaded, then one PUT of loaded + patched data', async () => {
    let finish;
    const fetchImpl = vi.fn((url, init = {}) => (init.method === 'PUT' ? Promise.resolve(ok())
      : new Promise((resolve) => { finish = resolve; })));
    const client = createStateClient({ fetchImpl });
    const loading = client.load();
    client.save({ box: { open: true } });
    client.save({ tutorial: { page: 4 } });
    await vi.advanceTimersByTimeAsync(5000);
    expect(puts(fetchImpl)).toHaveLength(0);
    expect(get(client.state).box).toEqual({ open: true });          // shown at once all the same
    finish({ ok: true, status: 200, json: async () => ({ schema: 1, figures: { Anna: { combo: { hair: 'H3' } } } }) });
    await loading;
    await vi.advanceTimersByTimeAsync(400);
    expect(puts(fetchImpl)).toHaveLength(1);
    expect(JSON.parse(puts(fetchImpl)[0][1].body)).toEqual({ schema: 1, figures: { Anna: { combo: { hair: 'H3' } } },
      box: { open: true }, tutorial: { page: 4 } });
  });

  it('retries a failed load with growing waits, and only then saves', async () => {
    const onGet = vi.fn()
      .mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce({ ok: false, status: 500, json: async () => ({}) })
      .mockResolvedValueOnce({ ok: true, status: 200, json: async () => ({ schema: 1, tutorial: { page: 9 } }) });
    const fetchImpl = server({ onGet });
    const client = createStateClient({ fetchImpl, loadRetryMs: 1000 });
    const loading = client.load();
    client.save({ box: { open: false } });
    await vi.advanceTimersByTimeAsync(999);
    expect(onGet).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(onGet).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(1999);                          // the second wait is twice as long
    expect(onGet).toHaveBeenCalledTimes(2);
    expect(puts(fetchImpl)).toHaveLength(0);
    await vi.advanceTimersByTimeAsync(1);
    await loading;
    expect(onGet).toHaveBeenCalledTimes(3);
    await vi.advanceTimersByTimeAsync(400);
    expect(JSON.parse(puts(fetchImpl)[0][1].body)).toEqual({ schema: 1, tutorial: { page: 9 }, box: { open: false } });
  });

  it('a save made while loading is not lost', async () => {
    let finish;
    const fetchImpl = vi.fn(() => new Promise((resolve) => { finish = resolve; }));
    const client = createStateClient({ fetchImpl });
    const loading = client.load();
    client.save({ box: { open: true } });
    finish({ ok: true, status: 200, json: async () => ({ schema: 1, tutorial: { page: 3 } }) });
    await loading;
    expect(get(client.state)).toEqual({ schema: 1, tutorial: { page: 3 }, box: { open: true } });
  });
});
