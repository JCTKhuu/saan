import { describe, expect, it } from 'vitest';
import type { Policy } from './backend/types';
import {
	annualPence,
	filterAndSort,
	monthlyPence,
	summarise,
	urgency,
	validateReview,
	dueBadge,
	missingRequired,
	assumedFields,
	notFoundFields,
	reviewSummary,
	policyToForm,
	formToUpdate,
	changedFields
} from './policies';

const now = new Date(2026, 11, 6);
const make = (o: Partial<Policy> & Pick<Policy, 'id'>): Policy => ({
	type: 'car',
	provider: 'P',
	policyNumber: 'N',
	insuredItem: 'I',
	premiumPence: 1000,
	frequency: 'monthly',
	startDate: '2026-01-01',
	renewalDate: '2027-01-01',
	endDate: null,
	excessPence: 0,
	status: 'active',
	...o
});

describe('premium conversion', () => {
	it('converts between monthly and annual', () => {
		expect(annualPence({ premiumPence: 4850, frequency: 'monthly' })).toBe(58200);
		expect(annualPence({ premiumPence: 31200, frequency: 'annual' })).toBe(31200);
		expect(monthlyPence({ premiumPence: 31200, frequency: 'annual' })).toBe(2600);
		expect(monthlyPence({ premiumPence: 1000, frequency: 'annual' })).toBe(83);
	});
});

describe('urgency', () => {
	it('buckets by days', () => {
		expect([-1, 0, 14, 15, 60, 61].map(urgency)).toEqual([
			'overdue',
			'soon',
			'soon',
			'upcoming',
			'upcoming',
			'later'
		]);
	});
});

describe('summarise', () => {
	const list = [
		make({ id: 'a', renewalDate: '2026-12-15' }),
		make({
			id: 'b',
			type: 'home',
			frequency: 'annual',
			premiumPence: 30000,
			renewalDate: '2027-02-01'
		}),
		make({ id: 'c', status: 'draft', renewalDate: '2026-12-10' }),
		make({ id: 'd', status: 'lapsed', renewalDate: '2026-11-01' }),
		make({ id: 'e', type: 'life', renewalDate: '2027-09-01' })
	];
	const s = summarise(list, now);

	it('counts active spend only', () => {
		expect(s.activeCount).toBe(3);
		expect(s.annualSpendPence).toBe(12000 + 30000 + 12000);
	});

	it('finds the next active renewal and the 90-day window', () => {
		expect(s.next?.policy.id).toBe('a');
		expect(s.next?.days).toBe(9);
		expect(s.upcoming.map((x) => x.policy.id)).toEqual(['c', 'a', 'b']);
	});

	it('groups spend by type, largest first, and lists drafts', () => {
		expect(s.spendByType).toEqual([
			{ type: 'home', pence: 30000 },
			{ type: 'car', pence: 12000 },
			{ type: 'life', pence: 12000 }
		]);
		expect(s.drafts.map((p) => p.id)).toEqual(['c']);
	});
});

describe('filterAndSort', () => {
	const list = [
		make({ id: 'x', renewalDate: '2027-03-01', premiumPence: 500 }),
		make({ id: 'y', type: 'pet', renewalDate: '2027-01-01', premiumPence: 900 }),
		make({ id: 'z', renewalDate: '2027-02-01', premiumPence: 2000 }),
		make({ id: 'l', status: 'lapsed', renewalDate: '2026-01-01', premiumPence: 9000 })
	];

	it('filters by type, sorts by renewal or cost, lapsed last', () => {
		expect(filterAndSort(list, 'all', 'renewal').map((p) => p.id)).toEqual(['y', 'z', 'x', 'l']);
		expect(filterAndSort(list, 'all', 'cost').map((p) => p.id)).toEqual(['z', 'y', 'x', 'l']);
		expect(filterAndSort(list, 'car', 'renewal').map((p) => p.id)).toEqual(['z', 'x', 'l']);
	});
});

