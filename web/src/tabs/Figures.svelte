<!--
  Figures tab: a person's whole photo (or, without one, the user's own description of them as a quote card), the live 3D figure and Claude's shortlisted candidates per slot. The combination
  on screen and the starred ones are saved to state.json (figures.<name>.combo / .stars) so Claude can read them.
-->
<script>
  import { onDestroy } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import { state as saved, saveState } from '../lib/state.js';
  import { createViewer, hasWebGL } from '../lib/viewer.js';
  import {
    SLOTS,
    SLOT_NAMES,
    assemble,
    candidateAt,
    chosen,
    comboLabel,
    copyText,
    isEmpty,
    isPick,
    isStarred,
    resolveCombo,
    stepId,
    toggleStar,
  } from '../lib/figure.js';

  let { content } = $props();

  const webgl = hasWebGL();
  const FRONT = [0.32, 0.2, 1];        // the figure's face points to +z once LDraw's y is flipped

  let names = $derived(Object.keys(content.people ?? {}));
  let chosenName = $state(null);
  let name = $derived(names.includes(chosenName) ? chosenName : names[0]);
  let person = $derived(content.people?.[name]);
  let saved_ = $derived($saved.figures?.[name] ?? {});
  let combo = $derived(person ? resolveCombo(person, saved_.combo) : {});
  let stars = $derived(saved_.stars ?? []);
  let starred = $derived(isStarred(stars, combo));
  let picked = $derived(person ? isPick(person, combo) : false);
  let candidates = $derived(person ? chosen(person, combo) : {});
  let slots = $derived(SLOTS.filter((slot) => person?.slots?.[slot]?.length));
  let facts = $derived([
    { label: 'From the photo', items: person?.facts?.photo ?? [] },
    { label: 'From what you told Claude', items: person?.facts?.told ?? [] },
  ].filter((group) => group.items.length));

  let hovered = $state({});        // slot -> candidate id under the pointer (its reason shows in the slot header)
  let copied = $state(false);
  let canvas = $state();
  let viewer = null;
  let shownFor = null;
  let viewError = $state(null);
  const tileRefs = {};

  function selectPerson(next) {
    chosenName = next;
    hovered = {};
  }

  function onPeopleKey(event) {
    const moves = { ArrowRight: 1, ArrowLeft: -1 };
    let index = names.indexOf(name);
    if (event.key in moves) index = (index + moves[event.key] + names.length) % names.length;
    else if (event.key === 'Home') index = 0;
    else if (event.key === 'End') index = names.length - 1;
    else return;
    event.preventDefault();
    selectPerson(names[index]);
    event.currentTarget.querySelectorAll('[role="tab"]')[index]?.focus();
  }

  function choose(slot, id, focus = false) {
    if (!id || combo[slot] === id) return;
    saveState({ figures: { [name]: { combo: { ...combo, [slot]: id } } } });
    if (focus) queueMicrotask(() => tileRefs[`${slot}:${id}`]?.focus());
  }

  function step(slot, delta, focus = false) {
    choose(slot, stepId(person.slots[slot], combo[slot], delta), focus);
  }

  function onTilesKey(event, slot) {
    const list = person.slots[slot];
    const moves = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
    if (event.key in moves) step(slot, moves[event.key], true);
    else if (event.key === 'Home') choose(slot, list[0].id, true);
    else if (event.key === 'End') choose(slot, list.at(-1).id, true);
    else return;
    event.preventDefault();
  }

  function toggleStarred() {
    saveState({ figures: { [name]: { combo: { ...combo }, stars: toggleStar(stars, combo) } } });
  }

  async function copy() {
    const text = copyText(name, combo);
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const area = Object.assign(document.createElement('textarea'), { value: text });
      document.body.append(area);
      area.select();
      document.execCommand('copy');
      area.remove();
    }
    copied = true;
    setTimeout(() => { copied = false; }, 1600);
  }

  /** "Green fleece: she walks the dog" -> bold "Green fleece", plain rest. */
  function splitReason(reason) {
    const at = reason.indexOf(': ');
    return at < 0 ? [reason, ''] : [reason.slice(0, at), reason.slice(at)];
  }

  function headFor(slot) {
    const id = hovered[slot] ?? combo[slot];
    return candidateAt(person.slots[slot], id).candidate;
  }

  $effect(() => {
    if (!canvas || !webgl || !person) return;
    let parts;
    try {
      parts = assemble(content.rig, candidates);
    } catch (error) {
      viewError = error.message;
      return;
    }
    viewer ??= createViewer(canvas, { background: null, shadows: true, view: FRONT, fitRoom: 1.12 });
    const refit = shownFor !== name;
    shownFor = name;
    viewer.loadParts(parts, { refit })
      .then(() => { viewError = null; })
      .catch((reason) => { viewError = String(reason?.message ?? reason); });
  });

  onDestroy(() => viewer?.dispose());
