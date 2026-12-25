<!--
  Tutorial tab: the booklet as a flipbook in reading order (the cover alone, then two-page spreads), a thumbnail
  strip and zoom; ←/→ turn a spread. Beside it, a small 3D view of a step on the spread: that step's packed model with
  its new parts outlined, to judge whether it can be built. The page on screen is saved as tutorial.page.

  One viewer lives as long as its canvas; the canvas stays mounted while the booklet has 3D steps and is only hidden on
  spreads without a step, so flipping never makes a new WebGL context. Without WebGL the tab shows just the pages.
-->
<script>
  import { untrack } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import Placeholder from './Placeholder.svelte';
  import { state as saved, saveState, stateReady } from '../lib/state.js';
  import { createViewer, hasWebGL } from '../lib/viewer.js';
  import { ZOOMS, clampPage, fitHeight, pageImages, newNumbers, newPartsList, pageForKey, pageLabel, spreadOf, stepShown,
           stepsOn } from '../lib/tutorial.js';

  let { content } = $props();
  const PAD = 24;                         // px of well around the spread at fit

  let pages = $derived((content.pages ?? []).map(pageImages));   // the page loads only the web-size copies
  let files = $derived(pages.map((p) => p.file));
  let steps = $derived(content.steps ?? []);
  let n = $derived(pages.length);
  let page = $derived(clampPage($saved.tutorial?.page ?? 1, n));
  let spread = $derived(spreadOf(page, n));
  let onSpread = $derived(stepsOn(steps, spread));
  let chosenStep = $state(null);          // `k` of a step the user picked among the spread's steps (not saved)
  let step = $derived(stepShown(onSpread, page, chosenStep));
  let with3d = $derived(hasWebGL() && steps.some((s) => s.model));
  let stepUrl = $derived(step?.model ? `/project/${step.model.file}` : null);

  let zoom = $state(1);
  let wellWidth = $state(0);
  let wellHeight = $state(0);
  let aspect = $state(0.72);              // page width / height, read from the first page that loads
  let pageHeight = $derived(Math.round(fitHeight(wellWidth, wellHeight, spread.length || 1, aspect, PAD) * zoom));

  let canvas = $state();
  let strip = $state();
  let viewer = $state.raw(null);
  let model = $state.raw(null);           // {url} of the step the viewer shows
  let info = $state.raw(null);            // {url, index, news} of the step's brick index
  let loading = $state(false);
  let loadError = $state(null);
  let indexError = $state(null);
  let well = $state();

  let stepInfo = $derived(info && info.url === stepUrl ? info : null);
  let parts = $derived(stepInfo ? newPartsList(stepInfo.index, stepInfo.news) : []);
  // A step whose parts are all new (the first step of a build) gets no outline: it would only cover the whole model.
  let allNew = $derived(Boolean(stepInfo) && stepInfo.news.length === stepInfo.index.length);
  let bothPages = $derived(new Set(onSpread.map((s) => s.page)).size > 1);

  // ------------------------------------------------------------------ navigation (each turn saves the page)

  function go(next) {
    const target = clampPage(next, n);
    if (target === page) return;
    chosenStep = null;
    saveState({ tutorial: { page: target } });
  }

  function onWindowKey(event) {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
    const target = event.target;
    if (target?.closest?.('input, textarea, select, dialog, [contenteditable], [role="tablist"], [role="radiogroup"]')) return;
    if (document.querySelector('dialog[open]')) return;
    if (event.key === '+' || event.key === '=') return void zoomBy(1);
    if (event.key === '-') return void zoomBy(-1);
    // Zoomed in, ←/→ move the enlarged pages (the well scrolls); PageUp/PageDown and the buttons still turn them.
    if (zoom > 1 && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) return;
    const next = pageForKey(event.key, page, n);
    if (next === null) return;
    event.preventDefault();
    go(next);
  }

  function zoomBy(direction) {
    const at = ZOOMS.findIndex((z) => z >= zoom);
    zoom = ZOOMS[Math.min(Math.max(at + direction, 0), ZOOMS.length - 1)];
    if (zoom > 1 && !well?.contains(document.activeElement)) well?.focus({ preventScroll: true });   // arrows scroll it
  }

  function onPageLoad(event) {
    const img = event.currentTarget;
    if (img.naturalWidth && img.naturalHeight) aspect = img.naturalWidth / img.naturalHeight;
  }

  // Keep the thumbnails of the spread in view (scrolls the strip only, never the page).
  $effect(() => {
    const first = spread[0];
    if (!strip || !first) return;
    const thumb = strip.querySelector(`[data-page="${first}"]`);
    if (!thumb) return;
    const left = thumb.offsetLeft - strip.offsetLeft;
    const right = left + thumb.offsetWidth * spread.length;
    if (left < strip.scrollLeft || right > strip.scrollLeft + strip.clientWidth) {
      strip.scrollTo({ left: Math.max(0, left - strip.clientWidth / 2 + thumb.offsetWidth), behavior: 'smooth' });
    }
  });

  // ------------------------------------------------------------------ the step viewer (lives with its canvas)

  $effect(() => {
    const element = canvas;
    if (!element) return;
    const made = untrack(() => createViewer(element, { background: null, shadows: true, fitWidth: true, fitRoom: 1 }));
    viewer = made;
    return () => {
      made.dispose();
      viewer = null;
      model = null;
    };
  });

  let shown = null;            // {viewer, url} last asked for; plain, so a load never re-triggers this effect
  let loadToken = 0;
  $effect(() => {
    const target = viewer;
    const url = stepUrl;
    const indexUrl = step?.model ? `/project/${step.model.index}` : null;
    if (!target || !url || !$stateReady) return;
    if (shown?.viewer === target && shown.url === url) return;
    shown = { viewer: target, url };
    const token = ++loadToken;
    loading = true;
    loadError = null;
    target.loadLDraw(url, indexUrl)
      .then((result) => {
        if (token !== loadToken || !result) return;
        model = { url };
        loading = false;
      })
      .catch((reason) => {
        if (token !== loadToken) return;       // a newer step is on its way; this one's failure does not matter
        loading = false;
        loadError = String(reason?.message ?? reason);
        shown = null;
      });
  });

  async function fetchIndex(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error(`${url} answered ${response.status}`);
    return response.json();
  }

  // The step's index, for its new parts (the previous step's index too, when the packer left no "new" flags).
  let indexToken = 0;
  $effect(() => {
    const url = stepUrl;
    const current = step;
    if (!with3d || !url || info?.url === url) return;
    const token = ++indexToken;
    indexError = null;
    const before = current.k > 0 ? steps[current.k - 1]?.model : null;
    (async () => {
      const index = await fetchIndex(`/project/${current.model.index}`);
      const flagged = index.some((entry) => 'new' in entry);
      const previous = !flagged && before ? await fetchIndex(`/project/${before.index}`) : null;
      if (token === indexToken) info = { url, index, news: newNumbers(index, previous) };
    })().catch((reason) => {
      if (token === indexToken) indexError = String(reason?.message ?? reason);
    });
  });

  // Outline the new parts once both the model and its index are in.
  $effect(() => {
    if (!viewer || !model || model.url !== stepUrl || !stepInfo) return;
    viewer.setSelection(allNew ? [] : stepInfo.news);
  });
