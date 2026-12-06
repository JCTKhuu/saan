<script lang="ts" module>
	export type Tone = 'neutral' | 'primary' | 'accent' | 'ok' | 'warning' | 'danger';
</script>

<script lang="ts">
	import type { Snippet } from 'svelte';

	let { tone = 'neutral', children }: { tone?: Tone; children: Snippet } = $props();
</script>

<span class="badge {tone}">{@render children()}</span>

<style>
	.badge {
		display: inline-flex;
		align-items: center;
		gap: 0.3rem;
		padding: 0.1rem 0.55rem;
		border-radius: 999px;
		font-size: var(--fs-xs);
		font-weight: 600;
		line-height: 1.5;
		white-space: nowrap;
		font-variant-numeric: tabular-nums;
	}
	.neutral {
		background: var(--surface-2);
		color: var(--muted);
	}
	.primary {
		background: var(--primary-soft);
		color: var(--primary);
	}
	.accent {
		background: var(--accent-soft);
		color: var(--accent);
	}
	.ok {
		background: var(--ok-soft);
		color: var(--ok);
	}
	.warning {
		background: var(--warning-soft);
		color: var(--warning);
	}
	.danger {
		background: var(--danger-soft);
		color: var(--danger);
	}
</style>
