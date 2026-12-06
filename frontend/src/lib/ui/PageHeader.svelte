<script lang="ts">
	import type { Snippet } from 'svelte';

	let {
		title,
		eyebrow,
		description,
		actions
	}: { title: string; eyebrow?: string; description?: string; actions?: Snippet } = $props();
</script>

<header class="page-header">
	<div class="text">
		{#if eyebrow}<p class="eyebrow">{eyebrow}</p>{/if}
		<h1>{title}</h1>
		{#if description}<p class="desc">{description}</p>{/if}
	</div>
	{#if actions}<div class="actions">{@render actions()}</div>{/if}
</header>

<style>
	.page-header {
		display: flex;
		flex-wrap: wrap;
		align-items: flex-end;
		justify-content: space-between;
		gap: 1rem;
		margin-bottom: 1.75rem;
	}
	.text {
		display: grid;
		gap: 0.35rem;
	}
	.eyebrow {
		font-size: var(--fs-sm);
		font-weight: 600;
		letter-spacing: 0.04em;
		text-transform: uppercase;
		color: var(--primary);
	}
	.desc {
		max-width: 40rem;
		color: var(--muted);
	}
	.actions {
		display: flex;
		gap: 0.5rem;
	}
</style>