describe('validateReview', () => {
	const ok = {
		type: 'car',
		provider: 'P',
		policyNumber: '',
		insuredItem: '',
		premiumPence: '48.50',
		frequency: 'monthly',
		startDate: '2026-01-01',
		renewalDate: '2027-01-01',
		endDate: '',
		excessPence: '0'
	};

	it('accepts a valid form', () => {
		expect(validateReview(ok)).toEqual({});
	});

	it('flags missing required fields, bad amounts and reversed dates', () => {
		expect(
			Object.keys(validateReview({ ...ok, provider: ' ', startDate: '', renewalDate: '' }))
		).toEqual(['provider', 'startDate', 'renewalDate', 'endDate']);
		expect(validateReview({ ...ok, renewalDate: '2025-12-31' })).toHaveProperty('renewalDate');
		expect(validateReview({ ...ok, renewalDate: ok.startDate })).toEqual({});
		// An end date satisfies the renewal requirement; premium is required.
		expect(validateReview({ ...ok, renewalDate: '', endDate: '2050-01-01' })).toEqual({});
		expect(validateReview({ ...ok, endDate: '2025-01-01' })).toHaveProperty('endDate');
		expect(validateReview({ ...ok, premiumPence: '' })).toHaveProperty('premiumPence');
		expect(validateReview({ ...ok, renewalDate: '', endDate: '' })).toMatchObject({
			renewalDate: 'Add a renewal date or an end date',
			endDate: 'Add a renewal date or an end date'
		});
	});

	it.each(['your', 'Our', 'THE', 'this', 'Policy', 'insurer', 'Insurance', ' company '])(
		'rejects stop-word provider %j',
		(provider) => {
			expect(validateReview({ ...ok, provider }).provider).toBe("Enter the insurer's name");
		}
	);

	it('accepts a real insurer name', () => {
		expect(validateReview({ ...ok, provider: 'Your Insurance Co' })).toEqual({});
		expect(validateReview({ ...ok, excessPence: 'x' })).toHaveProperty('excessPence');
	});
});

describe('nullable dates', () => {
	it('excludes null renewals from upcoming and sorts them last', () => {
		const list = [
			make({ id: 'n', renewalDate: null, startDate: null }),
			make({ id: 'a', renewalDate: '2026-12-20' })
		];
		const s = summarise(list, now);
		expect(s.upcoming.map((x) => x.policy.id)).toEqual(['a']);
		expect(s.next?.policy.id).toBe('a');
		expect(filterAndSort(list, 'all', 'renewal').map((p) => p.id)).toEqual(['a', 'n']);
	});
});

describe('form conversion', () => {
	it('round-trips through the form and diffs changes', () => {
		const p = make({ id: 'x', premiumPence: 4850, excessPence: null, renewalDate: null });
		const f = policyToForm(p);
		expect(f).toMatchObject({ premiumPence: '48.50', excessPence: '', renewalDate: '' });
		const u = formToUpdate({ ...f, provider: ' New ', excessPence: '250' });
		expect(u).toMatchObject({ provider: 'New', excessPence: 25000, renewalDate: null });
		expect(changedFields(p, u)).toEqual({ provider: 'New', excessPence: 25000 });
	});
});

describe('null premiums', () => {
	it('shows unknown premiums as null and skips them in spend', () => {
		const p = make({ id: 'n', premiumPence: null });
		expect(annualPence(p)).toBeNull();
		expect(monthlyPence(p)).toBeNull();
		const s = summarise([p, make({ id: 'a', premiumPence: 1000 })], now);
		expect(s.annualSpendPence).toBe(12000);
		expect(s.noPremiumCount).toBe(1);
		expect(summarise([make({ id: 'a' })], now).noPremiumCount).toBe(0);
		expect(s.spendByType).toEqual([{ type: 'car', pence: 12000 }]);
		expect(filterAndSort([p, make({ id: 'a' })], 'all', 'cost').map((x) => x.id)).toEqual([
			'a',
			'n'
		]);
		expect(policyToForm(p).premiumPence).toBe('');
		expect(formToUpdate(policyToForm(p)).premiumPence).toBeNull();
	});
});

