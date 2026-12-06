import { describe, expect, it } from 'vitest';
import {
	daysUntil,
	formatBytes,
	formatDate,
	formatGBP,
	formatRelativeDays,
	parsePence
} from './format';

describe('money', () => {
	it('formats integer pence as GBP', () => {
		expect(formatGBP(4850)).toBe('£48.50');
		expect(formatGBP(123456789)).toBe('£1,234,567.89');
		expect(formatGBP(0)).toBe('£0.00');
		expect(formatGBP(58199, { whole: true })).toBe('£582');
	});

	it('parses pounds text to pence', () => {
		expect(parsePence('48.50')).toBe(4850);
		expect(parsePence('£1,234.5')).toBe(123450);
		expect(parsePence(' 12 ')).toBe(1200);
		expect(parsePence('0.1')).toBe(10);
		expect(parsePence('abc')).toBeNull();
		expect(parsePence('1.234')).toBeNull();
		expect(parsePence('-5')).toBeNull();
	});
});

describe('dates', () => {
	const now = new Date(2026, 11, 6, 23, 30);

	it('formats ISO dates in en-GB without timezone drift', () => {
		expect(formatDate('2026-12-15')).toBe('15 Dec 2026');
		expect(formatDate('2027-01-01')).toBe('1 Jan 2027');
	});

	it('counts whole calendar days', () => {
		expect(daysUntil('2026-12-06', now)).toBe(0);
		expect(daysUntil('2026-12-29', now)).toBe(23);
		expect(daysUntil('2026-12-01', now)).toBe(-5);
		expect(daysUntil('2027-12-06', now)).toBe(365);
	});

	it('describes relative days', () => {
		expect(formatRelativeDays(0)).toBe('today');
		expect(formatRelativeDays(1)).toBe('tomorrow');
		expect(formatRelativeDays(23)).toBe('in 23 days');
		expect(formatRelativeDays(-3)).toBe('3 days ago');
	});
});

describe('formatBytes', () => {
	it('picks a sensible unit', () => {
		expect(formatBytes(820)).toBe('820 B');
		expect(formatBytes(14540)).toBe('14.2 KB');
		expect(formatBytes(3_250_000)).toBe('3.1 MB');
	});
});
