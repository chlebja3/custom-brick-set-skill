<!-- Small drawings for the "comes later" state, one per tab, in the style of the approved mockups. -->
<script>
  let { tab } = $props();
</script>

<svg class="empty-art" viewBox="0 0 220 150" aria-hidden="true">
  <ellipse cx="110" cy="138" rx="92" ry="8" fill="#d9d5cc" />
  {#if tab === 'figures'}
    <g>
      <rect x="18" y="58" width="50" height="56" rx="10" fill="#fff" stroke="#cdc9bf" stroke-width="1.5" />
      <path d="M29 92c0-14 7-22 14-22s14 8 14 22c-6 0-10-4-12-10-3 6-9 10-16 10z" fill="#6b3f22" />
      <circle cx="43" cy="56" r="9" fill="#ecebfa" /><text x="43" y="60" text-anchor="middle" font-family="Ubuntu Sans" font-weight="700" font-size="9.5" fill="#4a44c4">H2</text>
      <rect x="152" y="58" width="50" height="56" rx="10" fill="#fff" stroke="#cdc9bf" stroke-width="1.5" />
      <path d="M166 74h22l6 28h-34z" fill="#2e8b57" /><path d="M172 74l5 7 5-7" fill="none" stroke="#fff" stroke-width="1.6" stroke-linejoin="round" />
      <circle cx="177" cy="56" r="9" fill="#ecebfa" /><text x="177" y="60" text-anchor="middle" font-family="Ubuntu Sans" font-weight="700" font-size="9.5" fill="#4a44c4">T1</text>
    </g>
    <g>
      <rect x="104" y="18" width="12" height="6" rx="1.5" fill="#e0b222" />
      <rect x="96" y="23" width="28" height="27" rx="7" fill="#f2c230" />
      <path d="M94 31c0-9 7-14 16-14s16 5 16 14c-5 0-9-3-11-7-3 5-11 7-21 7z" fill="#6b3f22" />
      <circle cx="104.5" cy="36" r="1.9" fill="#23252b" /><circle cx="115.5" cy="36" r="1.9" fill="#23252b" />
      <path d="M104 42c3 2.6 9 2.6 12 0" fill="none" stroke="#23252b" stroke-width="1.6" stroke-linecap="round" />
      <rect x="104" y="50" width="12" height="4" fill="#e0b222" />
      <path d="M93 54h34l7 40H86z" fill="#2e8b57" /><path d="M102 54l8 10 8-10" fill="none" stroke="#fff" stroke-width="2" stroke-linejoin="round" />
      <path d="M93 56l-9 26" stroke="#26774a" stroke-width="9" stroke-linecap="round" />
      <path d="M127 56l9 26" stroke="#26774a" stroke-width="9" stroke-linecap="round" />
      <circle cx="83" cy="88" r="5" fill="#f2c230" /><circle cx="137" cy="88" r="5" fill="#f2c230" />
      <rect x="86" y="94" width="48" height="9" rx="2" fill="#2f5fa8" />
      <rect x="88" y="103" width="20" height="30" rx="2" fill="#2f5fa8" /><rect x="112" y="103" width="20" height="30" rx="2" fill="#2f5fa8" />
      <rect x="86" y="129" width="23" height="6" rx="1.5" fill="#28508f" /><rect x="111" y="129" width="23" height="6" rx="1.5" fill="#28508f" />
    </g>
  {:else if tab === 'scene'}
    <path d="M22 100l88-40 88 40-88 40z" fill="#5aa469" /><path d="M22 100v6l88 40v-6z" fill="#4a8f58" /><path d="M198 100v6l-88 40v-6z" fill="#3e7a4b" />
    <path d="M60 104l50 23 30-14" fill="none" stroke="#e9dcc0" stroke-width="9" stroke-linecap="round" stroke-linejoin="round" />
    <g transform="translate(112 52)">
      <path d="M0 14l14-6 14 6-14 6z" fill="#8a5a3b" /><path d="M0 14v22l14 6V20z" fill="#74492f" /><path d="M28 14v22l-14 6V20z" fill="#603b25" />
    </g>
    <g transform="translate(98 20)">
      <path d="M0 22l28-12 28 12-28 12z" fill="#3c9a5f" /><path d="M0 22v12l28 12V34z" fill="#2f8150" /><path d="M56 22v12L28 46V34z" fill="#256b42" />
      <g transform="translate(9 -12)"><path d="M0 22l19-8 19 8-19 8z" fill="#46ad6c" /><path d="M0 22v10l19 8V30z" fill="#3a925b" /><path d="M38 22v10l-19 8V30z" fill="#2f7a4b" />
        <circle cx="13" cy="21" r="3" fill="#5cc483" /><circle cx="25" cy="21" r="3" fill="#5cc483" /></g>
    </g>
    <g transform="translate(52 78)"><path d="M0 14l22-10 22 10-22 10z" fill="#f2b705" /><path d="M0 14v10l22 10V24z" fill="#d79f00" /><path d="M44 14v10L22 34V24z" fill="#b98900" />
      <circle cx="15" cy="12" r="3" fill="#ffd34d" /><circle cx="29" cy="12" r="3" fill="#ffd34d" /></g>
    <path d="M34 50c16-22 120-30 156 0" fill="none" stroke="#4a44c4" stroke-width="2" stroke-dasharray="1 6" stroke-linecap="round" />
    <path d="M183 41l8 9-11 3" fill="none" stroke="#4a44c4" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
  {:else if tab === 'tutorial'}
    <path d="M18 30c26-8 58-8 92 6v100c-34-14-66-14-92-6z" fill="#fff" stroke="#cdc9bf" stroke-width="1.5" />
    <path d="M202 30c-26-8-58-8-92 6v100c34-14 66-14 92-6z" fill="#fff" stroke="#cdc9bf" stroke-width="1.5" />
    <circle cx="38" cy="50" r="9" fill="#ecebfa" /><text x="38" y="54" text-anchor="middle" font-family="Ubuntu Sans" font-weight="700" font-size="11" fill="#4a44c4">1</text>
    <circle cx="130" cy="54" r="9" fill="#ecebfa" /><text x="130" y="58" text-anchor="middle" font-family="Ubuntu Sans" font-weight="700" font-size="11" fill="#4a44c4">2</text>
    <g transform="translate(52 76)"><path d="M0 14l22-10 22 10-22 10z" fill="#f2b705" /><path d="M0 14v10l22 10V24z" fill="#d79f00" /><path d="M44 14v10L22 34V24z" fill="#b98900" />
      <circle cx="15" cy="12" r="3" fill="#ffd34d" /><circle cx="29" cy="12" r="3" fill="#ffd34d" /></g>
    <g transform="translate(142 66)"><path d="M0 14l22-10 22 10-22 10z" fill="#f2b705" /><path d="M0 14v10l22 10V24z" fill="#d79f00" /><path d="M44 14v10L22 34V24z" fill="#b98900" />
      <g transform="translate(0 -16)"><path d="M0 14l22-10 22 10-22 10z" fill="#2e8b57" /><path d="M0 14v8l22 10v-8z" fill="#26774a" /><path d="M44 14v8L22 32v-8z" fill="#1f633d" /></g></g>
  {:else if tab === 'box'}
    <path d="M48 46l72-24 54 18-72 24z" fill="#fff" stroke="#cdc9bf" stroke-width="1.5" stroke-linejoin="round" />
    <path d="M48 46l54 18v72l-54-18z" fill="#fff" stroke="#cdc9bf" stroke-width="1.5" stroke-linejoin="round" />
    <path d="M102 64l72-24v72l-72 24z" fill="#f6f5f2" stroke="#cdc9bf" stroke-width="1.5" stroke-linejoin="round" />
    <path d="M48 102l54 18v16l-54-18z" fill="#2e8b57" />
    <path d="M102 120l72-24v16l-72 24z" fill="#26774a" />
    <g transform="translate(58 70) skewY(18)"><rect width="34" height="22" rx="3" fill="#ecebfa" />
      <path d="M6 16l11-5 11 5-11 5z" fill="#f2b705" /><circle cx="13" cy="15" r="1.6" fill="#ffd34d" /><circle cx="21" cy="15" r="1.6" fill="#ffd34d" /></g>
  {:else if tab === 'choices'}
    <rect x="22" y="40" width="52" height="70" rx="9" fill="#fff" stroke="#cdc9bf" stroke-width="1.5" />
    <rect x="30" y="48" width="36" height="34" rx="5" fill="#f6f5f2" /><rect x="38" y="62" width="20" height="10" rx="2" fill="#6b3f22" />
    <rect x="34" y="92" width="28" height="6" rx="3" fill="#e2dfd8" />
    <rect x="84" y="30" width="52" height="80" rx="9" fill="#fff" stroke="#4a44c4" stroke-width="2.5" />
    <rect x="92" y="38" width="36" height="34" rx="5" fill="#ecebfa" /><rect x="100" y="52" width="20" height="10" rx="2" fill="#2e8b57" />
    <rect x="96" y="82" width="28" height="6" rx="3" fill="#cdc9bf" /><rect x="96" y="94" width="28" height="9" rx="4.5" fill="#4a44c4" />
    <rect x="146" y="40" width="52" height="70" rx="9" fill="#fff" stroke="#cdc9bf" stroke-width="1.5" />
    <rect x="154" y="48" width="36" height="34" rx="5" fill="#f6f5f2" /><rect x="162" y="62" width="20" height="10" rx="2" fill="#2f5fa8" />
    <rect x="158" y="92" width="28" height="6" rx="3" fill="#e2dfd8" />
    <circle cx="134" cy="32" r="10" fill="#2c7a4b" /><path d="M129.5 32.2l3 3 5.5-6" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" />
  {:else}
    <g filter="drop-shadow(0 3px 5px rgba(40, 32, 20, .18))"><rect x="34" y="16" width="152" height="114" rx="2" fill="#fff" /></g>
    <path d="M30 26h8M44 12v8M190 26h-8M176 12v8M30 120h8M44 134v-8M190 120h-8M176 134v-8" stroke="#23252b" stroke-width="1" />
    <rect x="80" y="30" width="60" height="18" fill="#2e8b57" opacity=".85" />
    <rect x="80" y="48" width="60" height="44" fill="#ecebfa" />
    <rect x="50" y="48" width="30" height="44" fill="#f2b705" opacity=".55" /><rect x="140" y="48" width="30" height="44" fill="#f2b705" opacity=".55" />
    <rect x="80" y="92" width="60" height="18" fill="#2e8b57" opacity=".85" />
    <path d="M80 30h60v18h30v44h-30v18H80V92H50V48h30z" fill="none" stroke="#d81b60" stroke-width="1.6" stroke-linejoin="round" />
    <path d="M80 48h60M80 92h60M80 48v44M140 48v44" fill="none" stroke="#1e7bd6" stroke-width="1.4" stroke-dasharray="4 3" />
    <path d="M100 66l10-4.5 10 4.5-10 4.5z" fill="#f2b705" /><path d="M100 66v5l10 4.5v-5z" fill="#d79f00" /><path d="M120 66v5l-10 4.5v-5z" fill="#b98900" />
  {/if}
</svg>
