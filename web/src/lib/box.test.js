import { describe, expect, it } from 'vitest';
import { SIDES, boxState, changedTexts, creases, draftInfo, ease, freshUrl, isMultiline, jobStatus, piecesText, pickerStyles,
         points, shownStyle, sizeText, textLabel, textProblem } from './box.js';
import endFlaps from '../../../tests/fixtures/box_geometry_end_flaps.json';
import lidBase from '../../../tests/fixtures/box_geometry_lid_base.json';

const ALL = ['end_flaps', 'push_tab', 'lid_base'];

describe('pickerStyles', () => {
  it('offers End flaps and Push tab, and Lid and base only when it is the project style', () => {
    expect(pickerStyles(ALL, 'end_flaps')).toEqual(['end_flaps', 'push_tab']);
    expect(pickerStyles(ALL, 'push_tab')).toEqual(['end_flaps', 'push_tab']);
    expect(pickerStyles(ALL, 'lid_base')).toEqual(['end_flaps', 'push_tab', 'lid_base']);
  });

  it('leaves out a style the box could not be built in', () => {
    expect(pickerStyles(['end_flaps', 'lid_base'], 'end_flaps')).toEqual(['end_flaps']);
    expect(pickerStyles([], 'end_flaps')).toEqual([]);
  });
});

describe('shownStyle', () => {
  const offered = ['end_flaps', 'push_tab'];
  it('restores the saved style, else shows the project style, else the first', () => {
    expect(shownStyle(offered, ['push_tab', null], 'end_flaps')).toBe('push_tab');
    expect(shownStyle(offered, undefined, 'push_tab')).toBe('push_tab');
    expect(shownStyle(offered, ['lid_base', null], 'end_flaps')).toBe('end_flaps');     // no longer offered
    expect(shownStyle(offered, null, 'lid_base')).toBe('end_flaps');
    expect(shownStyle([], ['push_tab'], 'end_flaps')).toBe(null);
  });
});

describe('boxState', () => {
  it('saves the one viewed style and the open state in the shape validate_state accepts', () => {
    expect(boxState('push_tab', 1)).toEqual({ box: { styles: ['push_tab', null], open: true } });
    expect(boxState('end_flaps', false)).toEqual({ box: { styles: ['end_flaps', null], open: false } });
  });
});

describe('card text', () => {
  it('writes the size and the pieces', () => {
    expect(sizeText([230, 170, 60])).toBe('230 × 170 × 60 mm');
    expect(sizeText([170.25, 150, 50])).toBe('170.3 × 150 × 50 mm');
    expect(sizeText(undefined)).toBe(null);
    expect(piecesText(endFlaps)).toBe('1 printed sheet');
    expect(piecesText(lidBase)).toBe('2 printed sheets (lid and base)');
    expect(piecesText(null)).toBe(null);
  });
});

describe('drawing helpers', () => {
  it('eases from 0 to 1 symmetrically', () => {
    expect(ease(0)).toBe(0);
    expect(ease(1)).toBe(1);
    expect(ease(0.5)).toBeCloseTo(0.5);
    expect(ease(0.25) + ease(0.75)).toBeCloseTo(1);
    expect(ease(2)).toBe(1);
  });

  it('lists a crease per hinged panel and writes SVG points', () => {
    expect(creases(endFlaps.pieces[0])).toHaveLength(endFlaps.pieces[0].panels.length - 1);
    expect(points([[1, 2], [3.5, 4]])).toBe('1,2 3.5,4');
  });
});

describe('draftInfo', () => {
  it('is null for a finished box', () => {
    expect(draftInfo([])).toBeNull();
    expect(draftInfo(undefined)).toBeNull();
  });

  it('counts the painted sides and lists the missing ones in side order', () => {
    expect(draftInfo(['top', 'left', 'right'])).toEqual({
      painted: 3, total: 6, missing: ['left', 'right', 'top'], text: 'Draft: 3 of 6 sides painted' });
    expect(draftInfo(SIDES).text).toBe('Draft: no side painted yet');
  });
});

describe('freshUrl', () => {
  it('adds the rev so a redrawn texture is fetched again', () => {
    expect(freshUrl('/project/studio/box/a.jpg', 4)).toBe('/project/studio/box/a.jpg?v=4');
    expect(freshUrl('/project/studio/box/a.jpg', 0)).toBe('/project/studio/box/a.jpg');
  });
});

describe('texts panel', () => {
  it('labels keys in words unless the project names them', () => {
    expect(textLabel('set_name')).toBe('Set name');
    expect(textLabel('back-text')).toBe('Back text');
    expect(textLabel('set_name', { set_name: 'Name on the box' })).toBe('Name on the box');
    expect(textLabel('age', { age: ' ' })).toBe('Age');
  });

  it('gives long or multi-line texts a textarea', () => {
    expect(isMultiline('Sunny Park')).toBe(false);
    expect(isMultiline('one\ntwo')).toBe(true);
    expect(isMultiline('x'.repeat(51))).toBe(true);
    expect(isMultiline(null)).toBe(false);
  });

  it('finds the texts the server would refuse', () => {
    expect(textProblem('Sunny Park')).toBeNull();
    expect(textProblem('two\nlines')).toBeNull();
    expect(textProblem('x'.repeat(301))).toMatch(/At most 300/);
    expect(textProblem('a\u0007b')).toMatch(/control/);
    expect(textProblem('a‮b')).toMatch(/control/);
  });

  it('sends only the changed texts of known keys', () => {
    const texts = { set_name: 'Sunny Park', age: null, tagline: 'A cat.' };
    expect(changedTexts(texts, { set_name: 'Sunny Park', age: '', tagline: 'Two cats.', other: 'x' }))
      .toEqual({ tagline: 'Two cats.' });
    expect(changedTexts(texts, { age: '6+' })).toEqual({ age: '6+' });
  });

  it('says what became of the last apply', () => {
    expect(jobStatus(null, true)).toBeNull();
    expect(jobStatus(null, false).tone).toBe('info');
    expect(jobStatus({ state: 'running' }, true)).toMatchObject({ tone: 'busy', text: 'Updating the box…' });
    expect(jobStatus({ state: 'done', output: ['ok'] }, true)).toMatchObject({ tone: 'ok', output: ['ok'] });
    expect(jobStatus({ state: 'failed', error: 'fail.py failed (exit code 1)' }, true).text).toContain('fail.py failed');
    expect(jobStatus({ state: 'saved' }, false).text).toContain('Claude will redraw');
  });
});
