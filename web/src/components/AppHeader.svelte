<!-- Header: the set's name, the six tabs (←/→/Home/End move between them), and whether the page is up to date. -->
<script>
  import Icon from './Icon.svelte';
  import { TABS } from '../lib/tabs.js';

  let { name, active, dots, statuses, live, onselect, waiting = {} } = $props();   // waiting: tab -> decisions open
  let buttons = $state({});

  function onkeydown(event) {
    const index = TABS.findIndex((tab) => tab.id === active);
    const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: TABS.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const tab = TABS[(next + TABS.length) % TABS.length].id;
    onselect(tab);
    buttons[tab]?.focus();
  }
</script>

<header class="header">
  <div class="brand">
    <svg class="brand-mark" viewBox="0 0 34 34" aria-hidden="true">
      <rect x="1" y="1" width="32" height="32" rx="9" fill="#4a44c4" />
      <circle cx="11.5" cy="11.5" r="4.6" fill="#fff" opacity=".95" /><circle cx="22.5" cy="11.5" r="4.6" fill="#fff" opacity=".95" />
      <circle cx="11.5" cy="22.5" r="4.6" fill="#fff" opacity=".95" /><circle cx="22.5" cy="22.5" r="4.6" fill="#fff" opacity=".55" />
    </svg>
    <div class="brand-text">
      <span class="brand-kicker">Your custom set</span>
      <span class="brand-name">{name ?? 'Studio'}</span>
    </div>
  </div>

  <div class="tabs" role="tablist" aria-label="Studio" tabindex="-1" {onkeydown}>
    {#each TABS as tab (tab.id)}
      <button
        class="tab"
        class:is-later={statuses[tab.id] === 'later' && tab.id !== active}
        role="tab"
        id="tab-{tab.id}"
        aria-selected={tab.id === active}
        aria-controls="panel-{tab.id}"
        tabindex={tab.id === active ? 0 : -1}
        bind:this={buttons[tab.id]}
        onclick={() => onselect(tab.id)}
      >
        <Icon name={tab.id} />
        <span>{tab.label}</span>
        {#if waiting[tab.id]}
          <span class="tab-badge" title="{waiting[tab.id]} waiting for your decision">{waiting[tab.id]}<span class="sr-only"> waiting for your decision</span></span>
        {:else if dots.has(tab.id)}<span class="tab-dot" title="New since you last looked"></span>{/if}
      </button>
    {/each}
  </div>

  <div class="header-status" role="status" aria-live="polite">
    <span class={live.tone}></span><span class="header-status-text" class:quiet={!live.tone.includes('warn')}>{live.text}</span>
  </div>
</header>
