import {
	POLICY_FIELDS,
	type FieldErrors,
	type Frequency,
	type Policy,
	type PolicyField,
	type PolicyType,
	type PolicyUpdate
} from './backend/types';
import { daysUntil, formatDate, formatRelativeDays, parsePence } from './format';

type Premium = Pick<Policy, 'premiumPence' | 'frequency'>;

/** Null when the premium is unknown. */
export const annualPence = ({ premiumPence: p, frequency }: Premium): number | null =>
	p === null ? null : frequency === 'monthly' ? p * 12 : p;

export const monthlyPence = ({ premiumPence: p, frequency }: Premium): number | null =>
	p === null ? null : frequency === 'monthly' ? p : Math.round(p / 12);

export type Urgency = 'overdue' | 'soon' | 'upcoming' | 'later';

/** Overdue < 0, soon <= 14, upcoming <= 60 days. */
export function urgency(days: number): Urgency {
	if (days < 0) return 'overdue';
	if (days <= 14) return 'soon';
	if (days <= 60) return 'upcoming';
	return 'later';
}

export interface DueItem {
	policy: Policy;
	days: number;
	/** 'end' for fixed-term cover with no renewal date. */
	kind: 'renewal' | 'end';
}

export interface Summary {
	annualSpendPence: number;
	activeCount: number;
	/** Active policies left out of spend because their premium is unknown. */
	noPremiumCount: number;
	next: DueItem | null;
	upcoming: DueItem[];
	spendByType: { type: PolicyType; pence: number }[];
	drafts: Policy[];
}

/** Renewal date if any, else the end date of fixed-term cover. */
export function dueDate(p: Policy, now: Date = new Date()): DueItem | null {
	if (p.renewalDate) return { policy: p, days: daysUntil(p.renewalDate, now), kind: 'renewal' };
	if (p.endDate) return { policy: p, days: daysUntil(p.endDate, now), kind: 'end' };
	return null;
}

/** Dashboard figures. Spend counts active policies with a known premium. */
export function summarise(policies: Policy[], now: Date = new Date(), horizonDays = 90): Summary {
	const active = policies.filter((p) => p.status === 'active');
	const due = policies
		.filter((p) => p.status !== 'lapsed')
		.map((p) => dueDate(p, now))
		.filter((x): x is DueItem => x !== null)
		.sort((a, b) => a.days - b.days);

	const byType = new Map<PolicyType, number>();
	let total = 0;
	for (const p of active) {
		const a = annualPence(p);
		if (a === null) continue;
		total += a;
		byType.set(p.type, (byType.get(p.type) ?? 0) + a);
	}

	return {
		annualSpendPence: total,
		activeCount: active.length,
		noPremiumCount: active.filter((p) => p.premiumPence === null).length,
		next:
			due.find((x) => x.kind === 'renewal' && x.policy.status === 'active' && x.days >= 0) ?? null,
		upcoming: due.filter((x) => x.days >= 0 && x.days <= horizonDays),
		spendByType: [...byType]
			.map(([type, pence]) => ({ type, pence }))
			.sort((a, b) => b.pence - a.pence),
		drafts: policies.filter((p) => p.status === 'draft')
	};
}

export type BadgeTone = 'neutral' | 'accent' | 'warning' | 'danger';

/** Text and tone for a policy's renewal/end badge. */
export function dueBadge(p: Policy, now: Date = new Date()): { text: string; tone: BadgeTone } {
	const d = dueDate(p, now);
	if (!d) return { text: 'No renewal date', tone: 'warning' };
	if (d.kind === 'end') {
		const date = formatDate(p.endDate ?? '');
		return { text: d.days < 0 ? `Ended ${date}` : `Ends ${date}`, tone: 'neutral' };
	}
	const tones: Record<Urgency, BadgeTone> = {
		overdue: 'danger',
		soon: 'accent',
		upcoming: 'warning',
		later: 'neutral'
	};
	const rel = formatRelativeDays(d.days);
	return { text: d.days < 0 ? `Expired ${rel}` : `Renews ${rel}`, tone: tones[urgency(d.days)] };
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
				? (annualPence(b) ?? -1) - (annualPence(a) ?? -1)
				: // Renewal, else end date; neither sorts last.
					(a.renewalDate ?? a.endDate ?? '9999').localeCompare(
						b.renewalDate ?? b.endDate ?? '9999'
					))
	);
}

export type PolicyForm = Record<PolicyField, string>;

/** Optional on confirm, so never counted as missing. */
export const OPTIONAL_FIELDS: readonly PolicyField[] = ['insuredItem', 'excessPence', 'endDate'];
// Selects always hold a value (server defaults), so they're never blanked.
const SELECT_FIELDS: readonly PolicyField[] = ['type', 'frequency'];

// Server placeholders for a field the parser didn't find.
const isPlaceholder = (v: unknown) => v === null || v === '' || v === 0;

/**
 * Fields the parser didn't find and nobody has filled in since: only for drafts from a
 * document. Selects (type, frequency) always hold a usable default, so they're excluded.
 */
