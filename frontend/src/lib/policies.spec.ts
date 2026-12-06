import { describe, expect, it } from 'vitest';
import type { Policy } from './backend/types';
import {
	annualPence,
	filterAndSort,
	monthlyPence,
	summarise,
	urgency,
	validateReview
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
		excessPence: '0'
	};

	it('accepts a valid form', () => {
		expect(validateReview(ok)).toEqual({});
	});

	it('flags missing required fields, bad amounts and reversed dates', () => {
		expect(
			Object.keys(validateReview({ ...ok, provider: ' ', startDate: '', renewalDate: '' }))
		).toEqual(['provider', 'startDate', 'renewalDate']);
		expect(validateReview({ ...ok, renewalDate: '2025-12-31' })).toHaveProperty('renewalDate');
		expect(validateReview({ ...ok, renewalDate: ok.startDate })).toEqual({});
		expect(validateReview({ ...ok, excessPence: 'x' })).toHaveProperty('excessPence');
	});
});
