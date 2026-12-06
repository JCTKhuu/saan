import { afterEach, describe, expect, it, vi } from 'vitest';
import { RemoteBackend } from './remote';
import { LocalBackend } from './local';
import { DemoBackend } from './demo';
import { createBackend, DEFAULT_CONFIG, getBackend, loadConfig, saveConfig } from './config';
import { mapValidationErrors, uploadTimeoutFor } from './remote';
import {
	ApiError,
	ApiTimeoutError,
	ApiUnreachableError,
	NotImplementedError,
	ValidationError
} from './types';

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
			vi.fn().mockResolvedValue({ ok: false, status: 502, statusText: 'Bad Gateway' })
		);
		await expect(new RemoteBackend('http://x').getHealth()).rejects.toThrow('API 502');
	});

	const respond = (status: number, body?: unknown) =>
		vi.fn().mockResolvedValue({
			ok: status >= 200 && status < 300,
			status,
			statusText: '',
			json: () => Promise.resolve(body)
		});

	it.each([
		['listPolicies', [], '/api/policies', undefined],
		['getPolicy', ['p 1'], '/api/policies/p%201', undefined],
		['confirmPolicy', ['p1'], '/api/policies/p1/confirm', 'POST'],
		['deletePolicy', ['p1'], '/api/policies/p1', 'DELETE'],
		['getDocument', ['d1'], '/api/documents/d1', undefined]
	] as const)('%s calls %s', async (method, args, url, verb) => {
		const f = respond(method === 'deletePolicy' ? 204 : 200, {});
		vi.stubGlobal('fetch', f);
		const r = new RemoteBackend('') as unknown as Record<string, (...a: unknown[]) => unknown>;
		await r[method](...args);
		const [calledUrl, init] = f.mock.calls[0] as [string, RequestInit | undefined];
		expect(calledUrl).toBe(url);
		expect(init?.method).toBe(verb);
	});

	it('updatePolicy sends a JSON PATCH', async () => {
		const f = respond(200, { id: 'p1' });
		vi.stubGlobal('fetch', f);
		await new RemoteBackend('').updatePolicy('p1', { provider: 'X', renewalDate: null });
		const [url, init] = f.mock.calls[0] as [string, RequestInit];
		expect(url).toBe('/api/policies/p1');
		expect(init.method).toBe('PATCH');
		expect(init.headers).toEqual({ 'Content-Type': 'application/json' });
		expect(JSON.parse(init.body as string)).toEqual({ provider: 'X', renewalDate: null });
	});

	it('uploadDocuments posts multipart `files`', async () => {
		const result = [{ id: 'd1', filename: 'a.pdf', status: 'uploaded', duplicate: false }];
		const f = respond(201, result);
		vi.stubGlobal('fetch', f);
		const files = [new File(['%PDF-'], 'a.pdf'), new File(['%PDF-'], 'b.pdf')];
		expect(await new RemoteBackend('').uploadDocuments(files)).toEqual(result);
		const [url, init] = f.mock.calls[0] as [string, RequestInit];
		expect(url).toBe('/api/documents');
		expect(init.method).toBe('POST');
		const body = init.body as FormData;
		expect(body.getAll('files').map((x) => (x as File).name)).toEqual(['a.pdf', 'b.pdf']);
	});

	it('getDocumentPreview returns the bytes from /preview', async () => {
		const buf = new ArrayBuffer(4);
		const f = vi.fn().mockResolvedValue({ ok: true, status: 200, arrayBuffer: () => buf });
		vi.stubGlobal('fetch', f);
		expect(await new RemoteBackend('').getDocumentPreview('d 1')).toBe(buf);
		expect(f.mock.calls[0][0]).toBe('/api/documents/d%201/preview');
	});

	it('getDocumentPreview rejects with ApiError 404 when there is no preview', async () => {
		vi.stubGlobal('fetch', respond(404));
		const err = await new RemoteBackend('').getDocumentPreview('d1').catch((e: unknown) => e);
		expect(err).toBeInstanceOf(ApiError);
		expect((err as ApiError).status).toBe(404);
	});

	it('getDocumentText unwraps {text}', async () => {
		const f = respond(200, { text: 'Hello' });
		vi.stubGlobal('fetch', f);
		expect(await new RemoteBackend('').getDocumentText('d1')).toBe('Hello');
		expect(f.mock.calls[0][0]).toBe('/api/documents/d1/text');
		vi.stubGlobal('fetch', respond(404));
		await expect(new RemoteBackend('').getDocumentText('d1')).rejects.toBeInstanceOf(ApiError);
	});

	it('builds the document file URL', () => {
		expect(new RemoteBackend('https://h/').documentFileUrl('d1')).toBe(
			'https://h/api/documents/d1/file'
		);
	});

	it('maps 404 on getPolicy to null', async () => {
		vi.stubGlobal('fetch', respond(404));
		expect(await new RemoteBackend('').getPolicy('x')).toBeNull();
	});

	it('maps 422 to a ValidationError with per-field messages', async () => {
		vi.stubGlobal(
			'fetch',
			respond(422, {
				detail: [
					{ loc: ['body', 'renewalDate'], msg: 'Value error, renewal must be on or after start' },
					{ loc: ['body', 'provider'], msg: 'must not be empty' }
				]
			})
		);
		const err = await new RemoteBackend('').confirmPolicy('p1').catch((e: unknown) => e);
		expect(err).toBeInstanceOf(ValidationError);
		expect((err as ValidationError).fields).toEqual({
			renewalDate: 'renewal must be on or after start',
			provider: 'must not be empty'
		});
	});

	it('wraps network failures and other statuses', async () => {
		vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
		await expect(new RemoteBackend('').listPolicies()).rejects.toBeInstanceOf(ApiUnreachableError);
		vi.stubGlobal('fetch', respond(500));
		const err = await new RemoteBackend('').listPolicies().catch((e: unknown) => e);
		expect(err).toBeInstanceOf(ApiError);
		expect((err as ApiError).status).toBe(500);
	});

	it.each([
		[413, { detail: 'schedule.pdf exceeds 20 MB' }, 'schedule.pdf exceeds 20 MB'],
		[413, undefined, 'File too large'],
		[415, { detail: 'Not a PDF' }, 'Not a PDF'],
		[415, { detail: [{ msg: 'x' }] }, 'Unsupported file type'],
		[503, { detail: 'Database unavailable' }, 'Database unavailable'],
		[503, undefined, 'The server is temporarily unavailable']
	])('surfaces upload %i detail or a fallback', async (status, body, message) => {
		vi.stubGlobal('fetch', respond(status, body));
		const err = await new RemoteBackend('')
			.uploadDocuments([new File(['x'], 'a.pdf')])
			.catch((e: unknown) => e);
		expect(err).toBeInstanceOf(ApiError);
		expect(err).toMatchObject({ status, message });
	});
});

