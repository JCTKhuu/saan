/** A highlighted range within one text item (UTF-16 offsets, end exclusive). */
export interface Segment {
	item: number;
	start: number;
	end: number;
}

const isSpace = (c: string) => /\s/.test(c);

/**
 * Finds `snippet` across consecutive text items, ignoring case and all whitespace
 * (PDF text items often split or omit spaces). Returns per-item ranges or null.
 */
export function findSnippet(items: readonly string[], snippet: string | null): Segment[] | null {
	const needle = [...(snippet ?? '')]
		.filter((c) => !isSpace(c))
		.join('')
		.toLowerCase();
	if (!needle) return null;

	let hay = '';
	const origin: { item: number; offset: number }[] = [];
	items.forEach((str, item) => {
		for (let offset = 0; offset < str.length; offset++) {
			if (isSpace(str[offset])) continue;
			const lower = str[offset].toLowerCase();
			hay += lower;
			// Lowercasing can change length; keep one origin entry per output char.
			for (let k = 0; k < lower.length; k++) origin.push({ item, offset });
		}
	});

	const at = hay.indexOf(needle);
	if (at < 0) return null;

	const segments: Segment[] = [];
	for (let i = at; i < at + needle.length; i++) {
		const { item, offset } = origin[i];
		const last = segments.at(-1);
		if (last && last.item === item) last.end = offset + 1;
		else segments.push({ item, start: offset, end: offset + 1 });
	}
	return segments;
}

/** Splits one string around the first match, for plain-text rendering. */
export function splitAround(
	text: string,
	snippet: string | null
): { before: string; match: string; after: string } | null {
	const seg = findSnippet([text], snippet);
	if (!seg) return null;
	const start = seg[0].start;
	const end = seg[seg.length - 1].end;
	return { before: text.slice(0, start), match: text.slice(start, end), after: text.slice(end) };
}
