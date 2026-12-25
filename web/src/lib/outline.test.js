import { describe, expect, it } from 'vitest';
import { Box3, PerspectiveCamera, Vector3 } from 'three';
import { OUTLINE, outlineSettings, screenRect, srgb } from './outline.js';

describe('outline settings', () => {
  it('reads a hex colour as sRGB channels from 0 to 1', () => {
    expect(srgb('#e3000b')).toEqual([227 / 255, 0, 11 / 255]);
    expect(srgb('ffffff')).toEqual([1, 1, 1]);
  });

  it('is a red line of about 2–3 CSS pixels with a thin dark halo, and a fainter, thinner dashed line for hidden parts', () => {
    const [r, g, b] = srgb(OUTLINE.colour);
    expect(r).toBeGreaterThan(0.8);
    expect(Math.max(g, b)).toBeLessThan(0.1);
    expect(OUTLINE.width).toBeGreaterThanOrEqual(2);
    expect(OUTLINE.width).toBeLessThanOrEqual(3);
    expect(OUTLINE.halo).toBeLessThanOrEqual(1.5);
    expect(OUTLINE.haloAlpha).toBeLessThan(1);
    expect(OUTLINE.hiddenWidth).toBeLessThan(OUTLINE.width);
    expect(OUTLINE.hiddenAlpha).toBeLessThan(1);
  });

  it('scales the widths and dashes with the pixel ratio, up to what the shader looks around', () => {
    expect(outlineSettings(1)).toMatchObject({ radius: 2.5, halo: 1, hiddenRadius: 1.5, dash: 5, reach: 4 });
    expect(outlineSettings(2)).toMatchObject({ radius: 5, halo: 2, hiddenRadius: 3, dash: 10, reach: 7.5 });
    const wide = outlineSettings(4);
    expect(wide.radius + wide.halo).toBeLessThanOrEqual(8);
    expect(outlineSettings(0).radius).toBe(2.5);        // an unknown ratio counts as 1
  });
});

describe('screenRect', () => {
  function camera() {
    const c = new PerspectiveCamera(45, 2, 1, 1000);
    c.position.set(0, 0, 10);
    c.lookAt(0, 0, 0);
    c.updateMatrixWorld();
    return c;
  }

  it('covers the box on screen, widened by the margin and clamped to the canvas', () => {
    const box = new Box3(new Vector3(-1, -1, -1), new Vector3(1, 1, 1));
    const rect = screenRect(box, camera(), 800, 400, 4);
    const centre = [rect.x + rect.width / 2, rect.y + rect.height / 2];
    expect(centre[0]).toBeCloseTo(400, 0);
    expect(centre[1]).toBeCloseTo(200, 0);
    expect(rect.width).toBeGreaterThan(8);
    expect(rect.width).toBeLessThan(200);
    const small = screenRect(box, camera(), 800, 400, 0);
    expect(rect.width - small.width).toBeGreaterThanOrEqual(7);
  });

  it('is the whole canvas when the box reaches behind the camera, and null when it is off screen', () => {
    const around = new Box3(new Vector3(-1, -1, 5), new Vector3(1, 1, 20));
    expect(screenRect(around, camera(), 800, 400, 4)).toEqual({ x: 0, y: 0, width: 800, height: 400 });
    const aside = new Box3(new Vector3(100, -1, -1), new Vector3(102, 1, 1));
    expect(screenRect(aside, camera(), 800, 400, 4)).toBeNull();
  });
});
