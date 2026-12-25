import { describe, expect, it } from 'vitest';
import {
  answerFor, answerLabel, answerPatch, arrange, isAnswered, isTextOption, ownAnswer, pickAnswer, pickedLabels, quoted,
  togglePick, views, waitingCount, KEEP_MS, stillKept,
} from './choices.js';

const bench = {
  id: 'bench-colour', key: 'k1', many: false,
  options: [
    { id: 'brown', label: 'Brown', images: ['renders/a.png'], model: null },
    { id: 'green', label: 'Dark green', images: [], model: { file: 'model/g.ldr', packed: { file: 'studio/models/g.ldr', index: 'i' } } },
    { id: 'blue', label: 'Blue', images: [], model: null },
  ],
};
const cat = { id: 'cat-spot', key: 'k2', many: true, options: [{ id: 'bench', label: 'On the bench' }, { id: 'tree', label: 'Under the tree' }] };

describe('answers', () => {
  it('reads a current answer and drops unknown ids', () => {
    const answers = { 'bench-colour': { picked: ['green', 'gone'], comment: 'darker', key: 'k1' } };
    expect(answerFor(bench, answers)).toEqual({ picked: ['green'], comment: 'darker', own: '', stale: false });
    expect(isAnswered(bench, answers)).toBe(true);
  });
  it('an answer to other options is stale and counts as none', () => {
    const answers = { 'bench-colour': { picked: ['green'], comment: 'x', key: 'old' } };
    expect(answerFor(bench, answers)).toEqual({ picked: [], comment: '', own: '', stale: true });
    expect(isAnswered(bench, answers)).toBe(false);
  });
  it('no answer, or only a comment, is open', () => {
    expect(answerFor(bench, undefined)).toEqual({ picked: [], comment: '', own: '', stale: false });
    expect(isAnswered(bench, { 'bench-colour': { picked: [], comment: 'hmm', key: 'k1' } })).toBe(false);
  });
});

describe('arrange and badge', () => {
  const answers = { 'cat-spot': { picked: ['tree'], key: 'k2' } };
  it('puts answered decisions into the history, keeping the order', () => {
    expect(arrange([cat, bench], answers)).toEqual({ open: [bench], done: [cat] });
    expect(waitingCount([cat, bench], answers)).toBe(1);
    expect(waitingCount(undefined, answers)).toBe(0);
  });
  it('keeps a decision answered on this visit on top for a moment, then moves it to Decided', () => {
    const kept = new Map([['cat-spot', 1000]]);
    expect(arrange([cat, bench], answers, kept, 1000 + KEEP_MS - 1)).toEqual({ open: [cat, bench], done: [] });
    expect(arrange([cat, bench], answers, kept, 1000 + KEEP_MS)).toEqual({ open: [bench], done: [cat] });
    expect(stillKept(kept, 1000 + KEEP_MS).size).toBe(0);
    expect(stillKept(kept, 1001).get('cat-spot')).toBe(1000);
  });
  it('keeps the decision the user is typing in on top, however long it takes', () => {
    const kept = new Map([['cat-spot', 0]]);
    expect(arrange([cat, bench], answers, kept, 10 * KEEP_MS, 'cat-spot').open).toEqual([cat, bench]);
    expect(arrange([cat, bench], answers, new Map(), 0, 'cat-spot').open).toEqual([cat, bench]);
  });
  it('counts only open decisions in the badge', () => {
    expect(waitingCount([cat, bench], answers)).toBe(1);
    expect(waitingCount([cat, bench], { ...answers, 'bench-colour': { picked: ['brown'], key: bench.key } })).toBe(0);
  });
});

