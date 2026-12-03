# MedFlow Frontend, Bundle & PWA Report (Phase 4)

## Build Toolchain & Bundle Comparison
Migrated from legacy Create React App (`react-scripts 5.0.1`) to **Vite 8.4.1** (`@vitejs/plugin-react`), removing `react-scripts`, `ajv`, and unused `clsx` (reduced npm dependency tree from **1,332 packages / 37 vulnerabilities** to **138 packages / 2 vulnerabilities**).

| Metric | Before (CRA `react-scripts`) | After (Vite 8.4.1) |
|---|---:|---:|
| Main entry bundle (gzip) | `83.48 kB` (`main.*.js`) | `30.98 kB` (`index-*.js`) + `51.06 kB` (`vendor-*.js`) |
| CSS bundle (gzip) | `10.83 kB` | `9.99 kB` |
| Lazy route chunks (gzip) | `1.97–24.48 kB` | `0.44–9.85 kB` per route |
| Production build time | ~20–45s | `3.37s` |
| npm packages / vulnerabilities | 1,332 / 37 (2 critical) | 138 / 2 (0 critical) |

## Environment-Driven API & Error Resilience
* **`VITE_API_URL`** (`frontend/src/api/client.js`): All Axios requests and PDF URLs read `import.meta.env.VITE_API_URL` (defaulting to `/api` via Vite dev proxy locally), with a 15-second timeout for unreliable networks.
* **`ErrorBoundary.jsx`**: Wraps application routes so transient network/chunk failures render a clear reload screen instead of a blank screen.

## PWA Installability & Safe Caching (`frontend/public/`)
* **`manifest.json`**: Configured `MedFlow`, `display: standalone`, `#2563eb` theme color, and compressed maskable icons (`192x192` at 499 B, `512x512` at 1,864 B, `180x180` Apple touch icon at 469 B).
* **`sw.js`**: Caches only the static app shell (`/`, `/index.html`, `/manifest.json`, `/icons/*`, `/assets/*`). Explicitly **bypasses caching** for `/api/*`, `/health/*`, `/admin/*`, `/media/*`, cross-origin requests, non-GET requests, and `Authorization` requests.
* **Logout cleanup (`AuthContext.js`)**: Clears `localStorage`, `sessionStorage`, all `window.caches`, and signals `CLEAR_CACHES` to the active service worker on sign-out.

## Lighthouse Audit Results (`vite preview` @ `http://127.0.0.1:4173`)
* **Performance:** `94 / 100`
* **Accessibility:** `100 / 100` (fixed `<main>` landmark, sequential heading hierarchy, `aria-label` on notifications button, and WCAG contrast >= 4.5:1)
* **Best Practices:** `100 / 100`
* **SEO:** `100 / 100`
