export interface HealthCheck {
	/** null = unknown (e.g. no worker heartbeat yet). */
	ok: boolean | null;
	detail: string;
}

export interface Health {
	/** 'ok' | 'degraded'; older servers send only 'ok' and no checks. */
	status: string;
	version: string;
	checks?: { database?: HealthCheck; worker?: HealthCheck };
}

export const POLICY_TYPES = [
	'car',
	'home',
	'contents',
	'pet',
	'travel',
	'life',
	'gadget',
	'other'
] as const;
export type PolicyType = (typeof POLICY_TYPES)[number];
export type Frequency = 'monthly' | 'annual';
export type PolicyStatus = 'active' | 'draft' | 'lapsed';

export interface Policy {
	id: string;
	type: PolicyType;
	provider: string;
	policyNumber: string;
	insuredItem: string;
	/** Per `frequency` period, in integer pence; null when not found. */
	premiumPence: number | null;
	frequency: Frequency;
	/** ISO date (YYYY-MM-DD); null when not yet known (e.g. unparsed draft). */
	startDate: string | null;
	renewalDate: string | null;
	/** Fixed-term cover (e.g. life) ends rather than renews. */
	endDate: string | null;
	excessPence: number | null;
	status: PolicyStatus;
	/** Source document, when the policy was parsed from an upload. */
	documentId?: string | null;
	/** Parser confidence per extracted field, 0–1; fields not found are absent. */
	confidence?: Partial<Record<PolicyField, number>>;
}

export const POLICY_FIELDS = [
	'type',
	'provider',
	'policyNumber',
	'insuredItem',
	'premiumPence',
	'frequency',
	'startDate',
	'renewalDate',
	'endDate',
	'excessPence'
] as const;
export type PolicyField = (typeof POLICY_FIELDS)[number];
export type PolicyUpdate = Partial<Pick<Policy, PolicyField>>;

/** Per-field messages; `form` holds errors not tied to one field. */
export type FieldErrors = Partial<Record<PolicyField | 'form', string>>;

export type DocumentStatus = 'uploaded' | 'processing' | 'parsed' | 'failed';

export interface UploadResult {
	id: string;
	filename: string;
	status: DocumentStatus;
	duplicate: boolean;
}

export interface DocumentInfo {
	id: string;
	filename: string;
	status: DocumentStatus;
	error: string | null;
	pageCount: number | null;
	policyId: string | null;
	createdAt: string;
}

/** Thrown when the selected backend does not support an operation yet. */
export class NotImplementedError extends Error {
	constructor(what: string) {
		super(`${what} is not implemented yet`);
		this.name = 'NotImplementedError';
	}
}

/** The server could not be reached at all (network error, DNS, CORS). */
export class ApiUnreachableError extends Error {
	constructor(cause?: unknown) {
		super('Could not reach the Saan server', { cause });
		this.name = 'ApiUnreachableError';
	}
}

/** The server accepted the connection but didn't answer in time. */
export class ApiTimeoutError extends Error {
	constructor() {
		super("The server didn't respond");
		this.name = 'ApiTimeoutError';
	}
}

/** Non-2xx response. */
export class ApiError extends Error {
	constructor(
		readonly status: number,
		message: string
	) {
		super(message);
		this.name = 'ApiError';
	}
}

/** 422 with per-field messages. */
export class ValidationError extends ApiError {
	constructor(readonly fields: FieldErrors) {
		super(422, 'Some details need fixing');
		this.name = 'ValidationError';
	}
}

export interface Backend {
	getHealth(): Promise<Health>;
	listPolicies(): Promise<Policy[]>;
	/** Resolves to null when no policy has this id. */
	getPolicy(id: string): Promise<Policy | null>;
	updatePolicy(id: string, patch: PolicyUpdate): Promise<Policy>;
	/** Validates and activates a draft. Rejects with ValidationError on 422. */
	confirmPolicy(id: string): Promise<Policy>;
	deletePolicy(id: string): Promise<void>;
	uploadDocuments(files: File[]): Promise<UploadResult[]>;
	getDocument(id: string): Promise<DocumentInfo>;
	/** URL to download the original file, or null if this backend has none. */
	documentFileUrl(id: string): string | null;
}
