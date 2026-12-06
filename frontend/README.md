# Saan frontend

SvelteKit (Svelte 5, TypeScript) static SPA, built with adapter-static (fallback `index.html`, SSR off).

- Pages get the backend via `src/lib/backend/config.ts` (remote or local, stored in localStorage); never call `fetch` directly.
- `npm run dev`: dev server; `/api` proxied to http://localhost:8000
- `npm run build`: static output in `build/`; `npm run preview` to serve it
- `npm run check | lint | format | test`

## PWA

- `static/manifest.webmanifest` includes an Android `share_target` (POST multipart to `/upload-share`); the service worker stashes shared files in the Cache API and redirects to `/upload?shared=1`.
- `src/service-worker/index.ts` caches the app shell only and never touches `/api`.
- Icons in `static/` are placeholders (umbrella SVG + PNG 192/512).
- Docker: Caddy serves the build and proxies `/api` to `api:8000`.