describe('missing fields', () => {
	const parsed = (o: Partial<Policy>) =>
		make({
			id: 'd',
			status: 'draft',
			documentId: 'doc',
			provider: 'Harbour Mutual',
			premiumPence: null,
			insuredItem: '',
			excessPence: null,
			renewalDate: '2058-06-01',
			confidence: { provider: 0.9, startDate: 0.9, renewalDate: 0.5, frequency: 0.8 },
			...o
		});

	it('lists unfound fields but only counts required ones', () => {
		const p = parsed({});
		// policyNumber has a real value, so it isn't "not found" even without confidence.
		expect(notFoundFields(p)).toEqual(['insuredItem', 'premiumPence', 'endDate', 'excessPence']);
		expect(missingRequired(p)).toEqual(['premiumPence']);
		expect(policyToForm(p)).toMatchObject({ premiumPence: '', excessPence: '' });
	});

	it('blanks a 0 placeholder but keeps values filled in later', () => {
		expect(policyToForm(parsed({ premiumPence: 0 })).premiumPence).toBe('');
		expect(missingRequired(parsed({ premiumPence: 3000 }))).toEqual([]);
	});

	it('counts a missing renewal only when there is no end date either', () => {
		const noDates = parsed({ renewalDate: null, confidence: { provider: 0.9, startDate: 0.9 } });
		expect(missingRequired(noDates)).toEqual(['premiumPence', 'renewalDate']);
		expect(missingRequired({ ...noDates, endDate: '2050-01-01' })).toEqual(['premiumPence']);
	});

	it('flags type/frequency without confidence as assumed, keeping the value', () => {
		const p = parsed({ frequency: 'annual' }); // confidence has frequency but no type
		expect(assumedFields(p)).toEqual(['type']);
		expect(policyToForm(p).type).toBe('car');
		expect(assumedFields(parsed({ confidence: {} }))).toEqual(['type', 'frequency']);
		expect(assumedFields(parsed({ status: 'active', confidence: {} }))).toEqual([]);
		expect(notFoundFields(parsed({ confidence: {} }))).not.toContain('frequency');
	});

	it('ignores confirmed policies and manual entries', () => {
		expect(notFoundFields(parsed({ status: 'active' }))).toEqual([]);
		expect(notFoundFields(parsed({ documentId: null }))).toEqual([]);
	});

	it('summarises low and missing counts', () => {
		expect(reviewSummary(2, 1)).toBe("2 fields need a closer look · 1 wasn't found");
		expect(reviewSummary(1, 0)).toBe('1 field needs a closer look');
		expect(reviewSummary(0, 3)).toBe("3 weren't found");
		expect(reviewSummary(0, 0)).toBeNull();
	});
});

describe('end dates', () => {
	const term = (endDate: string) => make({ id: 't', type: 'life', renewalDate: null, endDate });

	it('shows a neutral "Ends" badge, renewal badge otherwise', () => {
		expect(dueBadge(term('2050-06-01'), now)).toEqual({ text: 'Ends 1 Jun 2050', tone: 'neutral' });
		expect(dueBadge(term('2026-01-01'), now)).toEqual({
			text: 'Ended 1 Jan 2026',
			tone: 'neutral'
		});
		expect(dueBadge(make({ id: 'r', renewalDate: '2026-12-10' }), now)).toEqual({
			text: 'Renews in 4 days',
			tone: 'accent'
		});
		expect(dueBadge(make({ id: 'x', renewalDate: null }), now).text).toBe('No renewal date');
	});

	it('keeps far end dates out of upcoming and next renewal', () => {
		const s = summarise([term('2050-06-01'), make({ id: 'r', renewalDate: '2027-06-01' })], now);
		expect(s.upcoming.map((x) => x.policy.id)).toEqual([]);
		expect(s.next?.policy.id).toBe('r');
		const soon = summarise([term('2027-02-01')], now);
		expect(soon.upcoming).toEqual([expect.objectContaining({ kind: 'end', days: 57 })]);
		expect(soon.next).toBeNull();
	});
});
