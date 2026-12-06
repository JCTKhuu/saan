import { describe, expect, it } from 'vitest';
import { readStashedFiles, stashFiles } from './shared-files';

function fakeStore(): CacheStorage {
	const caches = new Map<string, Map<string, Response>>();
	return {
		delete: (n: string) => Promise.resolve(caches.delete(n)),
		has: (n: string) => Promise.resolve(caches.has(n)),
		open: (n: string) => {
			if (!caches.has(n)) caches.set(n, new Map());
			const m = caches.get(n)!;
			return Promise.resolve({
				put: (k: string, r: Response) => Promise.resolve(void m.set(k, r)),
				keys: () => Promise.resolve([...m.keys()]),
				match: (k: string) => Promise.resolve(m.get(k))
			});
		}
	} as unknown as CacheStorage;
}

describe('shared files stash', () => {
	it('round-trips names and content', async () => {
		const store = fakeStore();
		await stashFiles([new File(['hello'], 'a b.pdf', { type: 'application/pdf' })], store);
		const [f] = await readStashedFiles(store);
		expect(f.name).toBe('a b.pdf');
		expect(f.type).toBe('application/pdf');
		expect(await f.text()).toBe('hello');
	});

	it('returns [] when nothing is stashed', async () => {
		expect(await readStashedFiles(fakeStore())).toEqual([]);
	});
});
