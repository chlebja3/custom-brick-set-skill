// The Print tab's plain logic: file names and order, the preview pages of a file, the facts and the email line,
// crop marks, the bleed band, the imposed-sheet layout and zoom. Every size is in the PDF's page millimetres.

export const PX_PER_MM = 96 / 25.4;      // CSS pixels per millimetre (CSS says 96 px per inch)
export const ZOOM_STEPS = [0.1, 0.15, 0.2, 0.25, 0.33, 0.5, 0.67, 0.75, 1, 1.25, 1.5, 2];
const ORDER = ['box', 'parts', 'booklet', 'imposed'];

const base = (file) => file.split('/').pop();

/** What a print file is: box | parts | booklet | imposed | other. */
export function fileKind(file) {
  const name = base(file);
  if (name === 'box.pdf') return 'box';
  if (/^box_.+_parts\.pdf$/.test(name)) return 'parts';
  if (name === 'instructions.pdf') return 'booklet';
  if (name === 'instructions_imposed.pdf') return 'imposed';
  return 'other';
}

/** The file's name in plain words. */
export function fileLabel(entry) {
  const kind = fileKind(entry.file);
  if (kind === 'box') return 'Box sheet';
  if (kind === 'parts') {
    const sheet = base(entry.file).slice(4, -10);
    return `Box sheet in ${entry.pieces?.length ?? 2} parts (${sheet})`;
  }
  if (kind === 'booklet') return 'Instructions booklet';
  if (kind === 'imposed') return 'Booklet sheets for printing';
  return base(entry.file);
}

/** The files in a fixed order: box, box parts, booklet, imposed booklet, anything else by name. */
export function orderFiles(files) {
  const rank = (entry) => {
    const at = ORDER.indexOf(fileKind(entry.file));
    return at < 0 ? ORDER.length : at;
  };
  return [...(files ?? [])].sort((a, b) => rank(a) - rank(b) || a.file.localeCompare(b.file));
}

/** The file on screen: the saved one if it is still listed, else the first. */
export function shownFile(files, saved) {
  return files.find((entry) => entry.file === saved) ?? files[0] ?? null;
}

/** The state.json patch for the file on screen. */
export function printState(file) {
  return { print: { file } };
}

/** A millimetre value as the shop reads it: at most one decimal, no trailing zero. */
export function mm(value) {
  return String(+Number(value).toFixed(1));
}

export function sizeText([w, h]) {
  return `${mm(w)} × ${mm(h)} mm`;
}

/** File size in MB (1 MB = 1,000,000 bytes): whole from 10 MB, else one decimal. */
export function mbText(bytes) {
  const mb = bytes / 1e6;
  return `${mb >= 10 ? Math.round(mb) : +mb.toFixed(1) || 0.1} MB`;
}

const pieceName = (name) => (name === 'net' || name === 'pages' ? '' : name.replace(/^part(\d+)$/, 'part $1'));

/**
 * The PDF's pages as previews, in order: {page (1-based), piece (index), lines, label, sheet}.
 * Box files: the art page of every piece, then the same pieces with cut and crease lines. Booklets: one booklet page
 * per PDF page; imposed: one sheet side per PDF page, sheet = [left, right] booklet page numbers.
 */
export function views(entry) {
  if (!entry) return [];
  const pieces = entry.pieces ?? [];
  if (entry.kind === 'box') {
    const many = pieces.length > 1;
    return [false, true].flatMap((lines) => pieces.map((piece, i) => ({
      piece: i,
      lines,
      label: `${many ? `${pieceName(piece.name)}, ` : ''}${lines ? 'cut and crease lines' : 'outside'}`,
    }))).map((view, n) => ({ ...view, page: n + 1 }));
  }
  if (entry.kind === 'booklet') {
    const imposed = entry.sheets?.some((sheet) => sheet.length === 2);
    return (entry.sheets ?? []).map((sheet, n) => ({
      page: n + 1,
      piece: 0,
      lines: false,
      sheet,
      label: imposed
        ? `sheet ${Math.floor(n / 2) + 1} ${n % 2 ? 'inside' : 'outside'}, booklet pages ${sheet[0]} and ${sheet[1]}`
        : `booklet page ${sheet[0]}`,
    }));
  }
  return [];
}

