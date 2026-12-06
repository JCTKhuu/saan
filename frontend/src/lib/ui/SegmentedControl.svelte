<script lang="ts" module>
	export interface Option<V> {
		value: V;
		label: string;
		disabled?: boolean;
		hint?: string;
		badge?: string;
	}
</script>

<script lang="ts" generics="T extends string">
	import Badge from './Badge.svelte';
	// Radio group styled as a segmented control; arrow keys work natively.
	let {
		options,
		value = $bindable(),
		label,
		name
	}: { options: Option<T>[]; value: T; label: string; name: string } = $props();
</script>

<div class="seg" role="radiogroup" aria-label={label}>
	{#each options as opt (opt.value)}
		<label class:disabled={opt.disabled} title={opt.hint}>
			<input
				type="radio"
				class="visually-hidden"
				{name}
				value={opt.value}
				disabled={opt.disabled}
				bind:group={value}
			/>
			<span class="opt">
				{opt.label}{#if opt.badge}<Badge>{opt.badge}</Badge>{/if}
			</span>
		</label>
	{/each}
</div>

<style>
	.seg {
		display: inline-flex;
		max-width: 100%;
		gap: 0.25rem;
		padding: 0.25rem;
		background: var(--surface-2);
		border: 1px solid var(--border);
		border-radius: calc(var(--radius-sm) + 0.25rem);
	}
	label {
		position: relative;
		cursor: pointer;
	}
	.opt {
		display: flex;
		align-items: center;
		gap: 0.35rem;
		white-space: nowrap;
		padding: 0.4rem 0.75rem;
		border-radius: var(--radius-sm);
		font-size: var(--fs-sm);
		font-weight: 600;
		color: var(--muted);
		transition:
			background-color var(--t) var(--ease),
			color var(--t) var(--ease);
	}
	label:hover .opt {
		color: var(--ink);
	}
	input:checked + .opt {
		background: var(--surface);
		color: var(--primary);
		box-shadow: var(--shadow);
	}
	input:focus-visible + .opt {
		box-shadow: var(--focus);
	}
	.disabled {
		cursor: not-allowed;
	}
	.disabled .opt,
	.disabled:hover .opt {
		color: var(--muted);
		opacity: 0.6;
	}
</style>