describe('picking', () => {
  it('one choice replaces, many toggles in option order', () => {
    expect(togglePick(bench, ['brown'], 'blue')).toEqual(['blue']);
    expect(togglePick(cat, ['tree'], 'bench')).toEqual(['bench', 'tree']);
    expect(togglePick(cat, ['bench', 'tree'], 'tree')).toEqual(['bench']);
  });
  it('builds the state patch with the key', () => {
    expect(answerPatch(bench, ['blue'], 'ok', 'T')).toEqual({ choices: { 'bench-colour': { picked: ['blue'], comment: 'ok', key: 'k1', time: 'T' } } });
  });
  it('labels', () => {
    expect(pickedLabels(cat, ['tree', 'bench'])).toBe('On the bench + Under the tree');
  });
});

describe('views', () => {
  it('lists pictures, then the model', () => {
    expect(views(bench.options[0])).toEqual([{ kind: 'image', file: 'renders/a.png' }]);
    expect(views(bench.options[1])).toEqual([{ kind: 'model', file: 'model/g.ldr', packed: { file: 'studio/models/g.ldr', index: 'i' } }]);
    expect(views(bench.options[2])).toEqual([]);
  });
});

// example texts, invented for the park set
const tagline = {
  id: 'tagline', key: 'k3', many: false, own: true,
  options: [
    { id: 'a', label: 'A bench, a tree\nand one polite cat.', text: 'A bench, a tree\nand one polite cat.', images: [], model: null },
    { id: 'b', label: 'Short', text: 'Sunny days.', images: [], model: null },
  ],
};
const names = { ...tagline, id: 'names', key: 'k4', many: true };

describe('text options and own wording', () => {
  it('own wording alone answers a decision that offers it', () => {
    const answers = { tagline: { picked: [], own: 'Our park.', key: 'k3' } };
    expect(answerFor(tagline, answers)).toEqual({ picked: [], comment: '', own: 'Our park.', stale: false });
    expect(isAnswered(tagline, answers)).toBe(true);
    expect(isAnswered(tagline, { tagline: { picked: [], own: '  ', key: 'k3' } })).toBe(false);
    expect(isAnswered(bench, { 'bench-colour': { picked: [], own: 'purple', key: 'k1' } })).toBe(false);
    expect(answerFor(tagline, { tagline: { own: 'x', key: 'old' } }).stale).toBe(true);
  });
  it('one pick: writing clears the option, picking clears the wording', () => {
    const picked = { picked: ['a'], own: '' };
    expect(ownAnswer(tagline, picked, 'Our park.')).toEqual({ picked: [], own: 'Our park.' });
    expect(ownAnswer(tagline, picked, '')).toEqual({ picked: ['a'], own: '' });
    expect(pickAnswer(tagline, { picked: [], own: 'Our park.' }, 'b')).toEqual({ picked: ['b'], own: '' });
  });
  it('many: the wording comes on top of the picks', () => {
    expect(ownAnswer(names, { picked: ['a'], own: '' }, 'Rex')).toEqual({ picked: ['a'], own: 'Rex' });
    expect(pickAnswer(names, { picked: ['a'], own: 'Rex' }, 'b')).toEqual({ picked: ['a', 'b'], own: 'Rex' });
  });
  it('records own only where offered', () => {
    expect(answerPatch(tagline, [], '', 'T', 'Our park.')).toEqual(
      { choices: { tagline: { picked: [], comment: '', key: 'k3', time: 'T', own: 'Our park.' } } });
    expect(answerPatch(bench, ['blue'], '', 'T', 'ignored').choices['bench-colour']).not.toHaveProperty('own');
  });
  it('names text options by their wording', () => {
    expect(isTextOption(tagline.options[1])).toBe(true);
    expect(isTextOption(bench.options[0])).toBe(false);
    expect(quoted(' Sunny days. ')).toBe('\u201cSunny days.\u201d');
    expect(pickedLabels(tagline, ['b'])).toBe('\u201cSunny days.\u201d');
    expect(answerLabel(names, { picked: ['b'], own: 'Rex' })).toBe('\u201cSunny days.\u201d + My own: \u201cRex\u201d');
    expect(answerLabel(tagline, { picked: [], own: 'Our park.' })).toBe('My own: \u201cOur park.\u201d');
  });
});
