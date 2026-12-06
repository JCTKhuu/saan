<script lang="ts">
	import { resolve } from '$app/paths';
	import Inbox from '@lucide/svelte/icons/inbox';
	import { getBackend } from '#lib/backend/config.js';
	import type { PolicyType } from '#lib/backend/types.js';
	import { formatDate, formatGBP } from '#lib/format.js';
	import { annualPence, filterAndSort, monthlyPence, type SortKey } from '#lib/policies.js';
	import Badge from '#lib/ui/Badge.svelte';
	import BackendError from '#lib/ui/BackendError.svelte';
	import Chip from '#lib/ui/Chip.svelte';
	import NoPolicies from '#lib/ui/NoPolicies.svelte';
	import EmptyState from '#lib/ui/EmptyState.svelte';
	import PageHeader from '#lib/ui/PageHeader.svelte';
	import PolicyIcon from '#lib/ui/PolicyIcon.svelte';
	import RenewalBadge from '#lib/ui/RenewalBadge.svelte';
	import SegmentedControl from '#lib/ui/SegmentedControl.svelte';
	import { POLICY_TYPE_META } from '#lib/ui/policy-types.js';

	const now = new Date();
	const policies = getBackend().listPolicies();
	let filter = $state<PolicyType | 'all'>('all');
	let sort = $state<SortKey>('renewal');

	const sortOptions = [
		{ value: 'renewal' as const, label: 'Renewal date' },
		{ value: 'cost' as const, label: 'Cost' }
	];
</script>

<svelte:head><title>Policies · Saan</title></svelte:head>

<PageHeader title="Policies" description="Everything you're covered for, in one place." />

{#await policies}
	<p class="muted" aria-busy="true">Loading your policies…</p>
{:then list}
	{#if !list.length}
		<NoPolicies />
	{:else}
		{@const types = [...new Set(list.map((p) => p.type))]}
		{@const shown = filterAndSort(list, filter, sort)}

		<div class="toolbar">
			<div class="chips" role="group" aria-label="Filter by type">
				<Chip selected={filter === 'all'} onclick={() => (filter = 'all')}>All</Chip>
				{#each types as t (t)}
					{@const Icon = POLICY_TYPE_META[t].icon}
					<Chip selected={filter === t} onclick={() => (filter = t)}>
						<Icon aria-hidden="true" />{POLICY_TYPE_META[t].label}
					</Chip>
				{/each}
			</div>
			<SegmentedControl label="Sort by" name="sort" options={sortOptions} bind:value={sort} />
		</div>

		{#if shown.length}
			<ul class="grid">
				{#each shown as p (p.id)}
					<li>
						<a
							class="policy"
							class:lapsed={p.status === 'lapsed'}
							href={resolve('/review/[id]', { id: p.id })}
						>
							<div class="top">
								<PolicyIcon type={p.type} />
								<div class="who">
									<span class="provider">{p.provider || 'Unknown provider'}</span>
									<span class="type muted">{POLICY_TYPE_META[p.type].label}</span>
								</div>
								{#if p.status === 'draft'}
									<Badge tone="warning">Draft</Badge>
								{:else if p.status === 'lapsed'}
									<Badge tone="danger">Lapsed</Badge>
								{/if}
							</div>
							<p class="item">{p.insuredItem}</p>
							<div class="cost">
								<span>
									<strong class="num">{formatGBP(monthlyPence(p))}</strong>
									<span class="muted">/mo</span>
								</span>
								<span class="muted num">{formatGBP(annualPence(p))} /yr</span>
							</div>
							<div class="foot">
								<RenewalBadge policy={p} {now} />
								{#if p.renewalDate ?? p.endDate}<span class="muted small">
										{formatDate(p.renewalDate ?? p.endDate ?? '')}
									</span>{/if}
							</div>
						</a>
					</li>
				{/each}
			</ul>
		{:else}
			<EmptyState title="No policies here">
				{#snippet icon()}<Inbox aria-hidden="true" />{/snippet}
				Nothing matches this filter.
			</EmptyState>
		{/if}
	{/if}
{:catch error}
	<BackendError {error} />
{/await}

<style>
	.toolbar {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 1rem;
		margin-bottom: 1.5rem;
	}
	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: 0.5rem;
	}
	.grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(17rem, 1fr));
		gap: 1rem;
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.policy {
		display: grid;
		gap: 0.85rem;
		height: 100%;
		padding: 1.1rem 1.2rem;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius);
		box-shadow: var(--shadow);
		color: inherit;
		text-decoration: none;
		transition:
			box-shadow var(--t) var(--ease),
			border-color var(--t) var(--ease),
			transform var(--t) var(--ease);
	}
	.policy:hover {
		border-color: var(--border-strong);
		box-shadow: var(--shadow-lift);
		transform: translateY(-1px);
	}
	.lapsed {
		background: var(--surface-2);
	}
	.top {
		display: flex;
		align-items: center;
		gap: 0.75rem;
	}
	.who {
		display: grid;
		flex: 1;
		min-width: 0;
	}
	.provider {
		font-weight: 600;
	}
	.type,
	.small {
		font-size: var(--fs-sm);
	}
	.item {
		font-family: var(--font-display);
		font-size: var(--fs-md);
	}
	.cost {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: 0.5rem;
		padding-top: 0.75rem;
		border-top: 1px solid var(--border);
	}
	.cost strong {
		font-size: var(--fs-lg);
	}
	.foot {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.5rem;
	}
</style>
