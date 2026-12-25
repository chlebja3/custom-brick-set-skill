<script>
  import { ICONS } from '../lib/icons.js';

  let { name, size = '' } = $props();
</script>

<svg class="icon {size}" viewBox="0 0 24 24" aria-hidden="true">{@html ICONS[name]}</svg>
