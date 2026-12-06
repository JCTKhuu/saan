import {
	ApiError,
	ApiTimeoutError,
	ApiUnreachableError,
	POLICY_FIELDS,
	ValidationError,
	type Backend,
	type DocumentInfo,
	type FieldErrors,
	type Health,
	type Policy,
	type PolicyField,
	type PolicyUpdate,
	type UploadResult
} from './types';

const TIMEOUT = Symbol('timeout');

/** Error bodies are best-effort: null if missing or not JSON. */
async function readJson(res: Response): Promise<unknown> {
	try {
		return (await res.json()) as unknown;
	} catch {
		return null;
	}
}

const camel = (s: string) => s.replace(/_([a-z])/g, (_, c: string) => c.toUpperCase());

/**
 * Maps a 422 body to per-field messages. Accepts FastAPI's `{detail: [{loc, msg}]}`
 * (snake or camel field names) and a plain `{detail: "..."}`.
 */
export function mapValidationErrors(body: unknown): FieldErrors {
	const out: FieldErrors = {};
	const detail = (body as { detail?: unknown } | null)?.detail;
	if (typeof detail === 'string') return { form: detail };
	if (!Array.isArray(detail)) return { form: 'The server rejected these details.' };
	for (const d of detail as { loc?: unknown[]; msg?: string }[]) {
		const last = d.loc?.at(-1);
		const name = typeof last === 'string' ? camel(last) : '';
		const key = (POLICY_FIELDS as readonly string[]).includes(name)
			? (name as PolicyField)
			: 'form';
		const msg = (d.msg ?? 'Invalid value').replace(/^Value error, /, '');
		out[key] = out[key] ? `${out[key]} ${msg}` : msg;
	}
	return out;
}

// Statuses whose server `detail` is shown to the user, with fallbacks.
const DETAIL_ERRORS: Record<number, string> = {
	413: 'File too large',
	415: 'Unsupported file type',
	503: 'The server is temporarily unavailable'
};

export const UPLOAD_TIMEOUT_MS = 60_000;

/** Upload timeout: base plus ~30s per MB for slow uplinks, capped at 15 minutes. */
export function uploadTimeoutFor(bytes: number, baseMs = UPLOAD_TIMEOUT_MS): number {
	return Math.min(baseMs + (bytes / 1_048_576) * 30_000, 15 * 60_000);
}

export class RemoteBackend implements Backend {
	private readonly base: string;

	constructor(
		baseUrl = '',
		private readonly uploadTimeoutMs = UPLOAD_TIMEOUT_MS
	) {
		this.base = `${baseUrl.replace(/\/+$/, '')}/api`;
	}

	private async send(path: string, init?: RequestInit): Promise<Response> {
		let res: Response;
		try {
			res = await fetch(`${this.base}${path}`, init);
		} catch (e) {
			if (init?.signal?.aborted && init.signal.reason === TIMEOUT) throw new ApiTimeoutError();
			throw new ApiUnreachableError(e);
		}
		if (res.ok) return res;
		if (res.status === 422) {
			throw new ValidationError(mapValidationErrors(await readJson(res)));
		}
		const fallback = DETAIL_ERRORS[res.status];
		if (fallback) {
			const detail = ((await readJson(res)) as { detail?: unknown } | null)?.detail;
			throw new ApiError(res.status, typeof detail === 'string' && detail ? detail : fallback);
		}
		throw new ApiError(res.status, `API ${res.status} ${res.statusText}`);
	}

	private async json<T>(path: string, init?: RequestInit): Promise<T> {
		return (await (await this.send(path, init)).json()) as T;
	}

	private jsonBody(method: string, body: unknown): RequestInit {
		return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
	}

	getHealth() {
		return this.json<Health>('/health');
	}

	listPolicies() {
		return this.json<Policy[]>('/policies');
	}

	async getPolicy(id: string): Promise<Policy | null> {
		try {
			return await this.json<Policy>(`/policies/${encodeURIComponent(id)}`);
		} catch (e) {
			if (e instanceof ApiError && e.status === 404) return null;
			throw e;
		}
	}

	updatePolicy(id: string, patch: PolicyUpdate) {
		return this.json<Policy>(`/policies/${encodeURIComponent(id)}`, this.jsonBody('PATCH', patch));
	}

	confirmPolicy(id: string) {
		return this.json<Policy>(`/policies/${encodeURIComponent(id)}/confirm`, { method: 'POST' });
	}

	async deletePolicy(id: string): Promise<void> {
		await this.send(`/policies/${encodeURIComponent(id)}`, { method: 'DELETE' });
	}

	async uploadDocuments(files: File[]): Promise<UploadResult[]> {
		const body = new FormData();
		for (const f of files) body.append('files', f, f.name);
		const ctrl = new AbortController();
		const bytes = files.reduce((n, f) => n + f.size, 0);
		const timer = setTimeout(
			() => ctrl.abort(TIMEOUT),
			uploadTimeoutFor(bytes, this.uploadTimeoutMs)
		);
		try {
			return await this.json<UploadResult[]>('/documents', {
				method: 'POST',
				body,
				signal: ctrl.signal
			});
		} catch (e) {
			// Also covers an abort while reading the response body.
			if (ctrl.signal.reason === TIMEOUT && !(e instanceof ApiError)) throw new ApiTimeoutError();
			throw e;
		} finally {
			clearTimeout(timer);
		}
	}

	getDocument(id: string) {
		return this.json<DocumentInfo>(`/documents/${encodeURIComponent(id)}`);
	}

	async getDocumentPreview(id: string): Promise<ArrayBuffer> {
		return (await this.send(`/documents/${encodeURIComponent(id)}/preview`)).arrayBuffer();
	}

	async getDocumentText(id: string): Promise<string> {
		const { text } = await this.json<{ text: string }>(`/documents/${encodeURIComponent(id)}/text`);
		return text;
	}

	documentFileUrl(id: string): string {
		return `${this.base}/documents/${encodeURIComponent(id)}/file`;
	}
}
