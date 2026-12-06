import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
	ApiError,
	ApiTimeoutError,
	ApiUnreachableError,
	type Backend,
	type DocumentInfo
} from './backend/types';
import { PollStoppedError, PollTimeoutError, uploadErrorMessage, waitForDocument } from './upload';

const doc = (status: DocumentInfo['status']): DocumentInfo => ({
	id: 'd1',
	filename: 'a.pdf',
	status,
	error: null,
	pageCount: null,
	policyId: status === 'parsed' ? 'p1' : null,
	createdAt: '2026-12-06T00:00:00Z'
});

const backendWith = (getDocument: Backend['getDocument']) => ({ getDocument }) as Backend;

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe('waitForDocument', () => {
	it('polls with backoff (1s, 1.5s, 2s cap) until parsed', async () => {
		const get = vi
			.fn<Backend['getDocument']>()
			.mockResolvedValueOnce(doc('uploaded'))
			.mockResolvedValueOnce(doc('processing'))
			.mockResolvedValueOnce(doc('processing'))
			.mockResolvedValueOnce(doc('processing'))
			.mockResolvedValue(doc('parsed'));
		const updates: string[] = [];
		const p = waitForDocument(backendWith(get), 'd1', { onUpdate: (d) => updates.push(d.status) });

		await vi.advanceTimersByTimeAsync(0);
		expect(get).toHaveBeenCalledTimes(1);
		await vi.advanceTimersByTimeAsync(999);
		expect(get).toHaveBeenCalledTimes(1);
		await vi.advanceTimersByTimeAsync(1);
		expect(get).toHaveBeenCalledTimes(2);
		await vi.advanceTimersByTimeAsync(1500);
		expect(get).toHaveBeenCalledTimes(3);
		await vi.advanceTimersByTimeAsync(2000);
		expect(get).toHaveBeenCalledTimes(4);
		await vi.advanceTimersByTimeAsync(2000);

		expect((await p).policyId).toBe('p1');
		expect(updates).toEqual(['uploaded', 'processing', 'processing', 'processing', 'parsed']);
	});

	it('returns failed documents without throwing', async () => {
		const p = waitForDocument(backendWith(vi.fn().mockResolvedValue(doc('failed'))), 'd1');
		expect((await p).status).toBe('failed');
	});

	it('times out', async () => {
		const p = waitForDocument(backendWith(vi.fn().mockResolvedValue(doc('processing'))), 'd1', {
			timeoutMs: 5000
		});
		const assertion = expect(p).rejects.toBeInstanceOf(PollTimeoutError);
		await vi.advanceTimersByTimeAsync(10_000);
		await assertion;
	});

	it('tolerates transient errors, then gives up', async () => {
		const get = vi
			.fn<Backend['getDocument']>()
			.mockRejectedValueOnce(new ApiUnreachableError())
			.mockResolvedValue(doc('parsed'));
		const ok = waitForDocument(backendWith(get), 'd1');
		await vi.advanceTimersByTimeAsync(1000);
		expect((await ok).status).toBe('parsed');

		const failing = waitForDocument(
			backendWith(vi.fn().mockRejectedValue(new ApiUnreachableError())),
			'd1',
			{ maxErrors: 1 }
		);
		const assertion = expect(failing).rejects.toBeInstanceOf(ApiUnreachableError);
		await vi.advanceTimersByTimeAsync(5000);
		await assertion;
	});

	it('stops when aborted', async () => {
		const ctrl = new AbortController();
		const p = waitForDocument(backendWith(vi.fn().mockResolvedValue(doc('processing'))), 'd1', {
			signal: ctrl.signal
		});
		const assertion = expect(p).rejects.toThrow();
		await vi.advanceTimersByTimeAsync(0);
		ctrl.abort();
		await assertion;
	});
});

describe('waitForDocument check', () => {
	it('stops with the check message while still processing', async () => {
		let calls = 0;
		const p = waitForDocument(backendWith(vi.fn().mockResolvedValue(doc('processing'))), 'd1', {
			check: () => (++calls >= 3 ? 'Reader down' : null)
		});
		const assertion = expect(p).rejects.toThrow(PollStoppedError);
		await vi.advanceTimersByTimeAsync(10_000);
		await assertion;
		await expect(p).rejects.toThrow('Reader down');
	});
});

describe('uploadErrorMessage', () => {
	it('explains common failures', () => {
		expect(uploadErrorMessage(new ApiError(413, 'File too large'))).toBe('File too large');
		expect(uploadErrorMessage(new ApiUnreachableError())).toMatch(/reach/);
		expect(uploadErrorMessage(new ApiTimeoutError())).toBe("The server didn't respond");
		expect(uploadErrorMessage(new ApiError(503, 'Database unavailable'))).toBe(
			'Database unavailable'
		);
	});
});
