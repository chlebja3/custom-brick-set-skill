import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

// The page is served by tools/studio.py from skills/custom-brick-set/studio/ (index.html + assets/), so every asset
// path is relative and nothing is fetched from the internet.
export default defineConfig({
  plugins: [svelte()],
  base: './',
  build: {
    outDir: fileURLToPath(new URL('../skills/custom-brick-set/studio', import.meta.url)),
    emptyOutDir: true,
    assetsDir: 'assets',
    assetsInlineLimit: 0,
    modulePreload: { polyfill: false },
    chunkSizeWarningLimit: 900,
  },
  server: {
    // `npm run dev` with a running studio.py: proxy the project and the API to it (STUDIO_URL, e.g. http://127.0.0.1:8765)
    proxy: process.env.STUDIO_URL
      ? Object.fromEntries(['/project', '/api'].map((p) => [p, { target: process.env.STUDIO_URL, headers: { host: new URL(process.env.STUDIO_URL).host } }]))
      : undefined,
  },
});
