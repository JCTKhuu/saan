<script lang="ts">
	import { resolve } from '$app/paths';
	import Wallet from '@lucide/svelte/icons/wallet';
	import ShieldCheck from '@lucide/svelte/icons/shield-check';
	import CalendarClock from '@lucide/svelte/icons/calendar-clock';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { getBackend } from '#lib/backend/config.js';
	import { formatDate, formatGBP, formatRelativeDays } from '#lib/format.js';
	import { annualPence, summarise, urgency } from '#lib/policies.js';
	import BackendError from '#lib/ui/BackendError.svelte';
	import Card from '#lib/ui/Card.svelte';
	import EmptyState from '#lib/ui/EmptyState.svelte';
	import NoPolicies from '#lib/ui/NoPolicies.svelte';
	import PageHeader from '#lib/ui/PageHeader.svelte';
	import PolicyIcon from '#lib/ui/PolicyIcon.svelte';
	import RenewalBadge from '#lib/ui/RenewalBadge.svelte';
	import StatTile from '#lib/ui/StatTile.svelte';
	import { POLICY_TYPE_META } from '#lib/ui/policy-types.js';

	const now = new Date();
	const hour = now.getHours();
	const greeting = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
	const policies = getBackend().listPolicies();
	const today = new Intl.DateTimeFormat('en-GB', {
		weekday: 'long',
		day: 'numeric',
		month: 'long'
	}).format(now);
</script>

<svelte:head><title>Dashboard · Saan</title></svelte:head>

<PageHeader eyebrow={today} title={greeting} description="Here's where your cover stands." />

