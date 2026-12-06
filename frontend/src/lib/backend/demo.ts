import { confirmErrors } from '../policies';
import {
	ValidationError,
	type Backend,
	type DocumentInfo,
	type Health,
	type Policy,
	type PolicyField,
	type PolicyUpdate,
	type UploadResult
} from './types';

/** Local-calendar ISO date `days` from `now`. */
function isoOffset(now: Date, days: number): string {
	const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + days);
	const p = (n: number) => String(n).padStart(2, '0');
	return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

type Seed = Omit<Policy, 'startDate' | 'renewalDate' | 'endDate'> & {
	/** Days until renewal, or until the end of fixed-term cover when `fixedTerm`. */
	renewsIn: number;
	termDays?: number;
	fixedTerm?: boolean;
};

// Fictional providers and items. Renewal dates are relative to "now" so the demo never goes stale.
const SEEDS: Seed[] = [
	{
		id: 'demo-car',
		type: 'car',
		provider: 'Harbour Mutual',
		policyNumber: 'HM-MTR-480213',
		insuredItem: '2019 Skoda Octavia Estate',
		premiumPence: 4850,
		frequency: 'monthly',
		excessPence: 35000,
		status: 'active',
		renewsIn: 9
	},
	{
		id: 'demo-home',
		type: 'home',
		provider: 'Northgate Insurance',
		policyNumber: 'NG-BLD-22917',
		insuredItem: 'Buildings, 3-bed terrace',
		premiumPence: 31200,
		frequency: 'annual',
		excessPence: 25000,
		status: 'active',
		renewsIn: 41
	},
	{
		id: 'demo-contents',
		type: 'contents',
		provider: 'Quillbrook Home',
		policyNumber: 'QBH-CNT-7730',
		insuredItem: 'Contents up to £40,000',
		premiumPence: 14800,
		frequency: 'annual',
		excessPence: 10000,
		status: 'active',
		renewsIn: 132
	},
	{
		id: 'demo-pet',
		type: 'pet',
		provider: 'Bramble Pet Cover',
		policyNumber: 'BPC-0045821',
		insuredItem: 'Biscuit, Cocker Spaniel (4)',
		premiumPence: 3275,
		frequency: 'monthly',
		excessPence: 9900,
		status: 'active',
		renewsIn: 204
	},
	{
		id: 'demo-travel',
		type: 'travel',
		provider: 'Wayfarer Assurance',
		policyNumber: 'WA-AMT-119034',
		insuredItem: 'Annual multi-trip, Europe',
		premiumPence: 8900,
		frequency: 'annual',
		excessPence: 7500,
		status: 'active',
		renewsIn: 76
	},
	{
		id: 'demo-life',
		type: 'life',
		provider: 'Ashvale Life',
		policyNumber: 'AVA-TRM-5560192',
		insuredItem: 'Level term, £250,000 over 25 years',
		premiumPence: 1899,
		frequency: 'monthly',
		excessPence: null,
		status: 'active',
		// Fixed-term: ends in ~23 years rather than renewing.
		renewsIn: 23 * 365,
		termDays: 25 * 365,
		fixedTerm: true
	},
	{
		id: 'demo-gadget',
		type: 'gadget',
		provider: 'Pocketguard',
		policyNumber: 'PG-77-3301',
		insuredItem: 'Phone, 256 GB',
		premiumPence: 899,
		frequency: 'monthly',
		excessPence: 5000,
		status: 'draft',
		renewsIn: 27,
		confidence: {
			type: 0.96,
			provider: 0.91,
			policyNumber: 0.58,
			insuredItem: 0.64,
			premiumPence: 0.88,
			frequency: 0.81,
			startDate: 0.74,
			renewalDate: 0.52,
			excessPence: 0.69
		}
	},
	{
		id: 'demo-breakdown',
		type: 'other',
		provider: 'Roadwise Cover',
		policyNumber: 'RW-BRK-90412',
		insuredItem: 'Breakdown, national recovery',
		premiumPence: 6400,
		frequency: 'annual',
		excessPence: 0,
		status: 'lapsed',
		renewsIn: -18
	}
];

// Confidence for confirmed policies; drafts carry their own lower values.
const CONFIRMED: Record<PolicyField, number> = {
	type: 0.99,
	provider: 0.98,
	policyNumber: 0.95,
	insuredItem: 0.93,
	premiumPence: 0.97,
	frequency: 0.96,
	startDate: 0.94,
	renewalDate: 0.97,
	endDate: 0.95,
	excessPence: 0.92
};

