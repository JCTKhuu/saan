<script lang="ts">
	import type { PolicyType } from '#lib/backend/types.js';
	import { POLICY_TYPE_META } from './policy-types';

	let { type, size = 'md' }: { type: PolicyType; size?: 'sm' | 'md' } = $props();
	const Icon = $derived(POLICY_TYPE_META[type].icon);
</script>

<span class="pi {size}" title={POLICY_TYPE_META[type].label}>
	<Icon aria-hidden="true" />
</span>

<style>
	.pi {
		display: grid;
		place-items: center;
		flex: none;
		border-radius: var(--radius-sm);
		background: var(--primary-soft);
		color: var(--primary);
	}
	.md {
		width: 2.5rem;
		height: 2.5rem;
	}
	.sm {
		width: 2rem;
		height: 2rem;
	}
	.pi :global(svg) {
		width: 55%;
		height: 55%;
	}
</style>
