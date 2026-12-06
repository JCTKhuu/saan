const gbp = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'GBP' });
const gbpWhole = new Intl.NumberFormat('en-GB', {
	style: 'currency',
	currency: 'GBP',
	maximumFractionDigits: 0
});
const date = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
const rel = new Intl.RelativeTimeFormat('en-GB', { numeric: 'auto' });
const DAY = 86_400_000;

/** Integer pence to "£1,234.56"; null (unknown) to "—". `whole` drops pence (rounded). */
export function formatGBP(pence: number | null, { whole = false } = {}): string {
	if (pence === null) return '—';
	return (whole ? gbpWhole : gbp).format(pence / 100);
}

/** Pounds text ("£1,234.5", "12") to integer pence, or null if not a valid amount. */
export function parsePence(text: string): number | null {
	const t = text.replace(/[£,\s]/g, '');
	if (!/^\d+(\.\d{0,2})?$/.test(t)) return null;
	return Math.round(Number(t) * 100);
}

/** Parse YYYY-MM-DD as a local calendar date (avoids UTC off-by-one). */
export function parseISODate(iso: string): Date {
	const [y, m, d] = iso.split('-').map(Number);
	return new Date(y, m - 1, d);
}

/** "6 Dec 2026". */
export const formatDate = (iso: string): string => date.format(parseISODate(iso));

/** Whole calendar days from `now` until `iso`; negative when past. */
export function daysUntil(iso: string, now: Date = new Date()): number {
	const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
	return Math.round((parseISODate(iso).getTime() - today.getTime()) / DAY);
}

/** "today", "tomorrow", "in 23 days", "3 days ago". */
export const formatRelativeDays = (days: number): string => rel.format(days, 'day');

const sizeFmt = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 });

/** Bytes to "820 B", "14.2 KB", "3.1 MB". */
export function formatBytes(bytes: number): string {
	if (bytes < 1024) return `${bytes} B`;
	if (bytes < 1024 ** 2) return `${sizeFmt.format(bytes / 1024)} KB`;
	return `${sizeFmt.format(bytes / 1024 ** 2)} MB`;
}
