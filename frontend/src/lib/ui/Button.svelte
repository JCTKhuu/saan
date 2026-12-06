<script lang="ts">
	import type { Snippet } from 'svelte';
	import type { HTMLButtonAttributes } from 'svelte/elements';

	type Props = HTMLButtonAttributes & {
		variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
		size?: 'sm' | 'md';
		children: Snippet;
	};
	let { variant = 'primary', size = 'md', type = 'button', children, ...rest }: Props = $props();
</script>

<button class="btn {variant} {size}" {type} {...rest}>{@render children()}</button>

<style>
	.btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		gap: 0.5rem;
		border: 1px solid transparent;
		border-radius: var(--radius-sm);
		font-weight: 600;
		cursor: pointer;
		white-space: nowrap;
		transition:
			background-color var(--t) var(--ease),
			border-color var(--t) var(--ease),
			color var(--t) var(--ease);
	}
	.md {
		min-height: 2.75rem;
		padding: 0.5rem 1.1rem;
	}
	.sm {
		min-height: 2.25rem;
		padding: 0.3rem 0.75rem;
		font-size: var(--fs-sm);
	}
	.primary {
		background: var(--primary);
		color: var(--on-primary);
	}
	.primary:hover:not(:disabled) {
		background: var(--primary-hover);
	}
	.secondary {
		background: var(--surface);
		border-color: var(--border-strong);
		color: var(--ink);
	}
	.secondary:hover:not(:disabled) {
		border-color: var(--muted);
	}
	.ghost {
		background: transparent;
		color: var(--ink);
	}
	.ghost:hover:not(:disabled) {
		background: var(--surface-2);
	}
	.danger {
		background: transparent;
		border-color: var(--border-strong);
		color: var(--danger);
	}
	.danger:hover:not(:disabled) {
		background: var(--danger-soft);
	}
	.btn:disabled {
		cursor: not-allowed;
		opacity: 0.5;
	}
</style>
