<script lang="ts">
	import { daysUntil, formatRelativeDays } from '#lib/format.js';
	import { urgency } from '#lib/policies.js';
	import Badge, { type Tone } from './Badge.svelte';

	let { date, now = new Date() }: { date: string; now?: Date } = $props();

	const TONES: Record<ReturnType<typeof urgency>, Tone> = {
		overdue: 'danger',
		soon: 'accent',
		upcoming: 'warning',
		later: 'neutral'
	};
	const days = $derived(daysUntil(date, now));
	const text = $derived(
		days < 0 ? `Expired ${formatRelativeDays(days)}` : `Renews ${formatRelativeDays(days)}`
	);
</script>

<Badge tone={TONES[urgency(days)]}>{text}</Badge>
