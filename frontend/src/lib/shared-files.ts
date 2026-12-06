// Shared files (Android share_target) are stashed in the Cache API until /upload reads them.
export const CACHE = 'pending-uploads';
const prefix = '/__pending-uploads/';

export async function stashFiles(files: File[], store: CacheStorage = caches): Promise<void> {
	await store.delete(CACHE);
	const cache = await store.open(CACHE);
	await Promise.all(
		files.map((f, i) =>
			cache.put(
				`${prefix}${i}`,
				new Response(f, {
					headers: { 'Content-Type': f.type, 'X-Filename': encodeURIComponent(f.name) }
				})
			)
		)
	);
}

export async function readStashedFiles(store: CacheStorage = caches): Promise<File[]> {
	if (!(await store.has(CACHE))) return [];
	const cache = await store.open(CACHE);
	const out: File[] = [];
	for (const req of await cache.keys()) {
		const res = await cache.match(req);
		if (!res) continue;
		const name = decodeURIComponent(res.headers.get('X-Filename') ?? 'shared-file');
		out.push(new File([await res.blob()], name, { type: res.headers.get('Content-Type') ?? '' }));
	}
	return out;
}

export const clearStashedFiles = (store: CacheStorage = caches) => store.delete(CACHE);
