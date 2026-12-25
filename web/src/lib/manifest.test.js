import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { changedTabs, clearDot, markDots, pollManifest, revs } from './manifest.js';

function manifest(revisions, schema = 1) {
  const tabs = {};
  for (const [tab, rev] of Object.entries(revisions)) {
    tabs[tab] = rev ? { rev, status: 'ready', note: `${tab} ${rev}` } : { rev: 0, status: 'later', hint: `${tab} later` };
  }
  return { schema, tabs };
}

function reply(body, { status = 200, etag = '"e1"', lastModified = null } = {}) {
  const headers = new Map([['etag', etag], ['last-modified', lastModified]]);
  return { ok: status >= 200 && status < 300, status, headers: { get: (k) => headers.get(k.toLowerCase()) ?? null },
           json: async () => body };
}

describe('changedTabs', () => {
  it('reports every tab on the first look', () => {
    expect(changedTabs(null, { figures: 0, scene: 2 })).toEqual(['figures', 'scene']);
  });
  it('reports a tab once when its rev rises, never when it stays', () => {
    expect(changedTabs({ figures: 0, scene: 2 }, { figures: 1, scene: 2 })).toEqual(['figures']);
    expect(changedTabs({ figures: 1, scene: 2 }, { figures: 1, scene: 2 })).toEqual([]);
  });
  it('also reports a tab whose rev went back (the manifest was started afresh)', () => {
    expect(changedTabs({ scene: 5 }, { scene: 1 })).toEqual(['scene']);
  });
});

describe('update dots', () => {
  it('marks changed tabs except the one on screen, and not on the first load', () => {
    expect([...markDots(new Set(), ['scene', 'box'], 'scene')]).toEqual(['box']);
    expect([...markDots(new Set(), ['scene', 'box'], 'scene', true)]).toEqual([]);
  });
  it('keeps old dots until the tab is visited', () => {
    const dots = markDots(new Set(['print']), ['box'], 'figures');
    expect([...dots].sort()).toEqual(['box', 'print']);
    expect([...clearDot(dots, 'box')]).toEqual(['print']);
    expect([...dots].sort()).toEqual(['box', 'print']);   // pure: the old set is untouched
  });
  it('does not mark a tab whose only change is staying "later"', () => {
    expect([...markDots(new Set(), ['box'], 'figures', false, { box: { status: 'later' } })]).toEqual([]);
  });
});

