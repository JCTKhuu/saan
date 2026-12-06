import type { Policy, PolicyField, PolicyType } from './backend/types';
import { daysUntil, parsePence } from './format';

export const annualPence = (p: Pick<Policy, 'premiumPence' | 'frequency'>): number =>
	p.frequency === 'monthly' ? p.premiumPence * 12 : p.premiumPence;

export const monthlyPence = (p: Pick<Policy, 'premiumPence' | 'frequency'>): number =>
	p.frequency === 'monthly' ? p.premiumPence : Math.round(p.premiumPence / 12);

export type Urgency = 'overdue' | 'soon' | 'upcoming' | 'later';

/** Overdue < 0, soon <= 14, upcoming <= 60 days. */
export function urgency(days: number): Urgency {
	if (days < 0) return 'overdue';
	if (days <= 14) return 'soon';
	if (days <= 60) return 'upcoming';
	return 'later';
}

export interface Summary {
	annualSpendPence: number;
	activeCount: number;
	next: { policy: Policy; days: number } | null;
	upcoming: { policy: Policy; days: number }[];
	spendByType: { type: PolicyType; pence: number }[];
	drafts: Policy[];
}

/** Dashboard figures. Spend counts active policies only. */
export function summarise(policies: Policy[], now: Date = new Date(), horizonDays = 90): Summary {
	const active = policies.filter((p) => p.status === 'active');
	const withDays = policies
		.filter((p) => p.status !== 'lapsed')
		.map((policy) => ({ policy, days: daysUntil(policy.renewalDate, now) }))
		.sort((a, b) => a.days - b.days);

	const byType = new Map<PolicyType, number>();
	for (const p of active) byType.set(p.type, (byType.get(p.type) ?? 0) + annualPence(p));

	return {
		annualSpendPence: active.reduce((sum, p) => sum + annualPence(p), 0),
		activeCount: active.length,
		next: withDays.find((x) => x.policy.status === 'active' && x.days >= 0) ?? null,
		upcoming: withDays.filter((x) => x.days >= 0 && x.days <= horizonDays),
		spendByType: [...byType]
			.map(([type, pence]) => ({ type, pence }))
			.sort((a, b) => b.pence - a.pence),
		drafts: policies.filter((p) => p.status === 'draft')
	};
}

export type SortKey = 'renewal' | 'cost';

export function filterAndSort(
	policies: Policy[],
	type: PolicyType | 'all',
	sort: SortKey
): Policy[] {
	const out = type === 'all' ? [...policies] : policies.filter((p) => p.type === type);
	// Lapsed policies always sink to the end.
	return out.sort(
		(a, b) =>
			Number(a.status === 'lapsed') - Number(b.status === 'lapsed') ||
			(sort === 'cost'
				? annualPence(b) - annualPence(a)
				: a.renewalDate.localeCompare(b.renewalDate))
	);
}

export type FieldErrors = Partial<Record<PolicyField, string>>;

/** Validates the review form (string values as edited). Empty result means valid. */
export function validateReview(form: Record<PolicyField, string>): FieldErrors {
	const e: FieldErrors = {};
	if (!form.provider.trim()) e.provider = 'Enter the provider.';
	if (!form.startDate) e.startDate = 'Enter the start date.';
	if (!form.renewalDate) e.renewalDate = 'Enter the renewal date.';
	else if (form.startDate && form.renewalDate < form.startDate) {
		e.renewalDate = 'Renewal must be on or after the start date.';
	}
	for (const k of ['premiumPence', 'excessPence'] as const) {
		if (parsePence(form[k]) === null) e[k] = 'Enter an amount like 48.50.';
	}
	return e;
}
