import { describe, expect, it } from 'vitest';
import { TAB_IDS } from './tabs.js';

describe('tabs', () => {
  it('Choices first, then the phase order (figures 2, scene 3, box 6, tutorial 7, print 8)', () => {
    expect(TAB_IDS).toEqual(['figures', 'scene', 'box', 'tutorial', 'print', 'choices']);
  });
});
