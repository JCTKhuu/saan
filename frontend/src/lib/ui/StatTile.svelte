<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		label,
		value,
		hint,
		tone = 'plain',
		icon
	}: {
		label: string;
		value: string;
		hint?: string;
		tone?: 'plain' | 'accent';
		icon?: Snippet;
	} = $props();
</script>

<div class="tile {tone}">
	<div class="label">
		{#if icon}<span class="icon">{@render icon()}</span>{/if}
		{label}
	</div>
	<div class="value num">{value}</div>
	{#if hint}<div class="hint">{hint}</div>{/if}
</div>

<style>
	.tile {
		display: grid;
		gap: 0.25rem;
		align-content: start;
		padding: 1.1rem 1.25rem;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		box-shadow: var(--shadow);
	}
	.accent {
		border-color: var(--accent);
		box-shadow: inset 4px 0 0 var(--accent);
	}
	.label {
		display: flex;
		align-items: center;
		gap: 0.4rem;
		font-size: var(--fs-sm);
		font-weight: 600;
		color: var(--muted);
	}
	.icon {
		display: inline-flex;
	}
	.icon :global(svg) {
		width: 1rem;
		height: 1rem;
	}
	.value {
		font-family: var(--font-display);
		font-size: var(--fs-xl);
		font-weight: 560;
		line-height: 1.15;
		font-variant-numeric: lining-nums tabular-nums;
	}
	.hint {
		font-size: var(--fs-sm);
		color: var(--muted);
	}
	.accent .hint {
		color: var(--accent);
		font-weight: 600;
	}
</style>
