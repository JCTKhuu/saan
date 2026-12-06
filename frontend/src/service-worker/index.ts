import { self as sw } from '$app/service-worker';
import { immutable, assets } from '$app/manifest';
import { version } from '$app/env';
import { CACHE as PENDING_CACHE, stashFiles } from '#lib/shared-files.js';

const CACHE = `shell-${version}`;
const ALL = [...immutable.map((f) => f.path), ...assets.map((f) => f.path), '/index.html'];
// pdf.js and its worker are large and need the server anyway: load them on demand, uncached.
const EXCLUDE_LIST = '/_app/precache-exclude.json';
const EXCLUDE_PATTERN = /pdf\.worker|pdfjs/;
let SHELL = ALL.filter((p) => !EXCLUDE_PATTERN.test(p));

async function precache() {
	const excluded = await fetch(EXCLUDE_LIST)
		.then((r) => (r.ok ? (r.json() as Promise<string[]>) : []))
		.catch(() => []);
	SHELL = ALL.filter((p) => !EXCLUDE_PATTERN.test(p) && !excluded.includes(p));
	await (await caches.open(CACHE)).addAll(SHELL);
}

sw.addEventListener('install', (e) => {
	e.waitUntil(precache());
	void sw.skipWaiting();
});

sw.addEventListener('activate', (e) => {
	e.waitUntil(
		caches
			.keys()
			.then((keys) =>
				Promise.all(
					keys.filter((k) => k !== CACHE && k !== PENDING_CACHE).map((k) => caches.delete(k))
				)
			)
			.then(() => sw.clients.claim())
	);
});

sw.addEventListener('fetch', (e) => {
	const { request } = e;
	const url = new URL(request.url);
	// Web Share Target: stash files, then hand off to /upload
	if (request.method === 'POST' && url.pathname === '/upload-share') {
		e.respondWith(
			(async () => {
				const data = await request.formData();
				const files = data.getAll('files').filter((v): v is File => v instanceof File);
				await stashFiles(files);
				return Response.redirect('/upload?shared=1', 303);
			})()
		);
		return;
	}
	// Never cache the API; ignore non-GET and cross-origin requests
	if (request.method !== 'GET' || url.origin !== sw.location.origin) return;
	if (url.pathname.startsWith('/api')) return;

	e.respondWith(
		(async () => {
			const cache = await caches.open(CACHE);
			if (SHELL.includes(url.pathname)) {
				const hit = await cache.match(url.pathname);
				if (hit) return hit;
			}
			try {
				return await fetch(request);
			} catch (err) {
				// Offline navigation: serve the SPA shell
				if (request.mode === 'navigate') {
					const shell = await cache.match('/index.html');
					if (shell) return shell;
				}
				throw err;
			}
		})()
	);
});