{#await policies}
	<p class="muted" aria-busy="true">Loading your policies…</p>
{:then list}
	{#if !list.length}
		<NoPolicies />
	{:else}
		{@const s = summarise(list, now)}
		{@const maxSpend = Math.max(1, ...s.spendByType.map((x) => x.pence))}

		<div class="stats-wrap">
			<section class="stats" aria-label="Summary">
				<StatTile
					label="Annual spend"
					value={formatGBP(s.annualSpendPence, { whole: true })}
					hint={s.noPremiumCount
						? `Excludes ${s.noPremiumCount} without a premium`
						: `${formatGBP(Math.round(s.annualSpendPence / 12), { whole: true })} a month on average`}
				>
					{#snippet icon()}<Wallet aria-hidden="true" />{/snippet}
				</StatTile>
				<StatTile
					label="Active policies"
					value={String(s.activeCount)}
					hint={s.drafts.length ? `${s.drafts.length} awaiting review` : 'All reviewed'}
				>
					{#snippet icon()}<ShieldCheck aria-hidden="true" />{/snippet}
				</StatTile>
				{#if s.next}
					<StatTile
						label="Next renewal"
						value={formatRelativeDays(s.next.days)}
						hint="{s.next.policy.provider} · {formatDate(s.next.policy.renewalDate ?? '')}"
						tone={urgency(s.next.days) === 'soon' ? 'accent' : 'plain'}
					>
						{#snippet icon()}<CalendarClock aria-hidden="true" />{/snippet}
					</StatTile>
				{:else}
					<StatTile label="Next renewal" value="None" hint="No active policies">
						{#snippet icon()}<CalendarClock aria-hidden="true" />{/snippet}
					</StatTile>
				{/if}
			</section>
		</div>

		{#each s.drafts as d (d.id)}
			<a class="callout" href={resolve('/review/[id]', { id: d.id })}>
				<TriangleAlert aria-hidden="true" />
				<span>
					<strong>Needs review:</strong>
					{POLICY_TYPE_META[d.type].label.toLowerCase()} policy from {d.provider ||
						'an unknown provider'}. Some details were read with low confidence.
				</span>
				<ChevronRight aria-hidden="true" />
			</a>
		{/each}

		<div class="grid">
			<section aria-labelledby="renewals-h">
				<div class="section-head">
					<h2 id="renewals-h">Upcoming renewals</h2>
					<span class="muted small">Next 90 days</span>
				</div>
				{#if s.upcoming.length}
					<Card padding="none">
						<ul class="renewals">
							{#each s.upcoming as { policy: p, days, kind } (p.id)}
								<li class={kind === 'renewal' ? urgency(days) : 'later'}>
									<a href={resolve('/review/[id]', { id: p.id })}>
										<PolicyIcon type={p.type} size="sm" />
										<span class="who">
											<span class="provider">{p.provider || 'Unknown provider'}</span>
											<span class="item muted">{p.insuredItem}</span>
										</span>
										<span class="when">
											<RenewalBadge policy={p} {now} />
											<span class="muted small num">{formatGBP(annualPence(p))}/yr</span>
										</span>
									</a>
								</li>
							{/each}
						</ul>
					</Card>
				{:else}
					<EmptyState title="Nothing due soon">
						No renewals in the next 90 days. Enjoy the quiet.
					</EmptyState>
				{/if}
			</section>

			<section aria-labelledby="spend-h">
				<div class="section-head">
					<h2 id="spend-h">Spend by type</h2>
					<span class="muted small">Per year</span>
				</div>
				<Card>
					{#if s.spendByType.length}
						<ul class="bars">
							{#each s.spendByType as { type, pence } (type)}
								<li>
									<span class="bar-label">{POLICY_TYPE_META[type].label}</span>
									<span class="bar-track" aria-hidden="true">
										<span class="bar-fill" style:width="{(pence / maxSpend) * 100}%"></span>
									</span>
									<span class="bar-value num">{formatGBP(pence, { whole: true })}</span>
								</li>
							{/each}
						</ul>
					{:else}
						<p class="muted">No active policies yet.</p>
					{/if}
				</Card>
			</section>
		</div>
	{/if}
{:catch error}
	<BackendError {error} />
{/await}

<style>
	/* 1 column, then 2 with the third tile spanning, then 3 in a row: never an orphan gap. */
	.stats-wrap {
		container-type: inline-size;
		margin-bottom: 1.25rem;
	}
	.stats {
		display: grid;
		gap: 1rem;
	}
	@container (min-width: 26rem) {
		.stats {
			grid-template-columns: 1fr 1fr;
		}
		.stats > :global(:nth-child(3)) {
			grid-column: 1 / -1;
		}
	}
	@container (min-width: 44rem) {
		.stats {
			grid-template-columns: repeat(3, 1fr);
		}
		.stats > :global(:nth-child(3)) {
			grid-column: auto;
		}
	}

	.callout {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		margin-bottom: 1.25rem;
		padding: 0.9rem 1.1rem;
		border: 1px solid var(--warning-line);
		border-radius: var(--radius);
		background: var(--warning-soft);
		color: var(--ink);
		text-decoration: none;
		transition: box-shadow var(--t) var(--ease);
	}
	.callout:hover {
		box-shadow: var(--shadow-lift);
	}
	.callout :global(svg) {
		flex: none;
		width: 1.25rem;
		height: 1.25rem;
		color: var(--warning);
	}
	.callout span {
		flex: 1;
	}

	.grid {
		display: grid;
		grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);
		gap: 1.5rem;
		align-items: start;
	}
	@media (max-width: 1023px) {
		.grid {
			grid-template-columns: minmax(0, 1fr);
		}
	}
	.section-head {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		margin-bottom: 0.75rem;
	}
	.small {
		font-size: var(--fs-sm);
	}

	.renewals {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.renewals li + li {
		border-top: 1px solid var(--border);
	}
	.renewals a {
		display: flex;
		align-items: center;
		gap: 0.85rem;
		padding: 0.85rem 1rem;
		color: inherit;
		text-decoration: none;
		border-radius: var(--radius-sm);
		transition: background-color var(--t) var(--ease);
	}
	.renewals a:hover {
		background: var(--surface-2);
	}
	.renewals li.soon a {
		box-shadow: inset 3px 0 0 var(--accent);
	}
	.renewals li.upcoming a {
		box-shadow: inset 3px 0 0 var(--warning-line);
	}
	.who {
		display: grid;
		flex: 1;
		min-width: 0;
	}
	.provider {
		font-weight: 600;
	}
	.item {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-size: var(--fs-sm);
	}
	.when {
		display: grid;
		justify-items: end;
		gap: 0.15rem;
	}

	.bars {
		display: grid;
		gap: 0.85rem;
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.bars li {
		display: grid;
		grid-template-columns: 5.5rem 1fr auto;
		align-items: center;
		gap: 0.75rem;
		font-size: var(--fs-sm);
	}
	.bar-label {
		font-weight: 600;
	}
	.bar-track {
		height: 0.625rem;
		border-radius: 999px;
		background: var(--surface-2);
		overflow: hidden;
	}
	.bar-fill {
		display: block;
		height: 100%;
		min-width: 0.625rem;
		border-radius: inherit;
		background: var(--primary);
	}
	.bar-value {
		min-width: 4rem;
		text-align: right;
	}
</style>
