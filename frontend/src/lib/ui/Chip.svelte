<script lang="ts">
	import type { Snippet } from 'svelte';

	// Toggle chip for filters.
	let {
		selected = false,
		onclick,
		children
	}: { selected?: boolean; onclick?: () => void; children: Snippet } = $props();
</script>

<button type="button" class="chip" aria-pressed={selected} {onclick}>{@render children()}</button>

<style>
	.chip {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
		min-height: 2.25rem;
		padding: 0.25rem 0.8rem;
		border: 1px solid var(--border-strong);
		border-radius: 999px;
		background: var(--surface);
		color: var(--ink);
		font-size: var(--fs-sm);
		font-weight: 500;
		cursor: pointer;
		white-space: nowrap;
		transition:
			background-color var(--t) var(--ease),
			border-color var(--t) var(--ease);
	}
	.chip:hover {
		border-color: var(--muted);
	}
	.chip[aria-pressed='true'] {
		background: var(--primary);
		border-color: var(--primary);
		color: var(--on-primary);
	}
	.chip :global(svg) {
		width: 1rem;
		height: 1rem;
	}
</style>