/** The page with the other choice of lines for the same piece (box files), else the same page. */
export function twinPage(list, page, lines) {
  const at = list.find((view) => view.page === page);
  if (!at) return page;
  return list.find((view) => view.piece === at.piece && view.lines === lines)?.page ?? page;
}

function pagesSentence(entry, list, piece) {
  if (entry.kind === 'box') {
    const art = list.find((v) => v.piece === piece && !v.lines).page;
    const lines = list.find((v) => v.piece === piece && v.lines).page;
    return `Page ${art} print, page ${lines} cut and crease lines`;
  }
  if (fileKind(entry.file) === 'imposed') {
    return `${entry.pages} pages: ${entry.pages / 2} sheets printed on both sides, folded in the middle and stapled`;
  }
  return `${entry.pages} pages in reading order`;
}

/** The facts card rows [term, value] for the shown piece. */
export function facts(entry, piece = 0) {
  const shown = entry.pieces?.[piece] ?? entry;
  return [
    ['Document size', sizeText(shown.page_mm ?? entry.page_mm)],
    ['Cut size', sizeText(shown.cut_mm)],
    ['Bleed', `${mm(entry.bleed_mm)} mm`],
    ['Resolution', `${entry.dpi} dpi`],
    ['Pages', String(entry.pages)],
    ['File size', mbText(entry.bytes)],
  ];
}

/**
 * The plain line to paste into an email to the print shop, for the shown piece, e.g. "Document size 438 × 330 mm ·
 * Cut size 413.5 × 306 mm · Bleed 3 mm · Crop marks at the cut corners · Page 1 print, page 2 cut and crease lines".
 */
export function emailLine(entry, piece = 0) {
  const shown = entry.pieces?.[piece] ?? entry;
  const list = views(entry);
  const named = entry.kind === 'box' && entry.pieces.length > 1 ? `${pieceName(shown.name).replace(/^./, (c) => c.toUpperCase())}: ` : '';
  const cut = fileKind(entry.file) === 'imposed'
    ? `Cut size ${sizeText(shown.cut_mm)} (two ${sizeText([shown.cut_mm[0] / 2, shown.cut_mm[1]])} pages side by side)`
    : `Cut size ${sizeText(shown.cut_mm)}`;
  return [
    `${named}Document size ${sizeText(shown.page_mm ?? entry.page_mm)}`,
    cut,
    `Bleed ${mm(entry.bleed_mm)} mm`,
    entry.crop_mm ? 'Crop marks at the cut corners' : 'No crop marks',
    pagesSentence(entry, list, piece),
  ].join(' · ');
}

/**
 * Crop mark segments [[x1, y1], [x2, y2]] as the PDF has them: two per trim corner on the trim edge lines, from
 * crop[0] to crop[1] mm away from the corner; with crop[2] (an edge gap), a mark ends at least that far from the page
 * edge, and a mark with no room is left out.
 */
export function cropMarks(trim, crop, page) {
  if (!crop || !trim) return [];
  const [x0, y0, x1, y1] = trim;
  const [from, to, gap] = crop;
  const [w, h] = page;
  const marks = [];
  const end = (room) => (gap == null ? to : Math.min(to, room - gap));
  for (const [x, sx] of [[x0, -1], [x1, 1]]) {
    for (const [y, sy] of [[y0, -1], [y1, 1]]) {
      const ex = end(sx < 0 ? x : w - x);
      const ey = end(sy < 0 ? y : h - y);
      if (ex > from) marks.push([[x + sx * from, y], [x + sx * ex, y]]);
      if (ey > from) marks.push([[x, y + sy * from], [x, y + sy * ey]]);
    }
  }
  return marks;
}

