<!--
  Choices tab: whenever Claude needs the user's decision, it publishes a question with 2-8 options (pictures and/or a
  model shown in 3D, a label, a short note) with `studio.py choice`. The user compares them side by side, clicks the one
  they want (several when the decision allows it) and may add a comment; the answer is saved to state.json as
  choices.<id> = {picked, comment, key, time} for Claude to read. Open decisions are on top, newest first; answered
  ones move by themselves into a folded "Decided" section below (one answered on this visit stays on top for a few
  seconds, and while the user types in it), so only open questions stay in view and in the tab's badge.
  Text options (box names, taglines) show their wording large instead of a picture. A decision with `own` has a "My own
  wording" field under the options, saved verbatim as choices.<id>.own; with one pick it replaces the picked option
  (and picking an option sets the wording aside: it stays in the field, marked "not used", until the page reloads).
-->
<script>
  import { onDestroy, untrack } from 'svelte';
  import Icon from '../components/Icon.svelte';
  import { state as saved, saveState } from '../lib/state.js';
  import { createViewer, hasWebGL } from '../lib/viewer.js';
  import {
    answerFor, answerLabel, answerPatch, arrange, isAnswered, isTextOption, KEEP_MS, ownAnswer, pickAnswer, quoted,
    stillKept, views,
  } from '../lib/choices.js';

  let { content } = $props();
  const webgl = hasWebGL();
  const LETTERS = 'ABCDEFGH';

  let decisions = $derived(content.decisions ?? []);
  let answers = $derived($saved.choices ?? {});
  let kept = $state(new Map());           // id -> time of the last change on this visit: on top for a moment
  let now = $state(Date.now());
  let focused = $state(null);             // the open decision the user is typing in: it stays on top
  let drafts = $state({});                // decision id -> own wording typed on this visit (kept when set aside)
  let groups = $derived(arrange(decisions, answers, kept, now, focused));
  let timer = null;

  function tick() {
    now = Date.now();
    kept = stillKept(kept, now);
    if (!kept.size) {
      clearInterval(timer);
      timer = null;
    }
  }

  onDestroy(() => clearInterval(timer));

  let shown = $state(null);               // {decision, option, index} in the lightbox
  let dialog = $state();
  let canvas = $state();
  let viewer = $state.raw(null);
  let modelError = $state(null);
  let modelLoading = $state(false);

  let shownViews = $derived(shown ? views(shown.option) : []);
  let shownView = $derived(shownViews[shown?.index ?? 0] ?? null);

  function keep(decision) {
    if (!groups.open.some((d) => d.id === decision.id)) return;   // a change in "Decided" leaves it there
    now = Date.now();
    kept = new Map([...kept, [decision.id, now]]);
    timer ??= setInterval(tick, Math.min(1000, KEEP_MS / 4));
  }

  function leave(decision, event) {
    if (focused === decision.id && !event.currentTarget.contains(event.relatedTarget)) {
      focused = null;
      keep(decision);                     // after typing: a moment more, then it moves
    }
  }

  function choose(decision, id) {
    const answer = answerFor(decision, answers);
    if (answer.own) drafts = { ...drafts, [decision.id]: answer.own };
    const next = pickAnswer(decision, answer, id);
    keep(decision);                       // before saving: once answered it would already count as decided
    saveState(answerPatch(decision, next.picked, answer.comment, undefined, next.own));
  }

  function writeOwn(decision, text) {
    const answer = answerFor(decision, answers);
    drafts = { ...drafts, [decision.id]: text };
    const next = ownAnswer(decision, answer, text);
    keep(decision);
    saveState(answerPatch(decision, next.picked, answer.comment, undefined, next.own));
  }

  function comment(decision, text) {
    const answer = answerFor(decision, answers);
    keep(decision);
    saveState(answerPatch(decision, answer.picked, text, undefined, answer.own));
  }

  function open(decision, option, index = 0) {
    shown = { decision, option, index };
    dialog?.showModal();
  }

  function step(delta) {
    const count = shownViews.length;
    if (count > 1) shown = { ...shown, index: (shown.index + delta + count) % count };
  }

  function onDialogKey(event) {
    if (event.target.closest?.('canvas')) return;
    if (event.key === 'ArrowRight') step(1);
    else if (event.key === 'ArrowLeft') step(-1);
  }

  // The 3D view lives in the lightbox only (one WebGL view for the whole tab).
  $effect(() => {
    const element = canvas;
    if (!element) return;
    const made = untrack(() => createViewer(element, { background: null, shadows: true, fitWidth: true }));
    viewer = made;
    return () => {
      made.dispose();
      viewer = null;
    };
  });

  $effect(() => {
    const target = viewer;
    const view = shownView;
    if (!target || view?.kind !== 'model') return;
    modelError = null;
    modelLoading = true;
    target.loadLDraw(`/project/${view.packed.file}`)
      .then(() => { modelLoading = false; })
      .catch((reason) => {
        modelLoading = false;
        modelError = String(reason?.message ?? reason);
      });
  });

  const stamp = (iso) => {
    const date = new Date(iso);
    if (Number.isNaN(date.getTime())) return '';
    const today = date.toDateString() === new Date().toDateString();
    return date.toLocaleString([], today ? { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }
      : { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  };
</script>

{#snippet card(decision, inOpen = false)}
  {@const answer = answerFor(decision, answers)}
  <article class="panel choice" aria-label={decision.question}
           onfocusin={(event) => { if (inOpen && event.target.matches('textarea')) focused = decision.id; }}
           onfocusout={(event) => leave(decision, event)}>
    <header class="choice-head">
      <h2 class="choice-question">{decision.question}</h2>
      <span class="choice-meta">{decision.many ? 'Pick one or more' : 'Pick one'}{decision.own ? (decision.many ? ', and add your own' : ' or write your own') : ''} · {stamp(decision.time)}</span>
      {#if isAnswered(decision, answers)}
        <span class="badge ok"><Icon name="check" size="sm" /><span class="badge-text">Saved for Claude: {answerLabel(decision, answer)}</span></span>
        {#if inOpen}<span class="choice-moving">Moves to “Decided” below in a moment</span>{/if}
      {:else if answer.stale}
        <span class="badge warn"><Icon name="alert" size="sm" />The options changed: pick again</span>
      {/if}
    </header>
    <div class="choice-options" role={decision.many ? 'group' : 'radiogroup'} aria-label={decision.question}>
      {#each decision.options as option, i (option.id)}
        {@const list = views(option)}
        {@const chosen = answer.picked.includes(option.id)}
        <div class="choice-option" class:chosen class:text-option={isTextOption(option)}>
          {#if isTextOption(option)}
            <div class="choice-body">
              <div class="choice-label"><span class="choice-letter">{LETTERS[i]}</span>{option.label !== option.text ? option.label : ''}</div>
              <blockquote class="choice-text">{quoted(option.text)}</blockquote>
              {#if option.note}<p class="choice-note">{option.note}</p>{/if}
            </div>
          {:else if list.length}
            <button class="choice-media" onclick={() => open(decision, option, 0)}
                    aria-label="Enlarge {option.label}" title="Click to enlarge">
              {#if list[0].kind === 'image'}
                <img src="/project/{list[0].file}" alt={option.label} draggable="false" />
              {:else}
                <span class="choice-model"><Icon name="box" /><span>Turn it in 3D</span></span>
              {/if}
              {#if list.length > 1}<span class="choice-count">{list.length} views{option.model ? ' · 3D' : ''}</span>{/if}
            </button>
          {:else}
            <span class="choice-media choice-letter-art" aria-hidden="true">{LETTERS[i]}</span>
          {/if}
          {#if !isTextOption(option)}
            <div class="choice-body">
              <div class="choice-label"><span class="choice-letter">{LETTERS[i]}</span>{option.label}</div>
              {#if option.note}<p class="choice-note">{option.note}</p>{/if}
            </div>
          {/if}
          <button class="btn choice-pick" class:primary={chosen}
                  role={decision.many ? 'checkbox' : 'radio'} aria-checked={chosen}
                  onclick={() => choose(decision, option.id)}>
            {#if chosen}<Icon name="check" />{decision.many ? 'Chosen (click to remove)' : 'Your choice'}{:else}Choose this{/if}
          </button>
        </div>
      {/each}
    </div>
    {#if decision.own}
      {@const draft = answer.own || drafts[decision.id] || ''}
      {@const unused = !answer.own && draft.trim() !== ''}
      <div class="choice-own" class:unused class:chosen={answer.own.trim() !== ''}>
        <label class="choice-own-title" for="own-{decision.id}">
          My own wording <small>{decision.many ? '(added to what you picked)' : '(instead of the options above)'}</small>
        </label>
        <textarea id="own-{decision.id}" rows="3" maxlength="300" value={draft}
                  placeholder="Write it exactly as it should appear; line breaks stay"
                  oninput={(event) => writeOwn(decision, event.currentTarget.value)}></textarea>
        {#if unused}
          <span class="choice-own-hint">Not used: you picked an option above.
            <button class="btn" onclick={() => writeOwn(decision, draft)}>Use my wording instead</button></span>
        {:else if answer.own.trim()}
          <span class="choice-own-hint ok"><Icon name="check" size="sm" />Saved for Claude exactly as written.</span>
        {/if}
      </div>
    {/if}
    <label class="choice-comment">
      <span>Comment for Claude <small>(optional)</small></span>
      <textarea rows="2" maxlength="2000" value={answer.comment} placeholder="Anything Claude should know about your choice"
                oninput={(event) => comment(decision, event.currentTarget.value)}></textarea>
    </label>
  </article>
{/snippet}

<section class="choices" aria-label="Choices">
  <div class="hint choices-hint"><Icon name="chat" /><span>Your pick is saved for Claude at once. Tell Claude in chat when you have chosen.</span></div>

  {#each groups.open as decision (decision.id)}
    {@render card(decision, true)}
  {:else}
    <div class="panel choices-none">
      <Icon name="check" />
      <span>Nothing waits for your decision right now. When Claude asks you to choose, the options show here.</span>
    </div>
  {/each}

  {#if groups.done.length}
    <details class="choices-decided">
    <summary class="choices-history-title">Decided ({groups.done.length}) <small>· click to see or change an answer</small></summary>
    {#each groups.done as decision (decision.id)}
      {@const answer = answerFor(decision, answers)}
      <details class="panel choice-past">
        <summary>
          <span class="choice-past-question">{decision.question}</span>
          <span class="badge ok"><Icon name="check" size="sm" /><span class="badge-text">{answerLabel(decision, answer)}</span></span>
          {#if answer.comment}<span class="choice-past-comment">“{answer.comment}”</span>{/if}
          <span class="choice-meta">{stamp(decision.time)}</span>
        </summary>
        {@render card(decision)}
      </details>
    {/each}
    </details>
  {/if}
</section>

<dialog class="lightbox choice-lightbox" bind:this={dialog} onclose={() => { shown = null; }} onkeydown={onDialogKey}
        aria-label="Option">
  {#if shown && shownView}
    {#if shownView.kind === 'image'}
      <img src="/project/{shownView.file}" alt={shown.option.label} />
    {:else if webgl}
      <div class="stage choice-stage">
        <canvas bind:this={canvas} class="stage-canvas" aria-label="{shown.option.label} in 3D"></canvas>
        <div class="stage-tools">
          <button class="btn" aria-label="Turn around" title="Turn around" onclick={() => viewer?.turnAround()}><Icon name="turn" /></button>
          <button class="btn" aria-label="Reset view" title="Reset view" onclick={() => viewer?.resetView()}><Icon name="reset" /></button>
        </div>
        <div class="stage-caption">
          {#if modelError}<Icon name="alert" size="sm" />Could not show the model: {modelError}
          {:else if modelLoading}Loading…{:else}<Icon name="turn" size="sm" />Drag to turn{/if}
        </div>
      </div>
    {:else}
      <p class="choice-no3d">This browser cannot show 3D. Ask Claude for a picture of this option.</p>
    {/if}
    {@const chosen = answerFor(shown.decision, answers).picked.includes(shown.option.id)}
    <div class="lightbox-bar">
      <span>{LETTERS[shown.decision.options.findIndex((o) => o.id === shown.option.id)]} · {shown.option.label}{shownViews.length > 1 ? ` · ${shown.index + 1} of ${shownViews.length}` : ''}</span>
      {#if shownViews.length > 1}
        <button class="btn" aria-label="Previous view" onclick={() => step(-1)}><Icon name="left" /></button>
        <button class="btn" aria-label="Next view" onclick={() => step(1)}><Icon name="right" /></button>
      {/if}
      <button class="btn" class:primary={!chosen} onclick={() => choose(shown.decision, shown.option.id)}>
        {#if chosen}<Icon name="check" />{shown.decision.many ? 'Chosen (click to remove)' : 'Your choice'}{:else}Choose this{/if}
      </button>
      <button class="btn" aria-label="Close" onclick={() => dialog.close()}><Icon name="close" /></button>
    </div>
  {/if}
</dialog>
