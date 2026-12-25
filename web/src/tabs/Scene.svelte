<!--
  Scene tab: the model of one version in 3D (orbit, zoom, pan, preset views), the bricks the user clicked, the version
  list with side-by-side compare (linked cameras), the build check's problems of the shown version ("Can it be built?";
  clicking one selects its bricks) and the Blender renders. The user's photos of the scene (scene.reference_photos), if
  any, sit beside the model to compare with; they show even before the first version exists. What is on screen is
  saved to state.json as scene.version / scene.compare / scene.selected so Claude can read it.

  Rules: a selection belongs to one version. Showing another version clears it (saved), and only bricks of the shown
  version are ever outlined. When Claude publishes a newer version while the page is open, the page moves to it.
-->
<script>
  import { untrack } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import Placeholder from './Placeholder.svelte';
  import { state as saved, saveState, stateReady } from '../lib/state.js';
  import { createViewer, hasWebGL } from '../lib/viewer.js';
  import { brickLabel, copiesOf, dedupe, pick, sameSelection, shownNumbers } from '../lib/selection.js';
  import { buildState, problemSelection, problemsOf } from '../lib/problems.js';
  import {
    PRESETS, comparedVersion, newestFirst, photoIndex, photoName, publishedNewer, referencePhotos, renderSrc, shownVersion,
  } from '../lib/scene.js';

  let { content } = $props();
  const webgl = hasWebGL();

  let versions = $derived(content.versions ?? []);
  let renders = $derived(content.renders ?? []);
  let photos = $derived(referencePhotos(content));
  let chosenPhoto = $state(0);
  let shownPhoto = $derived(photoIndex(photos, chosenPhoto));
  let photoHidden = $state(false);        // the user hid the photo to give the model the room (only on this page)
  let scene = $derived($saved.scene ?? {});
  let version = $derived(shownVersion(versions, scene.version));
  let onlyPhotos = $derived(!version && !renders.length);
  let showPhoto = $derived(photos.length > 0 && (onlyPhotos || !photoHidden));
  let other = $derived(comparedVersion(versions, scene.compare, version?.id));
  let comparing = $derived(webgl && Boolean(version) && Boolean(other));
  let selected = $derived(dedupe(scene.selected ?? []));
  let mainUrl = $derived(version?.packed ? `/project/${version.packed.file}` : null);

  let canvas = $state();
  let compareCanvas = $state();
  let viewer = $state.raw(null);
  let compareViewer = $state.raw(null);
  let model = $state.raw(null);          // {url, index, main, bricks} of the model the main viewer shows
  let loading = $state(false);
  let loadError = $state(null);
  let compareLinked = $state.raw(null);  // the compare viewer once its model is in, so its camera can follow
  let compareError = $state(null);
  let lightbox = $state(null);           // index into renders
  let dialog = $state();

  // The model on screen is the shown version's (not an older one still on screen while the new one loads).
  let current = $derived(model && model.url === mainUrl ? model : null);
  let mine = $derived(version ? selected.filter((entry) => entry.version === version.id) : []);
  let build = $derived(buildState(version));
  let problems = $derived(problemsOf(version));
  let problemPicks = $derived(problems.map((problem) => problemSelection(problem, version.id, current?.index)));
  let labels = $derived(mine.map((entry) => brickLabel(entry, current?.main ?? null,
    current?.index ? copiesOf(entry, current.index).length : 1)));

  // ------------------------------------------------------------------ viewers live and die with their canvases

  $effect(() => {
    const element = canvas;
    if (!element) return;
    const made = untrack(() => createViewer(element, { background: null, shadows: true, fitWidth: true }));
    const offPick = made.onPick(onPick);
    viewer = made;
    return () => {
      offPick();
      made.dispose();
      viewer = null;
      model = null;
    };
  });

  $effect(() => {
    const element = compareCanvas;
    if (!element) return;
    const made = untrack(() => createViewer(element, { background: null, shadows: true, fitWidth: true }));
    compareViewer = made;
    return () => {
      made.dispose();          // also unlinks it from the main viewer
      compareViewer = null;
      compareLinked = null;
    };
  });

  // ------------------------------------------------------------------ loading (only when the file to show changes)

  let mainShown = null;        // {viewer, url} last asked for; plain variables, so loads never re-trigger effects
  let mainToken = 0;
  $effect(() => {
    const target = viewer;
    const url = mainUrl;
    const indexUrl = version?.packed ? `/project/${version.packed.index}` : null;
    if (!target || !url || !$stateReady) return;
    if (mainShown?.viewer === target && mainShown.url === url) return;
    mainShown = { viewer: target, url };
    const token = ++mainToken;
    loading = true;
    loadError = null;
    target.loadLDraw(url, indexUrl)
      .then((info) => {
        if (token !== mainToken || !info) return;
        model = { url, ...info };
        loading = false;
      })
      .catch((reason) => {
        if (token !== mainToken) return;         // a newer load is on its way; this one's failure does not matter
        loading = false;
        loadError = String(reason?.message ?? reason);
        mainShown = null;                         // a later change may try again
      });
  });

  let compareShown = null;
  let compareToken = 0;
  $effect(() => {
    const target = compareViewer;
    const url = other?.packed ? `/project/${other.packed.file}` : null;
    if (!target || !url) return;
    if (compareShown?.viewer === target && compareShown.url === url) return;
    compareShown = { viewer: target, url };
    const token = ++compareToken;
    compareError = null;
    target.loadLDraw(url)
      .then((info) => {
        if (token !== compareToken || !info) return;
        compareLinked = target;
      })
      .catch((reason) => {
        if (token !== compareToken) return;
        compareError = String(reason?.message ?? reason);
        compareShown = null;
      });
  });

  // The compare camera follows the main one (and the other way round) once both exist and its model is in.
  // Both stages are half as wide as before, so the shared view is fitted again once.
  $effect(() => {
    if (!viewer || !compareViewer || compareLinked !== compareViewer) return;
    const unlink = viewer.linkCamera(compareViewer);
    untrack(() => viewer.resetView());
    return unlink;
  });

  // Outline the selection of the shown version.
  $effect(() => {
    if (!viewer || !current?.index) return;
    viewer.setSelection(shownNumbers(selected, version.id, current.index));
  });

  // Move to a version Claude publishes while the page is open (never on the first look at the list).
  let seenNewest = null;
  $effect(() => {
    const list = versions;
    if (!$stateReady) return;
    const newer = publishedNewer(seenNewest, list);
    seenNewest = list.at(-1)?.id ?? null;
    if (newer) untrack(() => show(newer));
  });

  // ------------------------------------------------------------------ actions (each saves once)

  function onPick(brick, { shift }) {
    if (!version || !current) return;              // the shown version's model is not in yet
    const next = pick(selected, brick, version.id, { shift });
    if (sameSelection(next, selected)) return;
    saveState({ scene: { version: version.id, selected: next } });
  }

  /** Select the bricks of a problem (as one click on each of them would) and bring them into view. */
  function showProblem(i) {
    const next = problemPicks[i];
    if (!sameSelection(next, selected)) saveState({ scene: { version: version.id, selected: next } });
    if (current?.index) viewer?.frameBricks(shownNumbers(next, version.id, current.index));
  }

  function clear() {
    if (selected.length) saveState({ scene: { selected: [] } });
  }

  function remove(entry) {
    saveState({ scene: { selected: selected.filter((other_) => other_ !== entry) } });
  }

  /** Show version `id`; the selection belonged to the old one, so it is cleared. Showing the compared one swaps. */
  function show(id) {
    if (id === version?.id) return;
    const compare = id === other?.id ? version.id : (other?.id ?? null);
    saveState({ scene: { version: id, compare, selected: [] } });
  }

  function toggleCompare(id) {
    saveState({ scene: { version: version.id, compare: other?.id === id ? null : id } });
  }

  function closeCompare() {
    saveState({ scene: { compare: null } });
  }

  function onWindowKey(event) {
    if (event.key !== 'Escape' || lightbox !== null || !mine.length) return;
    if (event.target.closest?.('input, textarea, select, dialog')) return;
    clear();
  }

  function onListKey(event) {
    const moves = { ArrowDown: 1, ArrowUp: -1 };
    if (!(event.key in moves)) return;
    const rows = [...event.currentTarget.querySelectorAll('.version-main')];
    const at = rows.indexOf(document.activeElement);
    if (at < 0) return;
    event.preventDefault();
    rows[Math.max(0, Math.min(rows.length - 1, at + moves[event.key]))].focus();
  }

  function openRender(i) {
    lightbox = i;
    dialog?.showModal();
  }

  function stepRender(delta) {
    lightbox = (lightbox + delta + renders.length) % renders.length;
  }

  function onDialogKey(event) {
    if (event.key === 'ArrowRight') stepRender(1);
    else if (event.key === 'ArrowLeft') stepRender(-1);
  }

  const stamp = (iso) => {
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return '';
    const today = date.toDateString() === new Date().toDateString();
    return date.toLocaleString([], today ? { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }
      : { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  };
  const renderName = (r) => [r.preset === 'final' ? 'Final' : r.preset === 'draft' ? 'Draft' : r.preset, r.camera]
    .filter(Boolean).join(' · ');
</script>

<svelte:window onkeydown={onWindowKey} />

{#snippet versionTag(v)}
  <div class="version-tag"><span class="version-code">{v.id}</span>{v.note}</div>
{/snippet}

{#if !version && !renders.length && !photos.length}
  <Placeholder tab="scene" label="Scene" {content} />
{:else}
  <div class="toolbar-row">
    <div class="scene-title">
      {#if version}
        <span class="version-code">{version.id}</span><b>{version.note}</b>
        {#if comparing}<span class="scene-beside">beside <span class="version-code">{other.id}</span>{other.note}</span>{/if}
      {:else if renders.length}
        <b>Renders</b>
      {:else}
        <b>{photos.length > 1 ? 'Your photos of the scene' : 'Your photo of the scene'}</b>
      {/if}
    </div>
    {#if version}
      <div class="hint"><Icon name="chat" /><span><span class="hint-long">The bricks you select are saved for Claude.</span>{" "}In chat, say <q>make the selected bricks darker</q></span></div>
    {/if}
    {#if photos.length && !onlyPhotos}
      <button class="btn photo-toggle" onclick={() => { photoHidden = !photoHidden; }}
              title={showPhoto ? 'Give the model the whole width' : 'Show your photo next to the model'}>
        <Icon name="image" />{showPhoto ? 'Hide photo' : 'Show photo'}
      </button>
    {/if}
  </div>

  <section class="scene" class:no-side={!version}>
    <div class="scene-main" class:with-renders={renders.length}>
      <div class="scene-view" class:with-photo={showPhoto} class:split={comparing}>
      {#if showPhoto}
        <article class="panel photo-panel scene-photo" aria-label="Your photo of the scene">
          <div class="photo-frame">
            <img src="/project/{photos[shownPhoto]}"
                 alt="Your photo of the scene{photos.length > 1 ? `, ${shownPhoto + 1} of ${photos.length}` : ''}" />
          </div>
          {#if photos.length > 1}
            <div class="photo-thumbs" role="group" aria-label="Your photos of the scene">
              {#each photos as photo, i (photo)}
                <button class="photo-thumb" aria-pressed={i === shownPhoto} title={photoName(photo)}
                        aria-label="Show {photoName(photo)}" onclick={() => { chosenPhoto = i; }}>
                  <img src="/project/{photo}" alt="" loading="lazy" draggable="false" />
                </button>
              {/each}
            </div>
          {/if}
          <p class="photo-caption">{onlyPhotos ? 'Your photo, as Claude saw it.' : 'Your photo, to compare with the model.'}</p>
        </article>
      {/if}
      <div class="scene-stages" class:split={comparing}>
        <div class="stage scene-stage">
          {#if webgl && version}
            <canvas bind:this={canvas} class="stage-canvas" aria-label="Model {version.id} in 3D. Click a brick to select it."></canvas>
            <div class="stage-top-left">
              <div class="seg" role="group" aria-label="Views">
                {#each PRESETS as p (p.id)}
                  <button title="View from the {p.id === 'three-quarter' ? 'front corner' : p.id}"
                          onclick={() => viewer?.viewFrom(p.direction)}>{p.label}</button>
                {/each}
              </div>
            </div>
            <div class="stage-tools">
              <button class="btn" aria-label="Reset view" title="Reset view" onclick={() => viewer?.resetView()}><Icon name="reset" /></button>
            </div>
            {#if labels.length}
              <div class="pick-card" aria-live="polite">
                <span class="pick-count">{labels.length === 1 ? 'Selected' : `${labels.length} bricks selected`}</span>
                <span class="pick-label">{labels.at(-1)}</span>
                <span class="pick-keys">Shift-click adds more · Esc clears</span>
              </div>
            {/if}
            {#if comparing}{@render versionTag(version)}{/if}
            {#if !version.packed}
              <div class="stage-note"><Icon name="alert" />{version.id} could not be prepared for 3D. Ask Claude to look at it.</div>
            {/if}
            <div class="stage-caption">
              {#if loadError}
                <Icon name="alert" size="sm" />Could not show the model: {loadError}
              {:else if loading}
                Loading {version.id}…
              {:else}
                <Icon name="turn" size="sm" />{comparing ? 'Drag to turn both · Click a brick' : 'Drag to turn, scroll to zoom, right-drag to move · Click a brick to select it'}
              {/if}
            </div>
          {:else if renders.length}
            <img class="stage-still" src={renderSrc(renders[0], 'screen')} alt="Newest render of the model" />
            <div class="stage-caption">{webgl ? 'The newest picture of the model.' : 'This browser cannot show 3D, so this is the newest picture instead.'}</div>
          {:else if !version}
            <div class="stage-empty">
              <span class="placeholder-icon"><Icon name="scene" /></span>
              <p>Your model appears here, next to your photo, once you have chosen the figures and Claude has built
                the first version.</p>
            </div>
          {:else}
            <div class="stage-note"><Icon name="alert" />This browser cannot show 3D. Ask Claude for a picture of the model.</div>
          {/if}
        </div>

        {#if comparing}
          <div class="stage scene-stage">
            <canvas bind:this={compareCanvas} class="stage-canvas" aria-label="Model {other.id} in 3D, turning with {version.id}"></canvas>
            <div class="stage-tools">
              <button class="btn" aria-label="Close compare" title="Close compare" onclick={closeCompare}><Icon name="close" /></button>
            </div>
            {@render versionTag(other)}
            {#if !other.packed}
              <div class="stage-note"><Icon name="alert" />{other.id} could not be prepared for 3D.</div>
            {:else if compareError}
              <div class="stage-note"><Icon name="alert" />Could not show {other.id}: {compareError}</div>
            {/if}
          </div>
        {/if}
      </div>
      </div>

      {#if renders.length}
        <article class="panel renders" aria-label="Renders">
          <div class="renders-head"><h2 class="panel-title">Renders</h2><span class="panel-sub">Blender pictures, newest first</span></div>
          <ul class="render-strip">
            {#each renders as render, i (render.file)}
              <li>
                <button class="render-thumb" onclick={() => openRender(i)} aria-label="Open {renderName(render)} from {stamp(render.time)}">
                  <img src={renderSrc(render, 'thumb')} alt="" loading="lazy" draggable="false" />
                  <span>{renderName(render)}<small>{stamp(render.time)}</small></span>
                </button>
              </li>
            {/each}
          </ul>
        </article>
      {/if}
    </div>

    {#if version}
    <aside class="side scene-side">
      {#if versions.length}
        <article class="panel versions-panel" aria-label="Versions">
          <div class="panel-head"><h2 class="panel-title">Versions</h2><span class="panel-sub">{versions.length} kept</span></div>
          <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
          <ul class="versions" onkeydown={onListKey}>
            {#each newestFirst(versions) as v, i (v.id)}
              <li class="version" class:current={v.id === version.id} class:beside={v.id === other?.id}>
                <button class="version-main" aria-current={v.id === version.id ? 'true' : undefined} onclick={() => show(v.id)}>
                  <span class="version-code">{v.id}</span>
                  <span class="version-text">
                    <span class="version-note">{v.note || 'No note'}</span>
                    <span class="version-time">{#if buildState(v) === 'problems'}<span class="version-warn" role="img" aria-label="Has build problems" title="{v.problems.length} build {v.problems.length === 1 ? 'problem' : 'problems'}"></span>{/if}{stamp(v.time)}{i === 0 ? ' · newest' : ''}{v.id === version.id ? ' · on screen' : ''}{v.id === other?.id ? ' · beside' : ''}</span>
                  </span>
                </button>
                {#if webgl && v.id !== version.id}
                  <button class="btn ghost icon-only version-compare" aria-pressed={v.id === other?.id}
                          aria-label="{v.id === other?.id ? 'Stop comparing with' : 'Compare with'} {v.id}"
                          title={v.id === other?.id ? 'Stop comparing' : `Compare side by side`} onclick={() => toggleCompare(v.id)}>
                    <Icon name="compare" />
                  </button>
                {/if}
              </li>
            {/each}
          </ul>
        </article>
      {/if}

      {#if webgl && version}
        <article class="panel selection-panel" aria-label="Selected bricks">
          <div class="panel-head">
            <h2 class="panel-title">Selected bricks</h2>
            {#if mine.length}<button class="btn ghost" onclick={clear}>Clear</button>{/if}
          </div>
          {#if mine.length}
            <ul class="picked">
              {#each mine as entry, i (`${entry.version}:${entry.submodel}:${entry.line}`)}
                <li>
                  <span class="picked-label">{labels[i]}</span>
                  <button class="btn ghost icon-only" aria-label="Unselect {labels[i]}" title="Unselect" onclick={() => remove(entry)}><Icon name="close" size="sm" /></button>
                </li>
              {/each}
            </ul>
          {:else}
            <p class="picked-empty">Click a brick in the model to select it. Shift-click adds more; Esc clears.</p>
          {/if}
        </article>
      {/if}

      {#if version}
        <article class="panel problems-panel" aria-labelledby="problems-title">
          <div class="panel-head">
            <h2 class="panel-title" id="problems-title">Can it be built?</h2>
            <span class="panel-sub">{version.id}</span>
          </div>
          {#if build === 'ok'}
            <p class="build-note ok"><Icon name="check" size="sm" />No problems found</p>
          {:else if build === 'unchecked'}
            <p class="build-note">Not checked</p>
          {:else}
            <ul class="problems">
              {#each problems as problem, i (i)}
                <li>
                  <button class="problem" class:current={sameSelection(problemPicks[i], selected)}
                          aria-current={sameSelection(problemPicks[i], selected) ? 'true' : undefined}
                          title="Select these bricks" onclick={() => showProblem(i)}>
                    <Icon name="alert" size="sm" /><span>{problem.text}</span>
                  </button>
                </li>
              {/each}
            </ul>
          {/if}
        </article>
      {/if}
    </aside>
    {/if}
  </section>

  <dialog class="lightbox" bind:this={dialog} onclose={() => { lightbox = null; }} onkeydown={onDialogKey}
          aria-label="Render">
    {#if lightbox !== null && renders[lightbox]}
      {@const render = renders[lightbox]}
      <img src="/project/{render.file}" alt="{renderName(render)} from {stamp(render.time)}" />
      <div class="lightbox-bar">
        <span>{renderName(render)} · {stamp(render.time)} · {lightbox + 1} of {renders.length}</span>
        {#if renders.length > 1}
          <button class="btn" aria-label="Previous render" onclick={() => stepRender(-1)}><Icon name="left" /></button>
          <button class="btn" aria-label="Next render" onclick={() => stepRender(1)}><Icon name="right" /></button>
        {/if}
        <button class="btn" aria-label="Close" onclick={() => dialog.close()}><Icon name="close" /></button>
      </div>
    {/if}
  </dialog>
{/if}
