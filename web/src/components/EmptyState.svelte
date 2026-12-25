<!-- "Comes later": a tab that has no content yet. The title is the manifest's hint; the bar shows the project's phase. -->
<script>
  import EmptyArt from './EmptyArt.svelte';

  let { tab, hint, text, phase = null, phases = 9 } = $props();
</script>

<section class="panel empty" aria-label="{hint}">
  <div class="empty-inner">
    <EmptyArt {tab} />
    <h1 class="empty-title">{hint}</h1>
    <p class="empty-text">{text}</p>
    {#if phase !== null}
      <ul class="phases" aria-label="Phase {Math.min(Math.max(phase, 1), phases)} of {phases}">
        {#each Array.from({ length: phases }, (_, i) => i + 1) as n (n)}
          <li class:done={n < phase} class:now={n === phase}></li>
        {/each}
      </ul>
      <span class="phases-label">
        {#if phase < 1}You are setting up (phase 0){:else}You are at phase {Math.min(phase, phases)} of {phases}{/if}
      </span>
    {/if}
  </div>
</section>