export function notFoundFields(p: Policy): PolicyField[] {
	if (p.status !== 'draft' || !p.documentId || !p.confidence) return [];
	const conf = p.confidence;
	return POLICY_FIELDS.filter(
		(f) => conf[f] === undefined && !SELECT_FIELDS.includes(f) && isPlaceholder(p[f])
	);
}

/** Selects with no confidence on a parsed draft: a server default was assumed, so check it. */
export function assumedFields(p: Policy): PolicyField[] {
	if (p.status !== 'draft' || !p.documentId || !p.confidence) return [];
	const conf = p.confidence;
	return SELECT_FIELDS.filter((f) => conf[f] === undefined);
}

/** Not-found fields that confirm requires (renewal is satisfied by an end date and vice versa). */
export function missingRequired(p: Policy): PolicyField[] {
	const notFound = notFoundFields(p);
	const found = (f: PolicyField) => !notFound.includes(f);
	return notFound.filter(
		(f) =>
			!OPTIONAL_FIELDS.includes(f) &&
			f !== 'policyNumber' &&
			!(f === 'renewalDate' && found('endDate'))
	);
}

/** Banner text: low-confidence plus missing counts; null when everything was read clearly. */
export function reviewSummary(lowCount: number, missingCount: number): string | null {
	const parts: string[] = [];
	if (lowCount)
		parts.push(
			`${lowCount} field${lowCount === 1 ? '' : 's'} need${lowCount === 1 ? 's' : ''} a closer look`
		);
	if (missingCount)
		parts.push(`${missingCount} ${missingCount === 1 ? "wasn't" : "weren't"} found`);
	return parts.length ? parts.join(' · ') : null;
}

const pounds = (pence: number | null) => (pence === null ? '' : (pence / 100).toFixed(2));

/** Policy to editable string values. Not-found fields start empty, never 0. */
export function policyToForm(p: Policy): PolicyForm {
	const f: PolicyForm = {
		type: p.type,
		provider: p.provider,
		policyNumber: p.policyNumber,
		insuredItem: p.insuredItem,
		premiumPence: pounds(p.premiumPence),
		frequency: p.frequency,
		startDate: p.startDate ?? '',
		renewalDate: p.renewalDate ?? '',
		endDate: p.endDate ?? '',
		excessPence: pounds(p.excessPence)
	};
	for (const k of notFoundFields(p)) f[k] = '';
	return f;
}

const optionalPence = (s: string) => (s.trim() ? parsePence(s) : null);

/** Form values to a PATCH body. Call after amounts validate. */
export function formToUpdate(f: PolicyForm): PolicyUpdate {
	return {
		type: f.type as PolicyType,
		provider: f.provider.trim(),
		policyNumber: f.policyNumber.trim(),
		insuredItem: f.insuredItem.trim(),
		premiumPence: optionalPence(f.premiumPence),
		frequency: f.frequency as Frequency,
		startDate: f.startDate || null,
		renewalDate: f.renewalDate || null,
		endDate: f.endDate || null,
		excessPence: optionalPence(f.excessPence)
	};
}

/** Only the fields whose value differs from `p`. */
export function changedFields(p: Policy, update: PolicyUpdate): PolicyUpdate {
	const out: Record<string, unknown> = {};
	for (const [k, v] of Object.entries(update)) {
		if (p[k as PolicyField] !== v) out[k] = v;
	}
	return out;
}

/** Amount fields that are filled in but don't parse (checked on save and confirm). */
export function amountErrors(form: PolicyForm): FieldErrors {
	const e: FieldErrors = {};
	if (form.premiumPence.trim() && parsePence(form.premiumPence) === null) {
		e.premiumPence = 'Enter an amount like 48.50.';
	}
	if (form.excessPence.trim() && parsePence(form.excessPence) === null) {
		e.excessPence = 'Enter an amount like 250, or leave blank.';
	}
	return e;
}

// Words the parser sometimes grabs instead of an insurer name (mirrors the backend).
const STOP_WORD_PROVIDERS = new Set([
	'your',
	'our',
	'the',
	'this',
	'policy',
	'insurer',
	'insurance',
	'company'
]);

/** Client-side mirror of the server's confirm rules. Empty result means valid. */
export function validateReview(form: PolicyForm): FieldErrors {
	const e: FieldErrors = { ...amountErrors(form) };
	const provider = form.provider.trim();
	if (!provider) e.provider = 'Enter the provider.';
	else if (STOP_WORD_PROVIDERS.has(provider.toLowerCase())) e.provider = "Enter the insurer's name";
	if (!form.startDate) e.startDate = 'Enter the start date.';
	if (!form.premiumPence.trim()) e.premiumPence = 'Enter the premium.';
	if (!form.renewalDate && !form.endDate) {
		e.renewalDate = 'Add a renewal date or an end date';
		e.endDate = e.renewalDate;
	}
	if (form.startDate && form.renewalDate && form.renewalDate < form.startDate) {
		e.renewalDate = 'Renewal must be on or after the start date.';
	}
	if (form.startDate && form.endDate && form.endDate < form.startDate) {
		e.endDate = 'End date must be on or after the start date.';
	}
	return e;
}

export const confirmErrors = (p: Policy): FieldErrors => validateReview(policyToForm(p));