describe('pollManifest', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('calls onChange once per tab whose rev rose, and sends If-None-Match', async () => {
    const answers = [
      reply(manifest({ figures: 0, scene: 1 }), { etag: '"a"' }),
      reply(null, { status: 304, etag: '"a"' }),
      reply(manifest({ figures: 0, scene: 2 }), { etag: '"b"' }),
    ];
    const fetchImpl = vi.fn(async () => answers.shift());
    const onChange = vi.fn();
    const stop = pollManifest(onChange, 2000, { fetchImpl });
    await vi.advanceTimersByTimeAsync(0);
    expect(onChange.mock.calls.map((c) => [c[0], c[2].initial])).toEqual([['figures', true], ['scene', true]]);
    expect(onChange.mock.calls[1][1].note).toBe('scene 1');
    onChange.mockClear();
    await vi.advanceTimersByTimeAsync(2000);                 // 304: nothing new
    expect(onChange).not.toHaveBeenCalled();
    expect(fetchImpl.mock.calls[1][1].headers['If-None-Match']).toBe('"a"');
    await vi.advanceTimersByTimeAsync(2000);
    expect(onChange.mock.calls.map((c) => [c[0], c[2].initial])).toEqual([['scene', false]]);
    stop();
    await vi.advanceTimersByTimeAsync(10000);
    expect(fetchImpl).toHaveBeenCalledTimes(3);
  });

  it('a 200 with the same revs (the server has no ETag) changes nothing', async () => {
    const fetchImpl = vi.fn(async () => reply(manifest({ figures: 1 }), { etag: null }));
    const onChange = vi.fn();
    const stop = pollManifest(onChange, 2000, { fetchImpl });
    await vi.advanceTimersByTimeAsync(4100);
    expect(fetchImpl).toHaveBeenCalledTimes(3);
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(fetchImpl.mock.calls[2][1].headers).toEqual({});
    stop();
  });

  it('a 404 counts as a fresh project', async () => {
    const fetchImpl = vi.fn(async () => reply(null, { status: 404 }));
    const onChange = vi.fn();
    const stop = pollManifest(onChange, 2000, { fetchImpl, fresh: manifest({ figures: 0, scene: 0 }) });
    await vi.advanceTimersByTimeAsync(0);
    expect(onChange.mock.calls.map((c) => [c[0], c[1].status])).toEqual([['figures', 'later'], ['scene', 'later']]);
    stop();
  });

  it('reports a lost server and keeps trying, then recovers', async () => {
    const fetchImpl = vi.fn().mockRejectedValueOnce(new TypeError('Failed to fetch'))
      .mockResolvedValueOnce(reply(manifest({ figures: 0 })));
    const onStatus = vi.fn();
    const stop = pollManifest(() => {}, 2000, { fetchImpl, onStatus });
    await vi.advanceTimersByTimeAsync(0);
    expect(onStatus).toHaveBeenLastCalledWith(expect.objectContaining({ ok: false }));
    await vi.advanceTimersByTimeAsync(2000);
    expect(onStatus).toHaveBeenLastCalledWith(expect.objectContaining({ ok: true, schemaMismatch: false }));
    stop();
  });

  it('flags another schema and delivers nothing', async () => {
    const fetchImpl = vi.fn(async () => reply(manifest({ figures: 3 }, 2)));
    const onChange = vi.fn();
    const onStatus = vi.fn();
    const stop = pollManifest(onChange, 2000, { fetchImpl, onStatus });
    await vi.advanceTimersByTimeAsync(0);
    expect(onChange).not.toHaveBeenCalled();
    expect(onStatus).toHaveBeenLastCalledWith(expect.objectContaining({ ok: true, schemaMismatch: true }));
    stop();
  });

  it('passes the Last-Modified time on', async () => {
    const fetchImpl = vi.fn(async () => reply(manifest({ figures: 1 }), { lastModified: 'Wed, 02 Dec 2026 13:32:00 GMT' }));
    const onStatus = vi.fn();
    const stop = pollManifest(() => {}, 2000, { fetchImpl, onStatus });
    await vi.advanceTimersByTimeAsync(0);
    expect(onStatus.mock.lastCall[0].lastModified.toISOString()).toBe('2026-12-02T13:32:00.000Z');
    stop();
  });
});

describe('revs', () => {
  it('maps tab to rev', () => {
    expect(revs(manifest({ figures: 0, box: 4 }))).toEqual({ figures: 0, box: 4 });
  });
});

describe('version mismatch', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('stays flagged on the next polls (the ETag of a mismatched manifest is not kept)', async () => {
    const fetchImpl = vi.fn(async (url, init) => (init.headers['If-None-Match'] === '"m"'
      ? reply(null, { status: 304, etag: '"m"' })
      : reply(manifest({ figures: 3 }, 2), { etag: '"m"' })));
    const onStatus = vi.fn();
    const stop = pollManifest(() => {}, 2000, { fetchImpl, onStatus });
    await vi.advanceTimersByTimeAsync(0);
    await vi.advanceTimersByTimeAsync(2000);
    await vi.advanceTimersByTimeAsync(2000);
    expect(fetchImpl).toHaveBeenCalledTimes(3);
    expect(fetchImpl.mock.calls.map((c) => c[1].headers)).toEqual([{}, {}, {}]);
    expect(onStatus.mock.calls.map((c) => c[0].schemaMismatch)).toEqual([true, true, true]);
    stop();
  });
});
