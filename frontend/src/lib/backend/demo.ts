import type { Backend, Health, Policy, PolicyField } from './types';

/** Local-calendar ISO date `days` from `now`. */
function isoOffset(now: Date, days: number): string {
	const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + days);
	const p = (n: number) => String(n).padStart(2, '0');
	return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

type Seed = Omit<Policy, 'startDate' | 'renewalDate'> & { renewsIn: number; termDays?: number };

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
		excessPence: 0,
		status: 'active',
		renewsIn: 301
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
	excessPence: 0.92
};

/** In-memory sample data for designing and evaluating the UI. */
export class DemoBackend implements Backend {
	private readonly policies: Policy[];

	constructor(now: Date = new Date()) {
		this.policies = SEEDS.map(({ renewsIn, termDays = 365, ...p }) => ({
			...p,
			renewalDate: isoOffset(now, renewsIn),
			startDate: isoOffset(now, renewsIn - termDays),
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
}
