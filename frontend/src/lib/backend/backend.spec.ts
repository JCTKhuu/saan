import { afterEach, describe, expect, it, vi } from 'vitest';
import { RemoteBackend } from './remote';
import { LocalBackend } from './local';
import { DemoBackend } from './demo';
import { createBackend, DEFAULT_CONFIG, loadConfig, saveConfig } from './config';
import { NotImplementedError, POLICY_TYPES } from './types';

afterEach(() => vi.unstubAllGlobals());

const okFetch = () =>
	vi.fn().mockResolvedValue({
		ok: true,
		json: () => Promise.resolve({ status: 'ok', version: '0.1.0' })
	});

describe('RemoteBackend', () => {
	it('uses same origin when baseUrl is empty', async () => {
		const f = okFetch();
		vi.stubGlobal('fetch', f);
		expect(await new RemoteBackend('').getHealth()).toEqual({ status: 'ok', version: '0.1.0' });
		expect(f).toHaveBeenCalledWith('/api/health', undefined);
	});

	it('prefixes a non-empty baseUrl and trims trailing slashes', async () => {
		const f = okFetch();
		vi.stubGlobal('fetch', f);
		await new RemoteBackend('https://home.example.com/').getHealth();
		expect(f).toHaveBeenCalledWith('https://home.example.com/api/health', undefined);
	});

	it('throws on non-ok responses', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn().mockResolvedValue({ ok: false, status: 503, statusText: 'Unavailable' })
		);
		await expect(new RemoteBackend('http://x').getHealth()).rejects.toThrow('API 503');
	});

	it('rejects policy calls as not implemented without fetching', async () => {
		const f = okFetch();
		vi.stubGlobal('fetch', f);
		const r = new RemoteBackend('');
		await expect(r.listPolicies()).rejects.toBeInstanceOf(NotImplementedError);
		await expect(r.getPolicy('x')).rejects.toThrow('not implemented on the server yet');
		expect(f).not.toHaveBeenCalled();
	});
});

describe('DemoBackend', () => {
	const now = new Date(2026, 11, 6);
	const demo = new DemoBackend(now);
	const days = (iso: string) => {
		const [y, m, d] = iso.split('-').map(Number);
		return Math.round((new Date(y, m - 1, d).getTime() - now.getTime()) / 86_400_000);
	};

	it('returns 6-8 well-formed policies', async () => {
		const list = await demo.listPolicies();
		expect(list.length).toBeGreaterThanOrEqual(6);
		expect(list.length).toBeLessThanOrEqual(8);
		expect(new Set(list.map((p) => p.id)).size).toBe(list.length);
		for (const p of list) {
			expect(POLICY_TYPES).toContain(p.type);
			expect(['monthly', 'annual']).toContain(p.frequency);
			expect(['active', 'draft', 'lapsed']).toContain(p.status);
			expect(Number.isInteger(p.premiumPence) && p.premiumPence > 0).toBe(true);
			expect(Number.isInteger(p.excessPence) && p.excessPence >= 0).toBe(true);
			expect(p.startDate).toMatch(/^\d{4}-\d{2}-\d{2}$/);
			expect(p.renewalDate > p.startDate).toBe(true);
		}
	});

	it('covers the renewal and review scenarios the UI needs', async () => {
		const list = await demo.listPolicies();
		const active = list.filter((p) => p.status === 'active');
		expect(active.some((p) => days(p.renewalDate) >= 0 && days(p.renewalDate) <= 14)).toBe(true);
		expect(active.some((p) => days(p.renewalDate) > 14 && days(p.renewalDate) <= 60)).toBe(true);
		const draft = list.find((p) => p.status === 'draft');
		expect(Object.values(draft?.confidence ?? {}).some((c) => c < 0.7)).toBe(true);
	});

	it('gets by id and returns copies', async () => {
		const [first] = await demo.listPolicies();
		first.provider = 'changed';
		expect((await demo.getPolicy(first.id))?.provider).not.toBe('changed');
		expect(await demo.getPolicy('missing')).toBeNull();
		expect((await demo.getHealth()).status).toBe('demo');
	});
});

describe('createBackend', () => {
	it('selects by mode', async () => {
		expect(createBackend({ mode: 'remote', baseUrl: '' })).toBeInstanceOf(RemoteBackend);
		expect(createBackend({ mode: 'demo' })).toBeInstanceOf(DemoBackend);
		const local = createBackend({ mode: 'local' });
		expect(local).toBeInstanceOf(LocalBackend);
		await expect(local.getHealth()).rejects.toBeInstanceOf(NotImplementedError);
	});
});

describe('config persistence', () => {
	const memoryStorage = () => {
		const m = new Map<string, string>();
		return {
			getItem: (k: string) => m.get(k) ?? null,
			setItem: (k: string, v: string) => void m.set(k, v)
		};
	};

	it('defaults to demo mode', () => {
		vi.stubGlobal('localStorage', memoryStorage());
		expect(DEFAULT_CONFIG).toEqual({ mode: 'demo' });
		expect(loadConfig()).toEqual({ mode: 'demo' });
	});

	it('falls back to demo when storage is unavailable or corrupt', () => {
		vi.stubGlobal('localStorage', undefined);
		expect(loadConfig()).toEqual({ mode: 'demo' });
		const s = memoryStorage();
		s.setItem('saan.backend', '{not json');
		vi.stubGlobal('localStorage', s);
		expect(loadConfig()).toEqual({ mode: 'demo' });
		s.setItem('saan.backend', JSON.stringify({ mode: 'remote' }));
		expect(loadConfig()).toEqual({ mode: 'demo' });
	});

	it.each([
		{ mode: 'remote', baseUrl: 'https://home.example.com' },
		{ mode: 'demo' },
		{ mode: 'local' }
	] as const)('round-trips $mode', (config) => {
		vi.stubGlobal('localStorage', memoryStorage());
		saveConfig(config);
		expect(loadConfig()).toEqual(config);
	});
});
