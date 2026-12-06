import {
	ApiUnreachableError,
	type Backend,
	type DocumentChild,
	type DocumentInfo,
	type DocumentKind,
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

const DONE: DocumentStatus[] = ['parsed', 'failed', 'split'];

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

/** Accepted upload types: extensions and MIME types (HEIC MIME varies by OS, so extensions matter). */
export const ACCEPT_EXTENSIONS = [
	'.pdf',
	'.eml',
	'.msg',
	'.jpg',
	'.jpeg',
	'.png',
	'.heic',
	'.heif'
];
export const ACCEPT_MIME = [
	'application/pdf',
	'message/rfc822',
	'application/vnd.ms-outlook',
	'image/jpeg',
	'image/png',
	'image/heic',
	'image/heif'
];
export const ACCEPT = [...ACCEPT_EXTENSIONS, ...ACCEPT_MIME].join(',');
export const FORMAT_CHIPS = ['PDF', 'Email (.eml, .msg)', 'Photo (JPG, PNG, HEIC)'];

const EXT_KINDS: Record<string, DocumentKind> = {
	pdf: 'pdf',
	eml: 'email',
	msg: 'email',
	jpg: 'image',
	jpeg: 'image',
	png: 'image',
	heic: 'image',
	heif: 'image'
};

/** Best-effort kind from the name (then MIME); null when unsupported. The server decides for real. */
export function fileKind(f: { name: string; type: string }): DocumentKind | null {
	const ext = /\.([a-z0-9]+)$/i.exec(f.name)?.[1].toLowerCase();
	if (ext && ext in EXT_KINDS) return EXT_KINDS[ext];
	if (f.type === 'application/pdf') return 'pdf';
	if (f.type === 'message/rfc822' || f.type === 'application/vnd.ms-outlook') return 'email';
	if (ACCEPT_MIME.includes(f.type)) return 'image';
	return null;
}

export const isAcceptedFile = (f: { name: string; type: string }) => fileKind(f) !== null;

export interface ChildRow {
	id: string;
	filename: string;
	kind: DocumentKind;
	state: 'processing' | 'parsed' | 'failed';
	policyId: string | null;
	duplicate: boolean;
}

/** Display rows for an email's children. A child still queued or running reads as processing. */
export function childRows(children: DocumentChild[]): ChildRow[] {
	return children.map((c) => ({
		id: c.id,
		filename: c.kind === 'email_body' ? 'Email text' : c.filename,
		kind: c.kind,
		state: c.status === 'parsed' ? 'parsed' : c.status === 'failed' ? 'failed' : 'processing',
		policyId: c.policyId,
		duplicate: c.duplicate
	}));
}

/** True once an email parent is split and every child has finished. */
export function childrenSettled(doc: DocumentInfo): boolean {
	return doc.status === 'split' && childRows(doc.children).every((c) => c.state !== 'processing');
}

/** Note for an email parent when the server dropped unsupported attachments; null when none. */
export function skippedNote(n: number | null | undefined): string | null {
	return n && n > 0
		? `${n} ${n === 1 ? 'attachment' : 'attachments'} skipped (unsupported type)`
		: null;
}
