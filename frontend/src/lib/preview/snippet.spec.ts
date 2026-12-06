import { describe, expect, it } from 'vitest';
import { findSnippet, splitAround } from './snippet';

describe('findSnippet', () => {
	it('matches within one item, ignoring case', () => {
		expect(findSnippet(['Policy number: PG-77-3301'], 'policy NUMBER')).toEqual([
			{ item: 0, start: 0, end: 13 }
		]);
	});

	it('ignores whitespace differences', () => {
		expect(findSnippet(['Excess:   50.00'], 'Excess: 50.00')).toEqual([
			{ item: 0, start: 0, end: 15 }
		]);
		expect(findSnippet(['Excess:', '50.00'], 'Excess:\n  50.00')).toHaveLength(2);
	});

	it('matches across items, including mid-word splits', () => {
		expect(findSnippet(['Total ', 'Pocket', 'guard Ltd', 'x'], 'Pocketguard')).toEqual([
			{ item: 1, start: 0, end: 6 },
			{ item: 2, start: 0, end: 5 }
		]);
	});

	it('returns null when nothing matches or the snippet is empty', () => {
		expect(findSnippet(['abc'], 'xyz')).toBeNull();
		expect(findSnippet(['abc'], '  ')).toBeNull();
		expect(findSnippet(['abc'], null)).toBeNull();
		expect(findSnippet([], 'abc')).toBeNull();
	});
});

describe('splitAround', () => {
	it('splits text around the match', () => {
		expect(splitAround('Hello Big  World', 'big world')).toEqual({
			before: 'Hello ',
			match: 'Big  World',
			after: ''
		});
		expect(splitAround('Hello', 'zzz')).toBeNull();
	});
});