</script>

{#snippet pickMark()}
  <svg class="pick-mark" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="8" /><path d="M8 3.6l1.3 2.7 2.9.4-2.1 2 .5 2.9L8 10.2l-2.6 1.4.5-2.9-2.1-2 2.9-.4z" fill="#fff" /></svg>
{/snippet}

{#if person}
  <div class="toolbar-row">
    <!-- svelte-ignore a11y_interactive_supports_focus -->
    <div class="people" role="tablist" aria-label="People and pets" tabindex="-1" onkeydown={onPeopleKey}>
      {#each names as other (other)}
        <button class="person" role="tab" aria-selected={other === name} tabindex={other === name ? 0 : -1}
                onclick={() => selectPerson(other)}>
          <span class="person-face">
            {#if content.people[other].avatar}<img src="/project/{content.people[other].avatar}" alt="" />{/if}
          </span>{other}
        </button>
      {/each}
    </div>
    <div class="hint"><Icon name="chat" /><span><span class="hint-long">Your choice on screen is saved for Claude.</span>{" "}In chat, say <q>use the figure on screen</q></span></div>
  </div>

  <section class="figures">
    <div class="compare">
      <article class="panel photo-panel" aria-label={person.photo ? `${name}'s photo` : `How you described ${name}`}>
        {#if person.photo}
          <div class="photo-frame">
            <img src="/project/{person.photo}" alt="Photo of {name}, as Claude saw it" />
          </div>
        {/if}
        {#if person.description}
          <figure class="description-card" class:alone={!person.photo}>
            <figcaption>{person.photo ? 'In your words' : `No photo of ${name}. How you described them:`}</figcaption>
            <blockquote>{person.description}</blockquote>
          </figure>
        {/if}
        {#if facts.length}
          <div class="facts">
            {#each facts as group (group.label)}
              <div class="facts-group"><span class="facts-label">{group.label}</span>
                <div class="facts-chips">{#each group.items as item, i (i)}<span class="chip">{item}</span>{/each}</div></div>
            {/each}
          </div>
        {/if}
      </article>

      <div class="stage figure-stage">
        {#if webgl}
          <canvas bind:this={canvas} class="stage-canvas" aria-label="{name}'s figure in 3D: {comboLabel(combo)}"></canvas>
          <div class="stage-tools">
            <button class="btn" aria-label="Turn around" title="Turn around" onclick={() => viewer?.turnAround()}><Icon name="turn" /></button>
            <button class="btn" aria-label="Reset view" title="Reset view" onclick={() => viewer?.resetView()}><Icon name="reset" /></button>
          </div>
        {:else}
          <div class="figure-flat" aria-label="{name}'s figure, part by part">
            {#each SLOTS.filter((slot) => candidates[slot] && !isEmpty(candidates[slot])) as slot (slot)}
              <img src="/project/{candidates[slot].thumb}" alt="{SLOT_NAMES[slot]} {candidates[slot].id}" />
            {/each}
          </div>
        {/if}
        <div class="stage-caption">
          {#if viewError}
            <Icon name="alert" size="sm" />Could not show the figure: {viewError}
          {:else if webgl}
            <Icon name="turn" size="sm" />Drag to turn
          {:else}
            This browser cannot show 3D, so these are the parts.
          {/if}
        </div>
      </div>
    </div>

    <article class="panel parts-panel" aria-label="{name}'s parts">
      <div class="parts-head">
        <div class="combo-label"><span>{name}:</span> {comboLabel(combo)}</div>
        <button class="btn icon-only" class:copied onclick={copy} aria-label="Copy combination" title={copied ? 'Copied' : 'Copy'}>
          <Icon name={copied ? 'check' : 'copy'} />
        </button>
        <button class="btn icon-only" class:star-on={starred} aria-pressed={starred} onclick={toggleStarred}
                aria-label={starred ? 'Starred' : 'Star this combination'} title={starred ? 'Starred' : 'Star this combination'}>
          <Icon name="star" />
        </button>
        <span class="sr-only" aria-live="polite">{copied ? 'Copied' : ''}</span>
        <span class="parts-legend">
          {#if picked}
            <span class="badge pick">{@render pickMark()}Claude's pick</span>
          {:else}
            {@render pickMark()}Claude's pick
          {/if}
          <span class="parts-legend-sep"></span><span class="parts-legend-keys">Click a part, or use the arrow keys</span>
        </span>
      </div>
      <ul class="slots">
        {#each slots as slot (slot)}
          {@const list = person.slots[slot]}
          {@const current = candidateAt(list, combo[slot])}
          {@const shown = headFor(slot)}
          {@const reason = splitReason(shown.reason)}
          <li class="slot">
            <div class="slot-head">
              <span class="slot-name">{SLOT_NAMES[slot]}</span>
              <span class="slot-reason" class:previewing={shown.id !== combo[slot]} title="{shown.id}: {shown.reason}">
                <span class="slot-code">{shown.id}</span><b>{reason[0]}</b>{reason[1]}
              </span>
              {#if person.pick?.[slot] && person.pick[slot] !== combo[slot]}
                <button class="slot-note" title="Back to Claude's pick: {person.pick[slot]}" onclick={() => choose(slot, person.pick[slot])}>
                  {@render pickMark()}{person.pick[slot]}
                </button>
              {/if}
              <span class="stepper slot-stepper" role="group" aria-label="Step through {SLOT_NAMES[slot].toLowerCase()}">
                <button aria-label="Previous {SLOT_NAMES[slot].toLowerCase()}" title="Previous" onclick={() => step(slot, -1)}><Icon name="left" size="sm" /></button>
                <span class="stepper-value"><span class="stepper-count">{current.index + 1} of {list.length}</span></span>
                <button aria-label="Next {SLOT_NAMES[slot].toLowerCase()}" title="Next" onclick={() => step(slot, 1)}><Icon name="right" size="sm" /></button>
              </span>
            </div>
            <!-- svelte-ignore a11y_interactive_supports_focus -->
            <div class="tiles" role="radiogroup" aria-label={SLOT_NAMES[slot]} onkeydown={(event) => onTilesKey(event, slot)}
                 onpointerleave={() => { hovered = { ...hovered, [slot]: undefined }; }}>
              {#each list as candidate (candidate.id)}
                {@const isPicked = person.pick?.[slot] === candidate.id}
                {@const label = `${candidate.id}: ${candidate.reason}${isPicked ? " (Claude's pick)" : ''}`}
                <button class="tile" role="radio" aria-checked={candidate.id === combo[slot]}
                        tabindex={candidate.id === combo[slot] ? 0 : -1} title={label} aria-label={label}
                        bind:this={tileRefs[`${slot}:${candidate.id}`]}
                        onclick={() => choose(slot, candidate.id)}
                        onpointerenter={() => { hovered = { ...hovered, [slot]: candidate.id }; }}>
                  {#if isEmpty(candidate)}
                    <span class="tile-art tile-nothing">nothing</span>
                  {:else if candidate.thumb}
                    <img class="tile-art" src="/project/{candidate.thumb}" alt="" draggable="false" />
                  {:else}
                    <span class="tile-art tile-icon"><Icon name={slot} /></span>
                  {/if}
                  <span class="tile-code">{candidate.id}</span>
                  {#if isPicked}{@render pickMark()}{/if}
                </button>
              {/each}
            </div>
          </li>
        {/each}
      </ul>
    </article>
  </section>
{/if}