</script>

<svelte:window onkeydown={onWindowKey} />

{#if !n}
  <Placeholder tab="tutorial" label="Tutorial" {content} />
{:else}
  <div class="toolbar-row">
    <div class="scene-title">
      <b>{spread.length > 1 ? `Pages ${spread[0]}–${spread[1]}` : `Page ${spread[0]}`}</b>
      <span class="tutorial-of">of {n} · {spread.map((p) => pageLabel(p, files, steps)).join(' · ')}</span>
    </div>
    <div class="hint"><Icon name="chat" /><span><span class="hint-long">The page on screen is saved for Claude.</span>{" "}In chat, say <q>fix the step on this page</q></span></div>
  </div>

  <section class="tutorial" class:with-3d={with3d}>
    <article class="panel book" aria-label="Booklet">
      <div class="preview-bar">
        <div class="pager">
          <button class="btn ghost icon-only" aria-label="Previous pages" title="Previous pages (← or Page Up)" disabled={spread[0] === 1}
                  onclick={() => go(pageForKey('ArrowLeft', page, n) ?? page)}><Icon name="left" /></button>
          <span class="pager-text">{spread.join('–')} of {n}</span>
          <button class="btn ghost icon-only" aria-label="Next pages" title="Next pages (→ or Page Down)" disabled={spread.includes(n)}
                  onclick={() => go(pageForKey('ArrowRight', page, n) ?? page)}><Icon name="right" /></button>
        </div>
        <span class="spacer"></span>
        <div class="zoom" role="group" aria-label="Zoom">
          <button class="btn ghost icon-only" aria-label="Zoom out" title="Zoom out (−)" disabled={zoom === ZOOMS[0]}
                  onclick={() => zoomBy(-1)}><Icon name="minus" /></button>
          <span class="zoom-value" aria-live="polite" title="Of the size that fits">{Math.round(zoom * 100)}%</span>
          <button class="btn ghost icon-only" aria-label="Zoom in" title="Zoom in (+)" disabled={zoom === ZOOMS.at(-1)}
                  onclick={() => zoomBy(1)}><Icon name="plus" /></button>
        </div>
        {#if zoom > 1}<span class="zoom-note">Arrows move the page · Page Up/Down turn</span>{/if}
        <button class="btn" title="Fit the pages to the window" disabled={zoom === 1} onclick={() => { zoom = 1; }}><Icon name="fit" />Fit</button>
      </div>

      <!-- svelte-ignore a11y_no_noninteractive_tabindex -->
      <div class="book-well" class:zoomed={zoom > 1} bind:this={well} bind:clientWidth={wellWidth} bind:clientHeight={wellHeight}
           tabindex={zoom > 1 ? 0 : -1} role="region" aria-label="Pages, zoomed to {Math.round(zoom * 100)}%">
        <div class="book-spread" class:single={spread.length === 1}>
          {#each spread as p (p)}
            <img class="book-page" src="/project/{pages[p - 1].screen}" alt="Page {p}: {pageLabel(p, files, steps)}"
                 style:height="{pageHeight}px" draggable="false" onload={onPageLoad} />
          {/each}
        </div>
      </div>

      <ul class="book-strip" bind:this={strip} aria-label="Pages" style:--page-aspect={aspect}>
        {#each pages as images, i (i)}
          {@const p = i + 1}
          <li data-page={p} class:gap={p === 1 || p % 2 === 0}>
            <button class="book-thumb" class:on={spread.includes(p)} aria-current={p === page ? 'page' : undefined}
                    aria-label="Page {p}: {pageLabel(p, files, steps)}" onclick={() => go(p)}>
              <img src="/project/{images.thumb}" alt="" loading="lazy" decoding="async" draggable="false" />
              <span>{p}</span>
            </button>
          </li>
        {/each}
      </ul>
    </article>

    {#if with3d}
      <aside class="side tutorial-side">
        <article class="panel step-panel" aria-label="Step in 3D">
          <div class="panel-head">
            <h2 class="panel-title">{step ? `Step ${step.step} in 3D` : 'Steps in 3D'}</h2>
            {#if step}<span class="panel-sub">Page {step.page}</span>{/if}
          </div>
          {#if onSpread.length > 1}
            <div class="step-picker">
              <div class="seg" role="group" aria-label="Steps on these pages">
                {#each onSpread as s (s.k)}
                  <button aria-pressed={s.k === step?.k} title="Step {s.step} on page {s.page}" onclick={() => { chosenStep = s.k; }}>{s.step}{#if bothPages}<small>p.{s.page}</small>{/if}</button>
                {/each}
              </div>
            </div>
          {/if}
          <div class="stage step-stage" hidden={!step?.model}>
            <canvas bind:this={canvas} class="stage-canvas" aria-label="Step {step?.step ?? ''} in 3D, new parts outlined"></canvas>
            <div class="stage-tools">
              <button class="btn" aria-label="Reset view" title="Reset view" onclick={() => viewer?.resetView()}><Icon name="reset" /></button>
            </div>
            <div class="stage-caption">
              {#if loadError}
                <Icon name="alert" size="sm" />Could not show the step: {loadError}
              {:else if loading}
                Loading step {step?.step}…
              {:else}
                <Icon name="turn" size="sm" />{indexError ? 'Drag to turn' : allNew ? 'Every part is new in this step · drag to turn' : 'New parts outlined · drag to turn'}
              {/if}
            </div>
          </div>
          {#if step && !step.model}
            <p class="step-none"><Icon name="alert" size="sm" />Step {step.step} could not be prepared for 3D. Ask Claude to look at it.</p>
          {:else if step}
            {#if indexError}
              <p class="step-none"><Icon name="alert" size="sm" />Could not read the parts of this step: {indexError}</p>
            {:else if parts.length}
              <div class="step-parts">
                <h3>New in this step</h3>
                <ul>
                  {#each parts as row (`${row.title}\n${row.colour}`)}
                    <li><b>{row.count}×</b><span>{row.title}</span><small>{row.colour}</small></li>
                  {/each}
                </ul>
              </div>
            {/if}
          {:else}
            <p class="step-none">No building step on {spread.length > 1 ? 'these pages' : 'this page'}. Turn to a step page to see it in 3D.</p>
          {/if}
        </article>
      </aside>
    {/if}
  </section>
{/if}
