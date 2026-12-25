import { describe, expect, it } from 'vitest';
import { PX_PER_MM, bleedRing, changedSinceCheck, checkState, cropMarks, emailLine, facts, fileKind, fileLabel, fileMeta, fitZoom, mbText, mm,
         orderFiles, printState, sheetLayout, shownFile, stepZoom, twinPage, views } from './print.js';

// The park example's print.files entries as box_net.py and instructions.py publish them (overlay lists shortened).
const BOX = {
  file: 'print/box.pdf', kind: 'box', pages: 2, page_mm: [498, 410], trim_mm: [12, 12, 485.5, 398],
  pieces: [{ name: 'net', page_mm: [498, 410], trim_mm: [12, 12, 485.5, 398], cut_mm: [473.5, 386],
             art: 'studio/print/box-net-0123456789.jpg', thumb: 'studio/print/box-net-0123456789-thumb.jpg',
             cut: [[12, 100], [30, 12], [485.5, 12], [485.5, 398]], creases: [[[100, 12], [100, 398]]], perfs: [] }],
  bleed_mm: 3, crop_mm: [5, 11, null], dpi: 300, bytes: 27_912_345, previews: ['print/box_preview.png'],
};
const PARTS = {
  ...BOX, file: 'print/box_SRA3_parts.pdf', pages: 4, page_mm: [268, 410], trim_mm: [12, 12, 255.5, 398],
  pieces: [
    { name: 'part1', page_mm: [268, 410], trim_mm: [12, 12, 255.5, 398], cut_mm: [243.5, 386] },
    { name: 'part2', page_mm: [268, 410], trim_mm: [12, 54, 255.5, 356], cut_mm: [243.5, 302] },
  ],
  bytes: 1_234_567, previews: [],
};
const BOOKLET = {
  file: 'print/instructions.pdf', kind: 'booklet', pages: 8, page_mm: [162, 147], trim_mm: [3, 3, 159, 144],
  pieces: [{ name: 'pages', page_mm: [162, 147], trim_mm: [3, 3, 159, 144], cut_mm: [156, 141] }],
  bleed_mm: 3, crop_mm: null, sheets: [[1], [2], [3], [4], [5], [6], [7], [8]], images: [], dpi: 300, bytes: 9_400_000,
};
const IMPOSED = {
  ...BOOKLET, file: 'print/instructions_imposed.pdf', pages: 4, page_mm: [450, 320], trim_mm: [69, 89.5, 381, 230.5],
  pieces: [{ name: 'pages', page_mm: [450, 320], trim_mm: [69, 89.5, 381, 230.5], cut_mm: [312, 141] }],
  crop_mm: [3.2, 8.2, 0.5], sheets: [[8, 1], [2, 7], [6, 3], [4, 5]],
};

describe('files', () => {
  it('names and orders the files', () => {
    expect([BOX, PARTS, BOOKLET, IMPOSED].map(fileLabel)).toEqual(
      ['Box sheet', 'Box sheet in 2 parts (SRA3)', 'Instructions booklet', 'Booklet sheets for printing']);
    expect(orderFiles([IMPOSED, { file: 'print/zz.pdf' }, BOOKLET, PARTS, BOX]).map((f) => f.file)).toEqual(
      ['print/box.pdf', 'print/box_SRA3_parts.pdf', 'print/instructions.pdf', 'print/instructions_imposed.pdf', 'print/zz.pdf']);
    expect(fileKind('print/box_A3+_parts.pdf')).toBe('parts');
  });

  it('shows the saved file while it is listed, else the first', () => {
    expect(shownFile([BOX, PARTS], 'print/box_SRA3_parts.pdf')).toBe(PARTS);
    expect(shownFile([BOX, PARTS], 'print/gone.pdf')).toBe(BOX);
    expect(shownFile([], 'x')).toBe(null);
    expect(printState('print/box.pdf')).toEqual({ print: { file: 'print/box.pdf' } });
  });

  it('says Ready for a file the print check found nothing in', () => {
    expect(fileMeta(BOX, null)).toEqual({ tone: null, text: '2 pages, 28 MB' });
    expect(fileMeta(BOX, { ok: true, problems: [] })).toEqual({ tone: 'ok', text: 'Ready, 2 pages, 28 MB' });
    const pre = { ok: false, problems: ['box.pdf, page 1: a picture is only 100 dpi', 'instructions_imposed.pdf is not built yet.'] };
    expect(fileMeta(BOX, pre).tone).toBe('warn');
    expect(fileMeta(BOOKLET, pre).tone).toBe('ok');          // instructions_imposed.pdf is another file
    expect(fileMeta(IMPOSED, pre).tone).toBe('warn');
    const perforation = { ok: false, problems: ['box.pdf: The push-tab box needs perforation, but the print shop cannot perforate.'] };
    expect(fileMeta(BOX, perforation).tone).toBe('warn');
    expect(fileMeta(BOOKLET, perforation).tone).toBe('ok');
  });
});

