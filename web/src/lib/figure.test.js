import { describe, expect, it } from 'vitest';
import {
  SLOTS,
  assemble,
  candidateAt,
  chosen,
  comboLabel,
  copyText,
  isEmpty,
  isPick,
  isStarred,
  resolveCombo,
  sameCombo,
  stepId,
  toggleStar,
} from './figure.js';

const I = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
const at = (y) => [1, 0, 0, 0, 0, 1, 0, y, 0, 0, 1, 0, 0, 0, 0, 1];
const HAND = [0.985, -0.1202, 0.1202, -23.6904, 0.17, 0.6964, -0.6964, 26.774, 0, 0.707, 0.707, -9.8982, 0, 0, 0, 1];
const rig = { at: { head: at(-24), torso: I, legs: at(32), hand: HAND } };

const c = (id, slotAt, extra = {}) => ({ id, at: slotAt, file: `studio/models/figures/Anna-${id}-abc.ldr`,
  thumb: `studio/models/figures/Anna-${id}-abc.png`, reason: `reason ${id}`, ...extra });
const person = {
  slots: {
    hair: [c('H1', 'head'), c('H2', 'head'), c('H3', 'head')],
    head: [c('F1', 'head'), c('F2', 'head', { textured: true, standin: { part: '3626c.dat', file: 'studio/models/figures/Anna-F2-standin-x.ldr' } })],
    torso: [c('T1', 'torso')],
    legs: [c('L1', 'legs'), c('L2', 'legs')],
    extra: [c('X1', 'hand')],
  },
  pick: { hair: 'H3', head: 'F1', torso: 'T1', legs: 'L2', extra: 'X1' },
};

describe('assemble', () => {
  it('places one part per slot at the rig offset of its candidate', () => {
    const parts = assemble(rig, chosen(person, person.pick));
    expect(parts.map((p) => p.slot)).toEqual(['hair', 'head', 'torso', 'legs', 'extra']);
    expect(parts.map((p) => p.url)).toEqual([
      '/project/studio/models/figures/Anna-H3-abc.ldr',
      '/project/studio/models/figures/Anna-F1-abc.ldr',
      '/project/studio/models/figures/Anna-T1-abc.ldr',
      '/project/studio/models/figures/Anna-L2-abc.ldr',
      '/project/studio/models/figures/Anna-X1-abc.ldr',
    ]);
    expect(parts[0].matrix).toEqual(at(-24));
    expect(parts[1].matrix).toEqual(at(-24));
    expect(parts[2].matrix).toEqual(I);
    expect(parts[3].matrix).toEqual(at(32));
    expect(parts[4].matrix).toEqual(HAND);
  });

  it('shows a printed candidate with its print, its plain stand-in only as the fallback', () => {
    const parts = assemble(rig, chosen(person, { ...person.pick, head: 'F2' }));
    expect(parts[1]).toMatchObject({ slot: 'head', url: '/project/studio/models/figures/Anna-F2-abc.ldr',
      fallback: '/project/studio/models/figures/Anna-F2-standin-x.ldr' });
    expect(parts[0].fallback).toBeNull();
  });

  it('skips empty slots and fails on an unknown rig position', () => {
    expect(assemble(rig, { hair: person.slots.hair[0] }).length).toBe(1);
    expect(() => assemble(rig, { hair: c('H9', 'shoulder') })).toThrow(/shoulder/);
  });
});

describe('combinations', () => {
  it('starts from Claude\'s pick and keeps saved choices that still exist', () => {
    expect(resolveCombo(person, undefined)).toEqual(person.pick);
    expect(resolveCombo(person, { hair: 'H1', legs: 'L9' })).toEqual({ ...person.pick, hair: 'H1' });
  });

  it('works without an extra slot', () => {
    const plain = { slots: { ...person.slots, extra: [] }, pick: { hair: 'H1', head: 'F1', torso: 'T1', legs: 'L1' } };
    expect(resolveCombo(plain, { extra: 'X1' })).toEqual(plain.pick);
    expect(comboLabel(resolveCombo(plain, {}))).toBe('H1 F1 T1 L1');
  });

  it('labels in slot order', () => {
    expect(SLOTS).toEqual(['hair', 'head', 'torso', 'legs', 'extra']);
    const combo = { extra: 'X1', legs: 'L2', torso: 'T1', head: 'F2', hair: 'H3' };
    expect(comboLabel(combo)).toBe('H3 F2 T1 L2 X1');
    expect(copyText('Anna', combo)).toBe('Anna: H3 F2 T1 L2 X1');
  });

  it('steps through a slot and wraps', () => {
    const hair = person.slots.hair;
    expect(stepId(hair, 'H1', 1)).toBe('H2');
    expect(stepId(hair, 'H3', 1)).toBe('H1');
    expect(stepId(hair, 'H1', -1)).toBe('H3');
    expect(stepId(hair, 'H9', 1)).toBe('H1');
    expect(candidateAt(hair, 'H2')).toEqual({ candidate: hair[1], index: 1 });
  });

  it('toggles a star for the combination and tells the pick', () => {
    const combo = { ...person.pick };
    const once = toggleStar([], combo);
    expect(once).toEqual([combo]);
    expect(isStarred(once, { ...combo })).toBe(true);
    expect(toggleStar(once, { ...combo })).toEqual([]);
    expect(isStarred(once, { ...combo, hair: 'H1' })).toBe(false);
    expect(sameCombo({ hair: 'H1' }, { hair: 'H1', extra: undefined })).toBe(true);
    expect(isPick(person, combo)).toBe(true);
    expect(isPick(person, { ...combo, hair: 'H1' })).toBe(false);
  });
});

describe('nothing in hand', () => {
  const empty = { id: 'X0', at: 'hand', file: null, thumb: null, reason: 'Nothing in hand', empty: true };
  const withX0 = { ...person, slots: { ...person.slots, extra: [empty, c('X1', 'hand')] }, pick: { ...person.pick, extra: 'X0' } };

  it('marks X0 as empty and real candidates as not', () => {
    expect(isEmpty(empty)).toBe(true);
    expect(isEmpty(c('X1', 'hand'))).toBe(false);
  });

  it('shows the figure without a held item when X0 is on screen', () => {
    const combo = resolveCombo(withX0, {});
    expect(combo.extra).toBe('X0');
    expect(comboLabel(combo)).toBe('H3 F1 T1 L2 X0');
    expect(assemble(rig, chosen(withX0, combo)).map((p) => p.slot)).toEqual(['hair', 'head', 'torso', 'legs']);
    expect(assemble(rig, chosen(withX0, { ...combo, extra: 'X1' })).map((p) => p.slot)).toContain('extra');
  });
});