/** SVG path data of the bleed band around a rectangular trim: trim + bleed outside, the trim cut out (even-odd). */
export function bleedRing(trim, bleed) {
  const [x0, y0, x1, y1] = trim;
  const r = (a, b, c, d) => `M${a} ${b}H${c}V${d}H${a}Z`;
  return `${r(x0 - bleed, y0 - bleed, x1 + bleed, y1 + bleed)}${r(x0, y0, x1, y1)}`;
}

/**
 * Where the booklet page images go on a PDF page: [{n, x, y, w, h, clip: [x, y, w, h]}] in page mm. A page image is
 * the trimmed page plus its bleed. A plain page fills the PDF page; on an imposed sheet the two pages meet at the fold,
 * each keeping only its outer bleed (as instructions.spread lays them out).
 */
export function sheetLayout(entry, sheet) {
  const [pw, ph] = entry.page_mm;
  if (sheet.length === 1) return [{ n: sheet[0], x: 0, y: 0, w: pw, h: ph, clip: [0, 0, pw, ph] }];
  const [x0, y0, x1, y1] = entry.trim_mm;
  const b = entry.bleed_mm;
  const w = (x1 - x0) / 2;
  const h = y1 - y0;
  return [
    { n: sheet[0], x: x0 - b, y: y0 - b, w: w + 2 * b, h: h + 2 * b, clip: [x0 - b, y0 - b, w + b, h + 2 * b] },
    { n: sheet[1], x: x0 + w - b, y: y0 - b, w: w + 2 * b, h: h + 2 * b, clip: [x0 + w, y0 - b, w + b, h + 2 * b] },
  ];
}

/** The zoom (1 = 1:1) at which a page of w × h mm fits a box of width × height px with `pad` px around it. */
export function fitZoom(width, height, [w, h], pad) {
  if (!(width > 0 && height > 0)) return 0;
  return Math.max(0.01, Math.min((width - 2 * pad) / (w * PX_PER_MM), (height - 2 * pad) / (h * PX_PER_MM)));
}

/** The next zoom step above (direction 1) or below (-1) the current zoom. */
export function stepZoom(zoom, direction) {
  if (direction > 0) return ZOOM_STEPS.find((z) => z > zoom + 1e-6) ?? ZOOM_STEPS.at(-1);
  return [...ZOOM_STEPS].reverse().find((z) => z < zoom - 1e-6) ?? ZOOM_STEPS[0];
}

/** The problems of the preflight that name this file (each starts with the file's name). */
export function fileProblems(preflight, file) {
  const name = base(file);
  return (preflight?.problems ?? []).filter((p) => [`${name},`, `${name}:`, `${name} `].some((head) => p.startsWith(head)));
}

/** True when the file was written after the last print check (so that check says nothing about it). */
export function changedSinceCheck(entry, preflight) {
  const written = Date.parse(entry?.mtime);
  const checked = Date.parse(preflight?.time);
  return Number.isFinite(written) && Number.isFinite(checked) && written > checked;
}

/** The Print check's state: none (never run) | changed (a file is newer than the check) | ok | problems. */
export function checkState(files, preflight) {
  if (!preflight) return 'none';
  if ((files ?? []).some((entry) => changedSinceCheck(entry, preflight))) return 'changed';
  return preflight.ok ? 'ok' : 'problems';
}

/**
 * The file list's status line, e.g. "Ready, 2 pages, 28 MB": "Ready" once the print check found nothing in it, and
 * "Changed since the last check" for a file written after that check.
 */
export function fileMeta(entry, preflight) {
  const counts = `${entry.pages} ${entry.pages === 1 ? 'page' : 'pages'}, ${mbText(entry.bytes)}`;
  if (!preflight) return { tone: null, text: counts };
  if (changedSinceCheck(entry, preflight)) return { tone: 'warn', text: `Changed since the last check, ${counts}` };
  if (fileProblems(preflight, entry.file).length) return { tone: 'warn', text: `Needs a fix, ${counts}` };
  return { tone: 'ok', text: `Ready, ${counts}` };
}