describe('a file changed after the print check', () => {
  const pre = { ok: true, problems: [], passed: ['Every print file is built'], time: '2026-12-05T20:31:00+01:00' };
  const older = { ...BOX, mtime: '2026-12-05T20:30:59+01:00' };
  const newer = { ...BOOKLET, mtime: '2026-12-05T19:31:01+00:00' };   // 20:31:01 at +01:00, other offset

  it('notices the newer file and never says Ready for it or for the check', () => {
    expect(changedSinceCheck(older, pre)).toBe(false);
    expect(changedSinceCheck(newer, pre)).toBe(true);
    expect(changedSinceCheck({ ...BOX, mtime: pre.time }, pre)).toBe(false);      // written in the second it was checked
    expect(changedSinceCheck(BOX, pre)).toBe(false);                               // an old entry without mtime
    expect(fileMeta(older, pre)).toEqual({ tone: 'ok', text: 'Ready, 2 pages, 28 MB' });
    expect(fileMeta(newer, pre)).toEqual({ tone: 'warn', text: 'Changed since the last check, 8 pages, 9.4 MB' });
    expect(checkState([older, newer], pre)).toBe('changed');
    expect(checkState([older], pre)).toBe('ok');
    expect(checkState([older], { ...pre, ok: false, problems: ['x'] })).toBe('problems');
    expect(checkState([older, newer], null)).toBe('none');
  });
});

describe('numbers', () => {
  it('writes millimetres and megabytes as a shop reads them', () => {
    expect([mm(413.5), mm(306), mm(155.99999), mm(3.2)]).toEqual(['413.5', '306', '156', '3.2']);
    expect([mbText(27_912_345), mbText(1_234_567), mbText(400_000)]).toEqual(['28 MB', '1.2 MB', '0.4 MB']);
  });

  it('gives the facts of the park box exactly as the manifest has them', () => {
    expect(facts(BOX)).toEqual([
      ['Document size', '498 × 410 mm'], ['Cut size', '473.5 × 386 mm'], ['Bleed', '3 mm'], ['Resolution', '300 dpi'],
      ['Pages', '2'], ['File size', '28 MB']]);
    expect(emailLine(BOX)).toBe('Document size 498 × 410 mm · Cut size 473.5 × 386 mm · Bleed 3 mm · '
      + 'Crop marks at the cut corners · Page 1 print, page 2 cut and crease lines');
  });

  it('describes the shown piece of a file with several', () => {
    expect(facts(PARTS, 1)[1]).toEqual(['Cut size', '243.5 × 302 mm']);
    expect(emailLine(PARTS, 1)).toBe('Part 2: Document size 268 × 410 mm · Cut size 243.5 × 302 mm · Bleed 3 mm · '
      + 'Crop marks at the cut corners · Page 2 print, page 4 cut and crease lines');
  });

  it('describes the booklets', () => {
    expect(emailLine(BOOKLET)).toBe('Document size 162 × 147 mm · Cut size 156 × 141 mm · Bleed 3 mm · No crop marks · '
      + '8 pages in reading order');
    expect(emailLine(IMPOSED)).toBe('Document size 450 × 320 mm · Cut size 312 × 141 mm (two 156 × 141 mm pages side by '
      + 'side) · Bleed 3 mm · Crop marks at the cut corners · 4 pages: 2 sheets printed on both sides, folded in the '
      + 'middle and stapled');
  });
});