describe('RemoteBackend upload timeout', () => {
	afterEach(() => vi.useRealTimers());

	it('aborts after the timeout with "The server didn\'t respond"', async () => {
		vi.useFakeTimers();
		const hang = vi.fn(
			(_url: string, init: RequestInit) =>
				new Promise((_resolve, reject) =>
					init.signal?.addEventListener('abort', () =>
						reject(new DOMException('aborted', 'AbortError'))
					)
				)
		);
		vi.stubGlobal('fetch', hang);
		const p = new RemoteBackend('').uploadDocuments([new File(['x'], 'a.pdf')]);
		const assertion = expect(p).rejects.toThrow(ApiTimeoutError);
		// 1-byte file: effectively the 60s base.
		await vi.advanceTimersByTimeAsync(59_999);
		expect(hang).toHaveBeenCalledOnce();
		await vi.advanceTimersByTimeAsync(1);
		await assertion;
		await expect(p).rejects.toThrow("The server didn't respond");
	});

	it('maps 503 on any call to the server detail', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn().mockResolvedValue({
				ok: false,
				status: 503,
				statusText: '',
				json: () => Promise.resolve({ detail: 'Database unavailable' })
			})
		);
		await expect(new RemoteBackend('').listPolicies()).rejects.toMatchObject({
			status: 503,
			message: 'Database unavailable'
		});
	});
});

