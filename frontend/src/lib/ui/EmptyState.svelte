<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		title,
		icon,
		children,
		actions
	}: { title: string; icon?: Snippet; children?: Snippet; actions?: Snippet } = $props();
</script>

<div class="empty">
	{#if icon}<div class="icon">{@render icon()}</div>{/if}
	<h2>{title}</h2>
	{#if children}<div class="body">{@render children()}</div>{/if}
	{#if actions}<div class="actions">{@render actions()}</div>{/if}
</div>

<style>
	.empty {
		display: grid;
		justify-items: center;
		gap: 0.6rem;
		padding: 2.5rem 1.5rem;
		text-align: center;
		border: 1px dashed var(--border-strong);
		border-radius: var(--radius);
		background: var(--surface);
	}
	.icon {
		display: grid;
		place-items: center;
		width: 3rem;
		height: 3rem;
		border-radius: 50%;
		background: var(--primary-soft);
		color: var(--primary);
	}
	.icon :global(svg) {
		width: 1.5rem;
		height: 1.5rem;
	}
	h2 {
		font-family: var(--font-display);
		font-size: var(--fs-lg);
		font-weight: 560;
	}
	.body {
		max-width: 32rem;
		color: var(--muted);
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: 0.5rem;
		justify-content: center;
		margin-top: 0.5rem;
	}
</style>
