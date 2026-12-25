<!--
  Print tab: what goes to the print shop, before anything is sent. The files box_net.py and instructions.py published
  (print.files), each page of the selected file as a preview (web-size art drawn by Python; cut, crease and
  perforation lines, the bleed band and the crop marks drawn here as SVG from the same data the PDF was made from),
  zoom to fit or 1:1, the numbers the shop asks for with a "Copy for email" line, and the result of preflight.py
  (print.preflight). The file on screen is saved to state.json as print.file. Nothing is sent or written from here.
-->
<script>
  import Icon from '../components/Icon.svelte';
  import Placeholder from './Placeholder.svelte';
  import { state as saved, saveState, stateReady } from '../lib/state.js';
  import { points } from '../lib/box.js';
  import { PX_PER_MM, bleedRing, checkState, cropMarks, emailLine, facts, fileLabel, fileMeta, fitZoom, orderFiles, printState,
           sheetLayout, shownFile, stepZoom, twinPage, views, ZOOM_STEPS } from '../lib/print.js';

  let { content } = $props();
  const PAD = 24;                          // px of well around the page at fit

  let files = $derived(orderFiles(content.files));
  let preflight = $derived(content.preflight ?? null);
  let checked = $derived(checkState(files, preflight));     // none | changed | ok | problems
  let entry = $derived($stateReady ? shownFile(files, $saved.print?.file) : files[0] ?? null);
  let list = $derived(views(entry));
  let isBox = $derived(entry?.kind === 'box');

  // The page and the zoom belong to the file on screen; another file starts at its first page, fitted.
  let pageAt = $state({ file: null, page: 1 });
  let zoomAt = $state({ file: null, zoom: 'fit' });
  let page = $derived(pageAt.file === entry?.file ? pageAt.page : 1);
  let view = $derived(list.find((v) => v.page === page) ?? list[0] ?? null);
  let piece = $derived(entry?.pieces?.[view?.piece ?? 0] ?? null);
  let pageMm = $derived(piece?.page_mm ?? entry?.page_mm ?? [210, 297]);
  let zoomMode = $derived(zoomAt.file === entry?.file ? zoomAt.zoom : 'fit');

  let bleed = $state(true);
  let crop = $state(true);
  let lines = $derived(Boolean(view?.lines));
  let hasLines = $derived(isBox && Boolean(piece?.cut));
  let hasCrop = $derived(Boolean(entry?.crop_mm));
  let hasArt = $derived(isBox ? Boolean(piece?.art) : Boolean(entry?.images?.length));

  let wellWidth = $state(0);
  let wellHeight = $state(0);
  let well = $state();
  let fit = $derived(fitZoom(wellWidth, wellHeight, pageMm, PAD));
  let zoom = $derived(zoomMode === 'fit' ? fit : zoomMode);
  let zoomed = $derived(zoomMode !== 'fit' && zoom > fit + 1e-6);

  let marks = $derived(crop && hasCrop ? cropMarks(piece?.trim_mm ?? entry.trim_mm, entry.crop_mm, pageMm) : []);
  let copied = $state(null);               // {at, line} last copied, for the note under the button
  let shownAt = $derived(`${entry?.file}#${view?.page}`);   // the note belongs to the file, page and piece on screen

  // ------------------------------------------------------------------ actions

  function pick(file) {
    if (file !== entry?.file) saveState(printState(file));
    copied = null;
  }

  function onFilesKey(event) {
    const at = files.indexOf(entry);
    const moves = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: files.length - 1 };
    if (!(event.key in moves)) return;
    event.preventDefault();
    const next = files[Math.min(Math.max(moves[event.key], 0), files.length - 1)];
    pick(next.file);
    event.currentTarget.querySelectorAll('[role="option"]')[files.indexOf(next)]?.focus();
  }

  function goPage(next) {
    if (!entry || next < 1 || next > list.length) return;
    pageAt = { file: entry.file, page: next };
    copied = null;
  }

  function setLines(on) {
    if (hasLines) goPage(twinPage(list, view.page, on));
  }

  function setZoom(next) {
    if (!entry) return;
    zoomAt = { file: entry.file, zoom: next };
    if (next !== 'fit' && next > fit) well?.focus({ preventScroll: true });    // arrow keys scroll it
  }

  function onZoomSegKey(event) {
    const order = ['fit', 1];
    if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(event.key)) return;
    event.preventDefault();
    const next = zoomMode === 'fit' ? 1 : 'fit';
    setZoom(next);
    event.currentTarget.querySelectorAll('button')[order.indexOf(next)]?.focus();
  }

  async function copyLine() {
    const line = emailLine(entry, view?.piece ?? 0);
    try {
      await navigator.clipboard.writeText(line);
    } catch {
      const area = document.createElement('textarea');     // no clipboard API (e.g. not a secure context)
      area.value = line;
      document.body.append(area);
      area.select();
      document.execCommand('copy');
      area.remove();
    }
    copied = { at: shownAt, line };
  }

  const thumbOf = (f) => (f.kind === 'box' ? [f.pieces?.[0]?.thumb] : (f.sheets?.[0] ?? []).map((n) => f.images?.[n - 1]?.thumb))
    .filter(Boolean).map((path) => `/project/${path}`);
