<script lang="ts">
	import { resolve } from '$app/paths';
	import CloudUpload from '@lucide/svelte/icons/cloud-upload';
	import EmptyState from './EmptyState.svelte';
</script>

<EmptyState title="Upload your first policy">
	{#snippet icon()}<CloudUpload aria-hidden="true" />{/snippet}
	Add a policy schedule PDF and Saan will read the provider, premium and renewal date for you to check.
	{#snippet actions()}
		<a class="cta" href={resolve('/upload')}>Upload a document</a>
	{/snippet}
</EmptyState>

<style>
	.cta {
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
	.cta:hover {
		background: var(--primary-hover);
	}
</style>
