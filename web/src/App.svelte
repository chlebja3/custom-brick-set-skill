<script>
  import { onMount } from 'svelte';
  import AppHeader from './components/AppHeader.svelte';
  import EmptyState from './components/EmptyState.svelte';
  import Choices from './tabs/Choices.svelte';
  import Figures from './tabs/Figures.svelte';
  import Scene from './tabs/Scene.svelte';
  import Tutorial from './tabs/Tutorial.svelte';
  import Box from './tabs/Box.svelte';
  import Print from './tabs/Print.svelte';
  import { clearDot, markDots, pollManifest } from './lib/manifest.js';
  import { loadState, saveStatus, state as saved } from './lib/state.js';
  import { waitingCount } from './lib/choices.js';
  import { TABS, TAB_IDS } from './lib/tabs.js';

  const COMPONENTS = { choices: Choices, figures: Figures, scene: Scene, box: Box, tutorial: Tutorial, print: Print };
  const PROJECT_POLL_MS = 15000;

  let tabs = $state({});                 // tab id -> the manifest's content for it
  let active = $state(tabFromHash() ?? 'figures');
  let dots = $state(new Set());
  let connection = $state({ ok: true, loaded: false, schemaMismatch: false });
  let lastChange = $state(null);
  let project = $state({ name: null, phase: null, phases: 9 });

  function tabFromHash() {
    const id = location.hash.slice(1);
    return TAB_IDS.includes(id) ? id : null;
  }

  function select(tab) {
    active = tab;
    dots = clearDot(dots, tab);
    history.replaceState(null, '', `#${tab}`);
  }

  const time = (date) => date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });

  let live = $derived.by(() => {
    if (!connection.ok) return { tone: 'live warn', text: 'The studio has stopped. Ask Claude to start it again.' };
    if ($saveStatus === 'error') return { tone: 'live warn', text: "Your choices could not be saved. Tell Claude." };
    if (!connection.loaded) return { tone: 'live wait', text: 'Connecting…' };
    return { tone: 'live', text: lastChange ? `Up to date, last change ${time(lastChange)}` : 'Up to date' };
  });

  let statuses = $derived(Object.fromEntries(TAB_IDS.map((id) => [id, tabs[id]?.status])));
  let waiting = $derived({ choices: waitingCount(tabs.choices?.decisions, $saved.choices) });
  let current = $derived(tabs[active]);
  let meta = $derived(TABS.find((tab) => tab.id === active));
  let Active = $derived(COMPONENTS[active]);

  $effect(() => {
    document.title = project.name ? `${project.name} · Studio` : 'Studio';
  });

  async function refreshProject() {
    try {
      const response = await fetch('/api/project', { cache: 'no-store' });
      if (response.ok) project = await response.json();
    } catch {
      // the manifest poll reports a lost server
    }
  }

  onMount(() => {
    loadState().catch((error) => console.warn('Could not read the saved state:', error));
    refreshProject();
    const projectTimer = setInterval(refreshProject, PROJECT_POLL_MS);
    const stop = pollManifest(
      (tab, content, { initial }) => {
        tabs[tab] = content;
        dots = markDots(dots, [tab], active, initial, { [tab]: content });
      },
      2000,
      {
        onStatus(status) {
          connection = { ok: status.ok, loaded: connection.loaded || status.ok, schemaMismatch: Boolean(status.schemaMismatch) };
          if (status.lastModified) lastChange = status.lastModified;
        },
      },
    );
    const onHash = () => {
      const tab = tabFromHash();
      if (tab && tab !== active) select(tab);
    };
    window.addEventListener('hashchange', onHash);
    return () => {
      stop();
      clearInterval(projectTimer);
      window.removeEventListener('hashchange', onHash);
    };
  });
</script>

<div class="app">
  <AppHeader name={project.name} {active} {dots} {statuses} {live} {waiting} onselect={select} />

  {#if connection.schemaMismatch}
    <div class="notice warn" role="alert">
      <svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4l9 16H3z" /><path d="M12 10v4.5M12 17.3v.2" /></svg>
      <span>This project was made with a different plugin version — ask Claude to refresh the studio.</span>
    </div>
  {/if}

  <div class="main" id="panel-{active}" role="tabpanel" aria-labelledby="tab-{active}">
    {#if !current}
      <section class="panel skeleton" aria-busy="true" aria-label="Loading"></section>
    {:else if current.status === 'later'}
      <EmptyState tab={active} hint={current.hint} text={meta.later} phase={project.phase} phases={project.phases} />
    {:else}
      {#key active}
        <Active content={current} />
      {/key}
    {/if}
  </div>
</div>
