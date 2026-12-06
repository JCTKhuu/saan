<script lang="ts">
	import { resolve } from '$app/paths';
	import ServerOff from '@lucide/svelte/icons/server-off';
	import { ApiUnreachableError, NotImplementedError } from '#lib/backend/types.js';
	import EmptyState from './EmptyState.svelte';

	let { error }: { error: unknown } = $props();
	const pending = $derived(error instanceof NotImplementedError);
	const offline = $derived(error instanceof ApiUnreachableError);
</script>

<EmptyState
	title={pending
		? 'Not available on this backend yet'
		: offline
			? "Can't reach your Saan server"
			: 'Could not load your policies'}
>
	{#snippet icon()}<ServerOff aria-hidden="true" />{/snippet}
	{#if pending}
		This mode isn't available yet. Switch to Remote or Demo in Settings.
	{:else if offline}
		Check that the server is running and the URL in Settings is right, or try Demo mode to look
		around with sample data.
	{:else}
		{error instanceof Error ? error.message : 'Something went wrong.'} Check the server URL in Settings.
	{/if}
	{#snippet actions()}
		<a class="link-btn" href={resolve('/settings')}>Open settings</a>
	{/snippet}
</EmptyState>

<style>
	.link-btn {
		display: inline-flex;
		align-items: center;
		min-height: 2.75rem;
		padding: 0.5rem 1.1rem;
		border-radius: var(--radius-sm);
		background: var(--primary);
		color: var(--on-primary);
		font-weight: 600;
		text-decoration: none;
	}
	.link-btn:hover {
		background: var(--primary-hover);
	}
</style>
