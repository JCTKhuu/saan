import {
	ApiUnreachableError,
	type Backend,
	type DocumentInfo,
	type DocumentStatus
} from './backend/types';

export class PollTimeoutError extends Error {
	constructor() {
		super('Still processing after a long time. Check back later.');
		this.name = 'PollTimeoutError';
	}
}

/** Polling was stopped by the `check` option. */
export class PollStoppedError extends Error {
	constructor(message: string) {
		super(message);
		this.name = 'PollStoppedError';
	}
}

export interface PollOptions {
	initialMs?: number;
	maxMs?: number;
	factor?: number;
	timeoutMs?: number;
	/** Consecutive request failures tolerated before giving up. */
	maxErrors?: number;
	signal?: AbortSignal;
	onUpdate?: (doc: DocumentInfo) => void;
	/** Called while still processing; a returned message stops polling with PollStoppedError. */
	check?: () => string | null;
}

const DONE: DocumentStatus[] = ['parsed', 'failed'];

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
	return new Promise((resolve, reject) => {
		if (signal?.aborted) return reject(signal.reason as Error);
		const t = setTimeout(resolve, ms);
		signal?.addEventListener(
			'abort',
			() => {
				clearTimeout(t);
				reject(signal.reason as Error);
			},
			{ once: true }
		);
	});
}

/** Polls a document until parsed or failed, backing off from 1s to 2s. */
export async function waitForDocument(
	backend: Backend,
	id: string,
	{
		initialMs = 1000,
		maxMs = 2000,
		factor = 1.5,
		timeoutMs = 120_000,
		maxErrors = 3,
		signal,
		onUpdate,
		check
	}: PollOptions = {}
): Promise<DocumentInfo> {
	const deadline = Date.now() + timeoutMs;
	let delay = initialMs;
	let errors = 0;
	for (;;) {
		try {
			const doc = await backend.getDocument(id);
			errors = 0;
			onUpdate?.(doc);
			if (DONE.includes(doc.status)) return doc;
		} catch (e) {
			if (++errors > maxErrors) throw e;
		}
		const stop = check?.();
		if (stop) throw new PollStoppedError(stop);
		if (Date.now() + delay > deadline) throw new PollTimeoutError();
		await sleep(delay, signal);
		delay = Math.min(delay * factor, maxMs);
	}
}

/** Human message for a failed upload request. */
export function uploadErrorMessage(e: unknown): string {
	if (e instanceof ApiUnreachableError) return 'Could not reach the server.';
	return e instanceof Error ? e.message : 'Upload failed.';
}
