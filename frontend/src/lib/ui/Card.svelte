<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		padding = 'md',
		tone = 'plain',
		children
	}: { padding?: 'none' | 'sm' | 'md'; tone?: 'plain' | 'muted'; children: Snippet } = $props();
</script>

<div class="card pad-{padding} {tone}">{@render children()}</div>

<style>
	.card {
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		box-shadow: var(--shadow);
	}
	.muted {
		background: var(--surface-2);
		box-shadow: none;
	}
	.pad-sm {
		padding: 0.75rem;
	}
	.pad-md {
		padding: 1.25rem;
	}
</style>
