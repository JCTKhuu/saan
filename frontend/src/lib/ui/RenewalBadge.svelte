<script lang="ts">
	import type { Policy } from '#lib/backend/types.js';
	import { dueBadge } from '#lib/policies.js';
	import Badge from './Badge.svelte';

	let { policy, now = new Date() }: { policy: Policy; now?: Date } = $props();
	const badge = $derived(dueBadge(policy, now));
</script>

<Badge tone={badge.tone}>{badge.text}</Badge>