describe('views', () => {
  it('lists art pages, then line pages, of every piece', () => {
    expect(views(BOX)).toEqual([
      { piece: 0, lines: false, label: 'outside', page: 1 }, { piece: 0, lines: true, label: 'cut and crease lines', page: 2 }]);
    expect(views(PARTS).map((v) => [v.page, v.piece, v.lines, v.label])).toEqual([
      [1, 0, false, 'part 1, outside'], [2, 1, false, 'part 2, outside'],
      [3, 0, true, 'part 1, cut and crease lines'], [4, 1, true, 'part 2, cut and crease lines']]);
  });

  it('switches lines on and off for the same piece', () => {
    const list = views(PARTS);
    expect(twinPage(list, 2, true)).toBe(4);
    expect(twinPage(list, 4, false)).toBe(2);
    expect(twinPage(list, 3, true)).toBe(3);
  });

  it('lists booklet pages and imposed sheet sides in print order', () => {
    expect(views(BOOKLET)[2]).toMatchObject({ page: 3, sheet: [3], label: 'booklet page 3' });
    expect(views(IMPOSED).map((v) => v.label)).toEqual([
      'sheet 1 outside, booklet pages 8 and 1', 'sheet 1 inside, booklet pages 2 and 7',
      'sheet 2 outside, booklet pages 6 and 3', 'sheet 2 inside, booklet pages 4 and 5']);
  });
});

describe('drawing', () => {
  it('puts the crop marks where box_net.crop_marks does', () => {
    const marks = cropMarks(BOX.trim_mm, BOX.crop_mm, BOX.page_mm);
    expect(marks).toHaveLength(8);
    expect(marks[0]).toEqual([[7, 12], [1, 12]]);             // top left, horizontal: 5 to 11 mm out
    expect(marks[1]).toEqual([[12, 7], [12, 1]]);
    expect(marks.at(-1)).toEqual([[485.5, 403], [485.5, 409]]);
  });

  it('keeps imposed crop marks off the sheet edge as instructions.mark does', () => {
    const round = (segment) => segment.map((p) => p.map((v) => +v.toFixed(6)));
    const marks = cropMarks([10, 5, 440, 315], [3.2, 8.2, 0.5], [450, 320]);
    expect(round(marks[0])).toEqual([[6.8, 5], [1.8, 5]]);    // 10 mm of room: the full 5 mm
    expect(round(marks[1])).toEqual([[10, 1.8], [10, 0.5]]);  // 5 mm of room: ends 0.5 mm before the edge
    expect(cropMarks([10, 3, 440, 317], [3.2, 8.2, 0.5], [450, 320]).length).toBe(4);   // no room above and below
    expect(cropMarks(BOX.trim_mm, null, BOX.page_mm)).toEqual([]);
  });

  it('draws the bleed band around a trim', () => {
    expect(bleedRing([3, 3, 159, 144], 3)).toBe('M0 0H162V147H0ZM3 3H159V144H3Z');
  });

  it('lays out the pages of a sheet side', () => {
    expect(sheetLayout(BOOKLET, [3])).toEqual([{ n: 3, x: 0, y: 0, w: 162, h: 147, clip: [0, 0, 162, 147] }]);
    const [left, right] = sheetLayout(IMPOSED, [8, 1]);
    expect(left).toEqual({ n: 8, x: 66, y: 86.5, w: 162, h: 147, clip: [66, 86.5, 159, 147] });
    expect(right).toEqual({ n: 1, x: 222, y: 86.5, w: 162, h: 147, clip: [225, 86.5, 159, 147] });
  });
});

describe('zoom', () => {
  it('fits the page and steps through the zoom levels', () => {
    expect(PX_PER_MM).toBeCloseTo(3.7795, 4);
    expect(fitZoom(1000, 800, [498, 410], 24)).toBeCloseTo((800 - 48) / (410 * PX_PER_MM), 6);
    expect(fitZoom(0, 800, [498, 410], 24)).toBe(0);
    expect(stepZoom(0.31, 1)).toBe(0.33);
    expect(stepZoom(0.31, -1)).toBe(0.25);
    expect(stepZoom(1, 1)).toBe(1.25);
    expect(stepZoom(2, 1)).toBe(2);
    expect(stepZoom(0.1, -1)).toBe(0.1);
  });
});
