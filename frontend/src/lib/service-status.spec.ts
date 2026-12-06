import { describe, expect, it } from 'vitest';
import { ApiError, ApiTimeoutError, ApiUnreachableError, type Health } from './backend/types';
import { deriveStatus } from './service-status';

const health = (checks?: Health['checks'], status = 'ok'): { health: Health } => ({
	health: { status, version: '1.0.0', checks }
});
const keys = (s: ReturnType<typeof deriveStatus>) => s.banners.map((b) => b.key);

describe('deriveStatus', () => {
	it('is ok with healthy checks or the old shape without checks', () => {
		const s = deriveStatus(
			'remote',
			health({ database: { ok: true, detail: '' }, worker: { ok: true, detail: '' } })
		);
		expect(s).toMatchObject({ tone: 'ok', summary: 'Server ok · v1.0.0', workerOk: true });
		expect(keys(s)).toEqual([]);
		expect(deriveStatus('remote', health())).toMatchObject({ tone: 'ok', workerOk: null });
	});

	it('flags a down database as danger', () => {
		const s = deriveStatus('remote', health({ database: { ok: false, detail: 'x' } }, 'degraded'));
		expect(s.tone).toBe('down');
		expect(s.banners).toEqual([expect.objectContaining({ key: 'database', level: 'danger' })]);
		expect(
			keys(deriveStatus('remote', { error: new ApiError(503, 'Database unavailable') }))
		).toEqual(['database']);
	});

	it('warns when the worker is down but not when unknown', () => {
		const down = deriveStatus(
			'remote',
			health(
				{ database: { ok: true, detail: '' }, worker: { ok: false, detail: 'no heartbeat' } },
				'degraded'
			)
		);
		expect(down).toMatchObject({ tone: 'warning', workerOk: false });
		expect(down.banners).toEqual([expect.objectContaining({ key: 'worker', level: 'warning' })]);
		const unknown = deriveStatus('remote', health({ worker: { ok: null, detail: '' } }));
		expect(unknown).toMatchObject({ tone: 'ok', workerOk: null });
		expect(keys(unknown)).toEqual([]);
	});

	it('reports an unreachable server with a settings link', () => {
		const s = deriveStatus('remote', { error: new ApiUnreachableError() });
		expect(s.tone).toBe('down');
		expect(s.banners).toEqual([
			expect.objectContaining({ key: 'unreachable', level: 'danger', settingsLink: true })
		]);
	});

	it('treats a timeout as unreachable and other server errors as a server error', () => {
		expect(keys(deriveStatus('remote', { error: new ApiTimeoutError() }))).toEqual(['unreachable']);
		const s = deriveStatus('remote', { error: new ApiError(500, 'API 500') });
		expect(s).toMatchObject({ tone: 'down', summary: 'Server error' });
		expect(s.banners).toEqual([expect.objectContaining({ key: 'server', level: 'danger' })]);
	});

	it('always shows the demo info banner in demo mode', () => {
		const s = deriveStatus('demo', null);
		expect(s.tone).toBe('demo');
		expect(s.banners).toEqual([expect.objectContaining({ key: 'demo', level: 'info' })]);
	});

	it('is pending in server mode before the first check', () => {
		expect(deriveStatus('remote', null).tone).toBe('pending');
	});
});
