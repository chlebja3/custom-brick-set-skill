import { describe, expect, it } from 'vitest';
import {
  PRESETS, comparedVersion, newestFirst, photoIndex, photoName, presetPosition, publishedNewer, referencePhotos, renderSrc,
  shownVersion,
} from './scene.js';

const versions = [
  { id: 'v1', note: 'first', time: '2026-12-01T10:00:00', packed: { file: 'a.ldr', index: 'a.index.json' } },
  { id: 'v2', note: 'darker path', time: '2026-12-01T11:00:00', packed: null },
  { id: 'v3', note: 'bench', time: '2026-12-01T12:00:00', packed: { file: 'c.ldr', index: 'c.index.json' } },
];

describe('versions', () => {
  it('shows the saved version while it is listed, otherwise the newest', () => {
    expect(shownVersion(versions, 'v1').id).toBe('v1');
    expect(shownVersion(versions, 'v9').id).toBe('v3');
    expect(shownVersion(versions, undefined).id).toBe('v3');
    expect(shownVersion([], 'v1')).toBe(null);
  });
  it('compares only with another listed version', () => {
    expect(comparedVersion(versions, 'v1', 'v3').id).toBe('v1');
    expect(comparedVersion(versions, 'v3', 'v3')).toBe(null);
    expect(comparedVersion(versions, 'v7', 'v3')).toBe(null);
    expect(comparedVersion(versions, null, 'v3')).toBe(null);
  });
  it('lists newest first without changing the manifest list', () => {
    expect(newestFirst(versions).map((v) => v.id)).toEqual(['v3', 'v2', 'v1']);
    expect(versions[0].id).toBe('v1');
  });
  it('notices a newly published version, but not the first look at the list', () => {
    expect(publishedNewer(null, versions)).toBe(null);
    expect(publishedNewer('v3', versions)).toBe(null);
    expect(publishedNewer('v2', versions)).toBe('v3');
    expect(publishedNewer('v3', [])).toBe(null);
  });
});

describe('camera presets', () => {
  it('has front, back, top and three-quarter, in this order', () => {
    expect(PRESETS.map((p) => p.id)).toEqual(['front', 'back', 'top', 'three-quarter']);
    expect(PRESETS.map((p) => p.label)).toEqual(['Front', 'Back', 'Top', '¾']);
  });
  it('puts the camera at the given distance from the target, along the preset direction', () => {
    const at = (id) => presetPosition([10, 20, 30], 100, PRESETS.find((p) => p.id === id).direction);
    const front = at('front');
    const back = at('back');
    const top = at('top');
    expect(Math.hypot(front[0] - 10, front[1] - 20, front[2] - 30)).toBeCloseTo(100);
    expect(front[2]).toBeGreaterThan(30);           // LDraw's front (-z) is +z once the model is flipped for three.js
    expect(back[2]).toBeLessThan(30);
    expect(front[0]).toBeCloseTo(10);
    expect(top[1]).toBeGreaterThan(119);             // straight above, nudged so the orbit controls keep their up
    expect(top[2]).toBeGreaterThan(30);
    const quarter = at('three-quarter');
    expect(quarter[0]).toBeGreaterThan(10);
    expect(quarter[1]).toBeGreaterThan(20);
    expect(quarter[2]).toBeGreaterThan(30);
  });
});

describe('renderSrc', () => {
  const render = { file: 'renders/cam-final.png', thumb: 'studio/renders/cam-final-1a2b-thumb.jpg',
    screen: 'studio/renders/cam-final-1a2b-screen.jpg' };
  it('uses the web-size copies, never the full-size render when they exist', () => {
    expect(renderSrc(render, 'thumb')).toBe('/project/studio/renders/cam-final-1a2b-thumb.jpg');
    expect(renderSrc(render, 'screen')).toBe('/project/studio/renders/cam-final-1a2b-screen.jpg');
  });
  it('falls back to the file for a render published before the copies', () => {
    expect(renderSrc({ file: 'renders/old.png' }, 'thumb')).toBe('/project/renders/old.png');
  });
});

describe('reference photos', () => {
  it('lists the scene photos inside photos/, once each, and nothing without them', () => {
    expect(referencePhotos({ reference_photos: ['photos/park.jpg', 'photos/park.jpg', 'photos/pond.png'] }))
      .toEqual(['photos/park.jpg', 'photos/pond.png']);
    expect(referencePhotos({ reference_photos: ['renders/a.png', 3, null, '', 'photos/a.webp'] })).toEqual(['photos/a.webp']);
    expect(referencePhotos({ versions: [] })).toEqual([]);
    expect(referencePhotos({ reference_photos: 'photos/park.jpg' })).toEqual([]);
    expect(referencePhotos(undefined)).toEqual([]);
  });

  it('keeps the chosen photo while it exists, else the first', () => {
    const photos = ['photos/a.jpg', 'photos/b.jpg'];
    expect(photoIndex(photos, 1)).toBe(1);
    expect(photoIndex(photos, 2)).toBe(0);
    expect(photoIndex(photos, -1)).toBe(0);
    expect(photoIndex(photos, null)).toBe(0);
    expect(photoIndex([], 0)).toBe(0);
  });

  it('names a photo by its file', () => {
    expect(photoName('photos/our park.jpg')).toBe('our park');
    expect(photoName('photos/trip/front.view.png')).toBe('front.view');
    expect(photoName('photos/.hidden')).toBe('.hidden');
  });
});
