<!-- Stand-in for a tab whose real view is not built yet: says what was published. -->
<script>
  import Icon from '../components/Icon.svelte';

  let { tab, label, content } = $props();
</script>

<section class="panel empty">
  <div class="empty-inner">
    <span class="placeholder-icon"><Icon name={tab} /></span>
    <h1 class="empty-title">{label} is ready</h1>
    <p class="empty-text">Claude has published revision {content.rev}. This view is still being built.</p>
  </div>
</section>