</script>

{#snippet preview()}
  {@const [w, h] = pageMm}
  {@const b = entry.bleed_mm}
  <svg class="sheet" viewBox="0 0 {w} {h}" width={Math.round(w * zoom * PX_PER_MM)} height={Math.round(h * zoom * PX_PER_MM)}
       role="img" aria-label="{fileLabel(entry)}, page {view.page} of {list.length}: {view.label}">
    <defs>
      <pattern id="pv-hatch" patternUnits="userSpaceOnUse" width="2" height="2" patternTransform="rotate(45)">
        <rect width="2" height="2" fill="#fff" fill-opacity="0.6" />
        <line x1="0" y1="0" x2="0" y2="2" stroke="#6b6659" stroke-width="0.35" stroke-opacity="0.6" />
      </pattern>
      {#if isBox && piece.cut}
        <mask id="pv-outside" maskUnits="userSpaceOnUse" x="0" y="0" width={w} height={h}>
          <rect width={w} height={h} fill="#fff" />
          <polygon points={points(piece.cut)} fill="#000" />
        </mask>
      {/if}
      {#if !isBox}
        {#each sheetLayout(entry, view.sheet) as at, i (i)}
          <clipPath id="pv-clip-{i}"><rect x={at.clip[0]} y={at.clip[1]} width={at.clip[2]} height={at.clip[3]} /></clipPath>
        {/each}
      {/if}
    </defs>
    <rect width={w} height={h} fill="#fff" />
    {#if isBox}
      <image href="/project/{piece.art}" width={w} height={h} preserveAspectRatio="none" />
    {:else}
      {#each sheetLayout(entry, view.sheet) as at, i (i)}
        {@const img = entry.images[at.n - 1]}
        {#if img}
          <image href="/project/{img.screen}" x={at.x} y={at.y} width={at.w} height={at.h} preserveAspectRatio="none"
                 clip-path="url(#pv-clip-{i})" />
        {/if}
      {/each}
    {/if}
    {#if bleed}
      {#if isBox && piece.cut}
        <polygon class="bleed-band" points={points(piece.cut)} fill="none" stroke="url(#pv-hatch)" stroke-width={2 * b}
                 stroke-linejoin="round" mask="url(#pv-outside)" />
      {:else if !isBox}
        <path class="bleed-band" d={bleedRing(entry.trim_mm, b)} fill="url(#pv-hatch)" fill-rule="evenodd" />
      {/if}
    {/if}
    {#if lines}
      <g fill="none" stroke-linejoin="round">
        <polygon points={points(piece.cut)} stroke="var(--c-cut)" stroke-width="0.7" />
        {#each piece.creases ?? [] as [[ax, ay], [bx, by]], i (i)}
          <line x1={ax} y1={ay} x2={bx} y2={by} stroke="var(--c-crease)" stroke-width="0.6" stroke-dasharray="3 2" />
        {/each}
        {#each piece.perfs ?? [] as line, i (i)}
          <polyline points={points(line)} stroke="var(--c-cut)" stroke-width="0.6" stroke-dasharray="1 1.2" />
        {/each}
      </g>
    {/if}
    {#if marks.length}
      <g stroke="#111" stroke-width="0.3">
        {#each marks as [[ax, ay], [bx, by]], i (i)}<line x1={ax} y1={ay} x2={bx} y2={by} />{/each}
      </g>
    {/if}
  </svg>
{/snippet}

{#if !files.length}
  <Placeholder tab="print" label="Print" {content} />
{:else}
  <div class="toolbar-row">
    <div class="print-intro">What goes to the print shop. Nothing is sent from here.</div>
    <div class="hint"><Icon name="chat" /><span><span class="hint-long">Ask Claude to draft the email to the shop, or say</span>{" "}<q>send me the print files</q></span></div>
  </div>

  <section class="print">
    <article class="panel files-panel">
      <div class="panel-head"><h2 class="panel-title">Files</h2></div>
      <ul class="files" role="listbox" aria-label="Print files" tabindex="-1" onkeydown={onFilesKey}>
        {#each files as f (f.file)}
          {@const meta = fileMeta(f, preflight)}
          <li class="file" role="option" aria-selected={f === entry} tabindex={f === entry ? 0 : -1}
              onclick={() => pick(f.file)} onkeydown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(f.file); } }}>
            <span class="file-thumb">
              {#each thumbOf(f) as src (src)}<img {src} alt="" loading="lazy" decoding="async" />{:else}<Icon name="page" />{/each}
            </span>
            <span class="file-name">{fileLabel(f)}</span>
            <span class="file-meta">{#if meta.tone}<span class="file-state" class:warn={meta.tone === 'warn'}></span>{/if}{meta.text}</span>
          </li>
        {/each}
      </ul>
      <p class="files-foot">These are the files Claude made for the print shop. They update here whenever Claude changes them.</p>
    </article>

    <article class="panel preview">
      <div class="preview-bar">
        <button class="toggle" role="switch" aria-checked={lines} disabled={!hasLines} onclick={() => setLines(!lines)}
                title={hasLines ? 'Page with or without the cut and crease lines' : 'This file has no cut or crease lines'}>
          <span class="switch"></span>Cut and crease lines</button>
        <button class="toggle" role="switch" aria-checked={bleed} onclick={() => { bleed = !bleed; }}
                title="Shade the bleed: the art beyond the cut that is trimmed away">
          <span class="switch"></span>Bleed</button>
        <button class="toggle" role="switch" aria-checked={crop && hasCrop} disabled={!hasCrop} onclick={() => { crop = !crop; }}
                title={hasCrop ? 'The marks that show the shop where to cut' : 'This file has no crop marks'}>
          <span class="switch"></span>Crop marks</button>
        <span class="spacer"></span>
        <div class="zoom" role="group" aria-label="Zoom">
          <button class="btn ghost icon-only" aria-label="Zoom out" title="Zoom out" disabled={zoom <= ZOOM_STEPS[0] + 1e-6}
                  onclick={() => setZoom(stepZoom(zoom, -1))}><Icon name="minus" size="sm" /></button>
          <span class="zoom-value" aria-live="polite" title="Of the real size">{Math.round(zoom * 100)}%</span>
          <button class="btn ghost icon-only" aria-label="Zoom in" title="Zoom in" disabled={zoom >= ZOOM_STEPS.at(-1) - 1e-6}
                  onclick={() => setZoom(stepZoom(zoom, 1))}><Icon name="plus" size="sm" /></button>
        </div>
        <!-- svelte-ignore a11y_interactive_supports_focus -->
        <div class="seg" role="radiogroup" aria-label="Zoom to" onkeydown={onZoomSegKey}>
          <button role="radio" aria-checked={zoomMode === 'fit'} tabindex={zoomMode === 1 ? -1 : 0}
                  onclick={() => setZoom('fit')}>Fit</button>
          <button role="radio" aria-checked={zoomMode === 1} tabindex={zoomMode === 1 ? 0 : -1}
                  title="Real size: 1 mm on paper is about 1 mm on screen" onclick={() => setZoom(1)}>1:1</button>
        </div>
      </div>

      <div class="well-wrap">
        <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
        <div class="sheet-well" class:zoomed bind:this={well} bind:clientWidth={wellWidth} bind:clientHeight={wellHeight}
             tabindex={zoomed ? 0 : -1} role="region" aria-label="Page preview, {Math.round(zoom * 100)}% of the real size">
          {#if view && hasArt}
            {#if zoom > 0}{@render preview()}{/if}
          {:else}
            <p class="well-empty">No preview of this file yet. Ask Claude to build it again.</p>
          {/if}
        </div>
        {#if zoomMode === 1}
          <span class="well-note"><Icon name="alert" size="sm" />1:1 on screen is approximate: screens differ, so check sizes with a ruler.</span>
        {/if}
      </div>

      <div class="preview-foot">
        {#if lines}
          <span class="legend"><i class="cut"></i>Cut</span>
          <span class="legend"><i class="crease"></i>Crease (fold)</span>
          {#if piece?.perfs?.length}<span class="legend"><i class="perf"></i>Perforation</span>{/if}
        {/if}
        {#if bleed}<span class="legend"><i class="bleed"></i>Bleed, trimmed away</span>{/if}
        <span class="pager">
          <button class="btn ghost icon-only" aria-label="Previous page" disabled={!view || view.page <= 1}
                  onclick={() => goPage(view.page - 1)}><Icon name="left" size="sm" /></button>
          <span class="pager-label">{#if view}Page {view.page} of {list.length}: {view.label}{/if}</span>
          <button class="btn ghost icon-only" aria-label="Next page" disabled={!view || view.page >= list.length}
                  onclick={() => goPage(view.page + 1)}><Icon name="right" size="sm" /></button>
        </span>
      </div>
    </article>

    <div class="side">
      {#if entry}
        <article class="panel facts-card" aria-label="Facts for the print shop">
          <div class="panel-head"><h2 class="panel-title">{fileLabel(entry)}</h2><span class="panel-sub">For the print shop</span></div>
          {#if isBox && entry.pieces.length > 1}
            <p class="facts-piece">Sizes of {view.label.split(',')[0]}, the piece on screen</p>
          {/if}
          <dl class="facts-list">
            {#each facts(entry, view?.piece ?? 0) as [term, value] (term)}
              <div><dt>{term}</dt><dd>{value}</dd></div>
            {/each}
          </dl>
          <div class="facts-actions">
            <button class="btn primary" onclick={copyLine} title={emailLine(entry, view?.piece ?? 0)}><Icon name="copy" size="sm" />Copy for email</button>
          </div>
          <p class="copied" aria-live="polite">{#if copied?.at === shownAt}Copied: <span class="email-line">{copied.line}</span>{/if}</p>
        </article>
      {/if}

      <article class="panel preflight" aria-label="Print check">
        <div class="panel-head">
          <h2 class="panel-title">Print check</h2>
          {#if checked === 'none'}
            <span class="badge">Not run yet</span>
          {:else if checked === 'changed'}
            <span class="badge warn"><Icon name="alert" size="sm" />Changed since the last check</span>
          {:else if checked === 'ok'}
            <span class="badge ok"><Icon name="check" size="sm" />Ready</span>
          {:else}
            <span class="badge warn"><Icon name="alert" size="sm" />{preflight.problems.length} to fix</span>
          {/if}
        </div>
        {#if checked === 'none'}
          <p class="preflight-note">Ask Claude to check the print files before anything goes to the shop.</p>
        {:else}
          {#if checked === 'changed'}
            <p class="preflight-note">A file was rebuilt after the last check, so this list may be out of date. Ask
              Claude to run the print check again.</p>
          {/if}
          <ul class="checks">
            {#each preflight.problems as problem, i (i)}
              <li class="warn"><Icon name="alert" size="sm" /><span>{problem}</span></li>
            {/each}
            {#each checked === 'changed' ? [] : preflight.passed ?? [] as check (check)}
              <li><Icon name="check" size="sm" /><span>{check}</span></li>
            {/each}
          </ul>
        {/if}
      </article>
    </div>
  </section>
{/if}