describe('uploadTimeoutFor', () => {
	it('adds ~30s per MB to the base and caps at 15 minutes', () => {
		expect(uploadTimeoutFor(0)).toBe(60_000);
		expect(uploadTimeoutFor(10 * 1_048_576)).toBe(360_000);
		expect(uploadTimeoutFor(200 * 1_048_576)).toBe(900_000);
	});

	it('gives a large file longer before aborting', async () => {
		vi.useFakeTimers();
		const hang = vi.fn(
			(_url: string, init: RequestInit) =>
				new Promise((_resolve, reject) =>
					init.signal?.addEventListener('abort', () => reject(new DOMException('a', 'AbortError')))
				)
		);
		vi.stubGlobal('fetch', hang);
		const big = new File([new Uint8Array(2 * 1_048_576)], 'big.pdf');
		let settled = false;
		const p = new RemoteBackend('').uploadDocuments([big]).finally(() => (settled = true));
		const assertion = expect(p).rejects.toThrow(ApiTimeoutError);
		await vi.advanceTimersByTimeAsync(119_999);
		expect(settled).toBe(false);
		await vi.advanceTimersByTimeAsync(1);
		await assertion;
		vi.useRealTimers();
	});
});

describe('mapValidationErrors', () => {
	it('handles snake_case, unknown fields and string details', () => {
		expect(
			mapValidationErrors({
				detail: [
					{ loc: ['body', 'start_date'], msg: 'required' },
					{ loc: ['body'], msg: 'bad body' },
					{ loc: ['query', 'x'], msg: 'odd' }
				]
			})
		).toEqual({ startDate: 'required', form: 'bad body odd' });
		expect(mapValidationErrors({ detail: 'Nope' })).toEqual({ form: 'Nope' });
		expect(mapValidationErrors(null)).toHaveProperty('form');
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

	const REMOTE = { mode: 'remote', baseUrl: '' };

	it('defaults to same-origin remote mode', () => {
		vi.stubGlobal('localStorage', memoryStorage());
		expect(DEFAULT_CONFIG).toEqual(REMOTE);
		expect(loadConfig()).toEqual(REMOTE);
	});

	it('falls back to the default when storage is unavailable or corrupt', () => {
		vi.stubGlobal('localStorage', undefined);
		expect(loadConfig()).toEqual(REMOTE);
		const s = memoryStorage();
		s.setItem('saan.backend', '{not json');
		vi.stubGlobal('localStorage', s);
		expect(loadConfig()).toEqual(REMOTE);
		s.setItem('saan.backend', JSON.stringify({ mode: 'remote' }));
		expect(loadConfig()).toEqual(REMOTE);
	});

	it('reuses the backend instance until the config changes', () => {
		vi.stubGlobal('localStorage', memoryStorage());
		saveConfig({ mode: 'demo' });
		const a = getBackend();
		expect(getBackend()).toBe(a);
		saveConfig({ mode: 'remote', baseUrl: '' });
		expect(getBackend()).not.toBe(a);
	});

	it.each([{ mode: 'remote', baseUrl: 'https://home.example.com' }, { mode: 'demo' }] as const)(
		'round-trips $mode',
		(config) => {
			vi.stubGlobal('localStorage', memoryStorage());
			saveConfig(config);
			expect(loadConfig()).toEqual(config);
		}
	);

	it('falls back to the default when the stored mode is hidden local', () => {
		const s = memoryStorage();
		s.setItem('saan.backend', JSON.stringify({ mode: 'local' }));
		vi.stubGlobal('localStorage', s);
		expect(loadConfig()).toEqual(REMOTE);
	});
});