const isPdf = (f: File) => f.type === 'application/pdf' || /\.pdf$/i.test(f.name);

/** In-memory sample data for designing and evaluating the UI. State lasts for the session. */
export class DemoBackend implements Backend {
	private readonly policies: Policy[];
	private readonly docs = new Map<string, DocumentInfo>();
	private readonly seen = new Map<string, string>();
	private seq = 0;

	constructor(
		private readonly now: Date = new Date(),
		private readonly parseDelayMs = 1500
	) {
		this.policies = SEEDS.map(({ renewsIn, termDays = 365, fixedTerm = false, ...p }) => ({
			...p,
			renewalDate: fixedTerm ? null : isoOffset(now, renewsIn),
			endDate: fixedTerm ? isoOffset(now, renewsIn) : null,
			startDate: isoOffset(now, renewsIn - termDays),
			documentId: null,
			confidence: p.confidence ?? { ...CONFIRMED }
		}));
	}

	getHealth(): Promise<Health> {
		return Promise.resolve({ status: 'demo', version: 'demo' });
	}

	listPolicies(): Promise<Policy[]> {
		return Promise.resolve(this.policies.map((p) => structuredClone(p)));
	}

	getPolicy(id: string): Promise<Policy | null> {
		const p = this.policies.find((x) => x.id === id);
		return Promise.resolve(p ? structuredClone(p) : null);
	}

	private find(id: string): Policy {
		const p = this.policies.find((x) => x.id === id);
		if (!p) throw new Error('Policy not found');
		return p;
	}

	async updatePolicy(id: string, patch: PolicyUpdate): Promise<Policy> {
		await Promise.resolve();
		return structuredClone(Object.assign(this.find(id), patch));
	}

	async confirmPolicy(id: string): Promise<Policy> {
		await Promise.resolve();
		const p = this.find(id);
		const errors = confirmErrors(p);
		if (Object.keys(errors).length) throw new ValidationError(errors);
		p.status = 'active';
		return structuredClone(p);
	}

	async deletePolicy(id: string): Promise<void> {
		await Promise.resolve();
		const i = this.policies.findIndex((x) => x.id === id);
		if (i >= 0) this.policies.splice(i, 1);
	}

	/** Simulates upload then parsing: each new PDF becomes a draft policy after `parseDelayMs`. */
	async uploadDocuments(files: File[]): Promise<UploadResult[]> {
		await Promise.resolve();
		return files.map((f) => {
			const key = `${f.name}:${f.size}`;
			const existing = this.seen.get(key);
			if (existing) {
				const d = this.docs.get(existing)!;
				return { id: d.id, filename: d.filename, status: d.status, duplicate: true };
			}
			const id = `demo-doc-${++this.seq}`;
			const doc: DocumentInfo = {
				id,
				filename: f.name,
				status: isPdf(f) ? 'processing' : 'failed',
				error: isPdf(f) ? null : 'Only PDF files are supported for now.',
				pageCount: null,
				policyId: null,
				createdAt: new Date().toISOString()
			};
			this.docs.set(id, doc);
			this.seen.set(key, id);
			if (isPdf(f)) setTimeout(() => this.parse(doc), this.parseDelayMs);
			return { id, filename: f.name, status: doc.status, duplicate: false };
		});
	}

	private parse(doc: DocumentInfo) {
		const policy: Policy = {
			id: `demo-policy-${doc.id}`,
			type: 'other',
			provider: 'Willowmere Insurance',
			policyNumber: `WM-${String(this.seq).padStart(6, '0')}`,
			insuredItem: '',
			// Premium, excess, item and end date "not found" to exercise the review hints.
			premiumPence: null,
			frequency: 'monthly',
			startDate: isoOffset(this.now, 0),
			renewalDate: isoOffset(this.now, 365),
			endDate: null,
			excessPence: null,
			status: 'draft',
			documentId: doc.id,
			confidence: {
				type: 0.42,
				provider: 0.9,
				policyNumber: 0.61,
				frequency: 0.8,
				startDate: 0.88,
				renewalDate: 0.66
			}
		};
		this.policies.push(policy);
		Object.assign(doc, { status: 'parsed', pageCount: 2, policyId: policy.id });
	}

	getDocument(id: string): Promise<DocumentInfo> {
		const d = this.docs.get(id);
		return d ? Promise.resolve({ ...d }) : Promise.reject(new Error('Document not found'));
	}

	documentFileUrl(): null {
		return null;
	}
}
