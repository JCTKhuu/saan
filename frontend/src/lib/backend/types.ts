export interface Health {
	status: string;
	version: string;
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
	/** Per `frequency` period, in integer pence. */
	premiumPence: number;
	frequency: Frequency;
	/** ISO date (YYYY-MM-DD). */
	startDate: string;
	renewalDate: string;
	excessPence: number;
	status: PolicyStatus;
	/** Parser confidence per field, 0–1. Absent for manually entered policies. */
	confidence?: Partial<Record<PolicyField, number>>;
}

export type PolicyField = Exclude<keyof Policy, 'id' | 'status' | 'confidence'>;

/** Thrown when the selected backend does not support an operation yet. */
export class NotImplementedError extends Error {
	constructor(what: string) {
		super(`${what} is not implemented on the server yet`);
		this.name = 'NotImplementedError';
	}
}

export interface Backend {
	getHealth(): Promise<Health>;
	listPolicies(): Promise<Policy[]>;
	/** Resolves to null when no policy has this id. */
	getPolicy(id: string): Promise<Policy | null>;
}
