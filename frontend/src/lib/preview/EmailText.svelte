<script lang="ts">
	import { getBackend } from '#lib/backend/config.js';
	import { splitAround } from './snippet.js';
	import type { Highlight } from './types.js';

	let { documentId, highlight = null }: { documentId: string; highlight?: Highlight | null } =
		$props();

	let text = $state<string | null>(null);
	let error = $state('');
	let markEl = $state<HTMLElement>();

	$effect(() => {
		const id = documentId;
		let cancelled = false;
		text = null;
		error = '';
		getBackend()
			.getDocumentText(id)
			.then((t) => {
				if (!cancelled) text = t;
			})
			.catch((e: unknown) => {
				if (!cancelled) error = e instanceof Error ? e.message : 'Could not load the email text.';
			});
		return () => {
			cancelled = true;
		};
	});

	const parts = $derived(text === null ? null : splitAround(text, highlight?.snippet ?? null));

	$effect(() => {
		if (markEl && highlight) markEl.scrollIntoView({ block: 'center' });
	});
</script>

<div class="email" role="region" aria-label="Email text">
	{#if error}
		<p class="state err" role="alert">Couldn't show the email text. {error}</p>
	{:else if text === null}
		<p class="state" role="status" aria-busy="true">Loading email text…</p>
	{:else if parts}
		<pre>{parts.before}<mark class="hl" bind:this={markEl}>{parts.match}</mark>{parts.after}</pre>
	{:else}
		<pre>{text}</pre>
	{/if}
</div>

<style>
	.email {
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius-sm);
	}
	pre {
		margin: 0;
		padding: 1rem;
		max-height: 34rem;
		overflow: auto;
		white-space: pre-wrap;
		overflow-wrap: anywhere;
		font: inherit;
		font-size: var(--fs-sm);
	}
	mark.hl {
		color: inherit;
		background: rgb(255 200 0 / 0.45);
		outline: 2px solid var(--primary);
		outline-offset: 1px;
		border-radius: 2px;
	}
	.state {
		padding: 2rem 1rem;
		text-align: center;
		color: var(--muted);
	}
	.err {
		color: var(--danger);
	}
</style>
