<!--
  Box tab: the box folded in 3D from box_net.py's geometry (studio/box/<style>.json + one texture per piece), in the
  style picked above it (End flaps, Push tab, and Lid and base when that is the project's style), closed or open with a
  600 ms fold. The style on screen and the open state are saved to state.json as box.styles = [style, null] and
  box.open, and restored on load. Without WebGL the stage shows the flat sheet instead.
  A draft (box_net.py --draft) lists the sides still without art (content.missing); they are blank panels in 3D.
  The Texts panel edits project.json -> texts through POST /api/box-texts: the server saves them and runs the rebuild
  Claude registered; the panel polls /api/box-texts while it runs, and the new box arrives with the tab's next rev.
-->
<script>
  import { onDestroy, untrack } from 'svelte';
  import { Group } from 'three';
  import Icon from '../components/Icon.svelte';
  import Placeholder from './Placeholder.svelte';
  import { state as saved, saveState, stateReady } from '../lib/state.js';
  import { createViewer, hasWebGL } from '../lib/viewer.js';
  import { buildBox, pieceTextures, setOpen } from '../lib/fold.js';
  import { ANIMATION_MS, BOARD, STYLES, boxState, changedTexts, creases, draftInfo, ease, freshUrl, isMultiline,
           jobStatus, pickerStyles, piecesText, points, shownStyle, sizeText, textLabel, textProblem } from '../lib/box.js';

  let { content } = $props();
  const webgl = hasWebGL();
  const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

  let paths = $derived(content.styles ?? {});
  let chosen = $derived(content.chosen ?? 'end_flaps');
  let offered = $derived(pickerStyles(Object.keys(paths), chosen));
  let boxSaved = $derived($saved.box ?? {});
  let style = $derived($stateReady ? shownStyle(offered, boxSaved.styles, chosen) : (offered.includes(chosen) ? chosen : offered[0] ?? null));
  let open = $derived(Boolean(boxSaved.open));
  let url = $derived(style ? `/project/${paths[style]}` : null);
  let folder = $derived(url ? url.slice(0, url.lastIndexOf('/') + 1) : null);
  let info = $derived(style ? STYLES[style] : null);
  let draft = $derived(draftInfo(content.missing));

  let canvas = $state();
  let viewer = $state.raw(null);
  let geometry = $state.raw(null);       // {url, data} of the shown style's geometry JSON
  let geometryError = $state(null);
  let built = $state.raw(null);          // {url, style, box} once the 3D box of `url` is on screen
  let building = $state(false);
  let buildError = $state(null);

  let current = $derived(geometry && geometry.url === url ? geometry.data : null);

  // ------------------------------------------------------------------ the viewer lives and dies with its canvas

  $effect(() => {
    const element = canvas;
    if (!element) return;
    const made = untrack(() => createViewer(element, { background: null, shadows: true, fitWidth: true, fitRoom: 1 }));
    viewer = made;
    return () => {
      cancelAnimationFrame(animation);
      buildToken += 1;                   // a build still loading its textures must not touch the disposed viewer
      made.dispose();                    // frees the box, its textures too
      viewer = null;
      built = null;
    };
  });

  // ------------------------------------------------------------------ geometry (only when the file changes)

  let geometryToken = 0;
  let geometryAsked = null;
  $effect(() => {
    const target = url;
    const rev = content.rev;
    if (!target) return;
    const key = `${target}@${rev}`;
    if (geometryAsked === key) return;
    geometryAsked = key;
    const token = ++geometryToken;
    geometryError = null;
    fetch(target, { cache: 'no-store' })
      .then((response) => {
        if (!response.ok) throw new Error(`${target} answered ${response.status}`);
        return response.json();
      })
      .then((data) => {
        if (token === geometryToken) geometry = { url: target, rev, data };
      })
      .catch((reason) => {
        if (token !== geometryToken) return;
        geometryError = String(reason?.message ?? reason);
        geometryAsked = null;
      });
  });

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => resolve(image);
      image.onerror = () => reject(new Error(`${src} could not be loaded`));
      image.src = src;
    });
  }

  // ------------------------------------------------------------------ the 3D box (only when the geometry changes)

  let buildToken = 0;
  let buildShown = null;                 // {viewer, geometry} last built; plain, so a build never re-triggers this
  $effect(() => {
    const target = viewer;
    const geo = geometry;
    if (!target || !geo || geo.url !== url || !$stateReady) return;
    if (buildShown?.viewer === target && buildShown.geometry === geo) return;
    buildShown = { viewer: target, geometry: geo };
    const token = ++buildToken;
    const dir = folder;
    building = true;
    buildError = null;
    Promise.all(geo.data.pieces.map((piece) => loadImage(freshUrl(`${dir}${piece.texture}`, geo.rev))))
      .then((images) => {
        if (token !== buildToken) return;
        const textures = Object.fromEntries(geo.data.pieces.map((piece, i) => [piece.name, pieceTextures(images[i], piece, 8)]));
        const box = buildBox(geo.data, textures);
        const stand = new Group();
        stand.rotation.x = -Math.PI / 2;          // on its back, front up, like a box on a table
        stand.add(box);
        // End flaps and Push tab keep the camera between them (to compare); Lid and base opens upwards, so it refits.
        const refit = !built || [built.style, geo.data.style].includes('lid_base');
        cancelAnimationFrame(animation);
        setOpen(box, 1);                           // fit the view to the open box, so nothing swings out of sight
        stand.updateMatrixWorld(true);             // the fit measures world bounds; fold nodes update only when asked
        target.setObject(stand, { refit });
        setOpen(box, untrack(() => open) ? 1 : 0);
        target.redraw();
        building = false;
        built = { url: geo.url, style: geo.data.style, box };
      })
      .catch((reason) => {
        if (token !== buildToken) return;      // a newer build is on its way; this one's failure does not matter
        building = false;
        buildError = String(reason?.message ?? reason);
        buildShown = null;
      });
  });

  // ------------------------------------------------------------------ open / closed (animated)

  let animation = 0;
  function foldTo(box, target) {
    cancelAnimationFrame(animation);
    const from = box.userData.open;
    if (from === target) return;
    if (reducedMotion()) {
      setOpen(box, target);
      viewer?.redraw();
      return;
    }
    const duration = ANIMATION_MS * Math.abs(target - from);
    const start = performance.now();
    const step = (now) => {
      const p = Math.min(1, (now - start) / duration);
      setOpen(box, from + (target - from) * ease(p));
      viewer?.redraw();
      if (p < 1) animation = requestAnimationFrame(step);
    };
    animation = requestAnimationFrame(step);
  }

  $effect(() => {
    const target = open ? 1 : 0;
    const box = built?.box;
    if (box) untrack(() => foldTo(box, target));
  });

  // ------------------------------------------------------------------ actions (each saves once)

  function pickStyle(next) {
    if (next !== style) saveState(boxState(next, open));
  }

  function setOpenState(next) {
    if (next !== open && style) saveState(boxState(style, next));
  }

  // ------------------------------------------------------------------ the Texts panel

  const POLL_MS = 1000;
  let texts = $state.raw(null);          // GET /api/box-texts: {texts, labels, rebuild, job, max}
  let edited = $state({});               // key -> what the user typed (only fields they touched)
  let applying = $state(false);
  let applyError = $state(null);
  let pollTimer = null;
  let destroyed = false;

  let textKeys = $derived(texts ? Object.keys(texts.texts) : []);
  let changes = $derived(texts ? changedTexts(texts.texts, edited) : {});
  let problems = $derived(Object.fromEntries(Object.entries(changes)
    .map(([key, value]) => [key, textProblem(value, texts?.max)]).filter(([, problem]) => problem)));
  let running = $derived(texts?.job?.state === 'running');
  let status = $derived(texts ? jobStatus(texts.job, texts.rebuild) : null);
  let canApply = $derived(Object.keys(changes).length > 0 && !Object.keys(problems).length && !applying && !running);

  async function loadTexts() {
    clearTimeout(pollTimer);
    try {
      const response = await fetch('/api/box-texts', { cache: 'no-store' });
      if (response.ok && !destroyed) texts = await response.json();
    } catch {
      // the manifest poll reports a lost server
    }
    if (!destroyed && texts?.job?.state === 'running') pollTimer = setTimeout(loadTexts, POLL_MS);
  }

  $effect(() => {
    content.rev;                         // reload when the tab changes (a rebuild done, Claude edited the texts)
    untrack(loadTexts);
  });
  onDestroy(() => {
    destroyed = true;
    clearTimeout(pollTimer);
  });

  function valueOf(key) {
    return edited[key] ?? texts.texts[key] ?? '';
  }

  async function applyTexts(event) {
    event.preventDefault();
    if (!canApply) return;
    const sent = { ...changes };
    applying = true;
    applyError = null;
    try {
      const body = JSON.stringify({ texts: sent });
      const response = await fetch('/api/box-texts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body });
      const answer = await response.json().catch(() => ({}));
      if (!response.ok) {
        applyError = (answer.errors ?? [`The studio answered ${response.status}.`]).join(' ');
      } else {
        edited = Object.fromEntries(Object.entries(edited).filter(([key, value]) => sent[key] !== value));
        texts = { ...texts, texts: { ...texts.texts, ...sent }, job: answer.job ?? texts.job };
        if (texts.job?.state === 'running') pollTimer = setTimeout(loadTexts, POLL_MS);
      }
    } catch (reason) {
      applyError = `Could not reach the studio: ${reason?.message ?? reason}`;
    }
    applying = false;
  }

  function onSegKey(event) {
    const moves = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
    if (!(event.key in moves)) return;
    event.preventDefault();
    const at = offered.indexOf(style);
    const next = offered[(at + moves[event.key] + offered.length) % offered.length];
    pickStyle(next);
    event.currentTarget.querySelectorAll('button')[offered.indexOf(next)]?.focus();
  }
</script>

{#snippet sheet(geo, dir, prefix)}
  {#each geo.pieces as piece (piece.name)}
    {@const href = freshUrl(`${dir}${piece.texture}`, geometry?.rev)}
    {@const [w, h] = piece.page}
    <svg viewBox="0 0 {w} {h}" role="img" aria-label="Flat sheet{geo.pieces.length > 1 ? `, ${piece.name}` : ''}">
      <defs><clipPath id="{prefix}-{piece.name}"><polygon points={points(piece.cut)} /></clipPath></defs>
      <rect width={w} height={h} fill="#fff" />
      <image {href} width={w} height={h} preserveAspectRatio="none" opacity="0.4" />
      <image {href} width={w} height={h} preserveAspectRatio="none" clip-path="url(#{prefix}-{piece.name})" />
      <g fill="none" stroke-linejoin="round">
        <polygon points={points(piece.cut)} stroke="var(--c-cut)" stroke-width="0.7" />
        {#each creases(piece) as [[ax, ay], [bx, by]], i (i)}
          <line x1={ax} y1={ay} x2={bx} y2={by} stroke="var(--c-crease)" stroke-width="0.6" stroke-dasharray="3 2" />
        {/each}
        {#each piece.perfs ?? [] as line, i (i)}
          <polyline points={points(line)} stroke="var(--c-cut)" stroke-width="0.6" stroke-dasharray="1 1.2" />
        {/each}
      </g>
    </svg>
  {/each}
{/snippet}

{#if !offered.length}
  <Placeholder tab="box" label="Box" {content} />
{:else}
  <div class="toolbar-row">
    <!-- svelte-ignore a11y_interactive_supports_focus -->
    <div class="seg seg-lg" role="radiogroup" aria-label="Box style" onkeydown={onSegKey}>
      {#each offered as s (s)}
        <button role="radio" aria-checked={s === style} tabindex={s === style ? 0 : -1}
                onclick={() => pickStyle(s)}>
          {STYLES[s].label}{#if s === chosen}<span class="in-project" title="Set in your project"></span>{/if}
        </button>
      {/each}
    </div>
    <span class="legend-in-project"><span class="in-project"></span>Set in your project</span>
    <div class="hint"><Icon name="chat" /><span><span class="hint-long">The style on screen is saved for Claude.</span>{" "}In chat, say <q>use this box style</q></span></div>
  </div>

  <section class="box-layout">
    <div class="stage">
      {#if webgl}
        <canvas bind:this={canvas} class="stage-canvas" aria-label="The box, {info.label}, in 3D, {open ? 'open' : 'closed'}"></canvas>
        <div class="stage-top-left">
          <div class="seg" role="group" aria-label="Open or closed">
            <button aria-pressed={!open} onclick={() => setOpenState(false)}><Icon name="closed" size="sm" />Closed</button>
            <button aria-pressed={open} onclick={() => setOpenState(true)}><Icon name="open" size="sm" />Open</button>
          </div>
        </div>
        <div class="stage-tools">
          <button class="btn" aria-label="Reset view" title="Reset view" onclick={() => viewer?.resetView()}><Icon name="reset" /></button>
        </div>
        <div class="stage-caption">
          {#if geometryError || buildError}
            <Icon name="alert" size="sm" />Could not show the box: {geometryError ?? buildError}
          {:else if building || !built}
            Folding the box…
          {:else}
            <Icon name="turn" size="sm" />Drag to turn, scroll to zoom
          {/if}
        </div>
      {:else}
        <div class="stage-art box-flat">
          {#if current}{@render sheet(current, folder, 'stage-cut')}{/if}
        </div>
        <div class="stage-caption">This browser cannot show 3D, so this is the flat sheet instead.</div>
      {/if}
    </div>

    <div class="side">
      {#if draft}
        <article class="panel box-draft" aria-label="Draft">
          <div class="panel-head"><h2 class="panel-title">{draft.text}</h2><span class="badge warn">Draft</span></div>
          <p class="box-desc">Still to come: {draft.missing.join(', ')}. These are blank on the box for now; it fills
            up as Claude paints each side.</p>
        </article>
      {/if}
      {#if texts && textKeys.length}
        <form class="panel box-texts" aria-label="Texts on the box" onsubmit={applyTexts}>
          <div class="panel-head"><h2 class="panel-title">Texts</h2></div>
          <p class="box-desc">
            {#if texts.rebuild}Change a text and press Apply: the box is redrawn with it in a few seconds.
            {:else}Change a text and press Apply: it is saved, and Claude redraws the box when you ask.{/if}
          </p>
          {#each textKeys as key (key)}
            {@const value = valueOf(key)}
            <label class="box-text" class:changed={key in changes}>
              <span class="box-text-label">{textLabel(key, texts.labels)}</span>
              {#if isMultiline(value) || isMultiline(texts.texts[key])}
                <textarea rows="3" maxlength={texts.max} {value} placeholder="Not decided yet"
                          oninput={(event) => { edited = { ...edited, [key]: event.currentTarget.value }; }}></textarea>
              {:else}
                <input type="text" maxlength={texts.max} {value} placeholder="Not decided yet"
                       oninput={(event) => { edited = { ...edited, [key]: event.currentTarget.value }; }} />
              {/if}
              {#if problems[key]}<span class="box-text-problem">{problems[key]}</span>{/if}
            </label>
          {/each}
          <div class="box-texts-actions">
            <button type="submit" class="btn primary" disabled={!canApply}>
              {running ? 'Updating…' : applying ? 'Saving…' : 'Apply'}
            </button>
            <button type="button" class="btn ghost" disabled={!Object.keys(edited).length}
                    onclick={() => { edited = {}; applyError = null; }}>Undo changes</button>
          </div>
          {#if applyError}
            <p class="box-texts-status warn" role="alert"><Icon name="alert" size="sm" />{applyError}</p>
          {:else if status}
            <p class="box-texts-status {status.tone}" role="status" aria-live="polite">
              {#if status.tone === 'busy'}<span class="spinner" aria-hidden="true"></span>
              {:else if status.tone === 'ok'}<Icon name="check" size="sm" />
              {:else if status.tone === 'warn'}<Icon name="alert" size="sm" />{/if}
              {status.text}
            </p>
            {#if status.tone === 'warn' && status.output.length}
              <pre class="box-texts-output">{status.output.slice(-8).join('\n')}</pre>
            {/if}
          {/if}
        </form>
      {/if}
      <article class="panel box-facts" aria-label="Box style">
        <div class="panel-head">
          <h2 class="panel-title">{info.label}</h2>
          {#if style === chosen}<span class="badge ok">Set in your project</span>{/if}
        </div>
        <p class="box-desc">{info.description}</p>
        <dl class="facts-list">
          {#if sizeText(content.size)}
            <div><dt>Size</dt><dd>{sizeText(content.size)}<small>Outside: width × height × depth</small></dd></div>
          {/if}
          <div><dt>Board</dt><dd>{BOARD.name}<small>{BOARD.note}</small></dd></div>
          {#if piecesText(current)}<div><dt>Pieces</dt><dd>{piecesText(current)}</dd></div>{/if}
          <div><dt>Closes with</dt><dd>{info.closes}</dd></div>
        </dl>
        <p class="box-foot">The box art is the same in every style. Only how it folds and opens changes.</p>
      </article>
      <article class="panel box-net" aria-label="Flat sheet">
        <div class="panel-head"><h2 class="panel-title">Flat sheet</h2><a class="panel-sub" href="#print">Full size in Print</a></div>
        {#if current}
          <div class="box-net-img" class:many={current.pieces.length > 1}>{@render sheet(current, folder, 'card-cut')}</div>
        {:else if geometryError}
          <p class="box-desc">Could not read the sheet: {geometryError}</p>
        {/if}
      </article>
    </div>
  </section>
{/if}
