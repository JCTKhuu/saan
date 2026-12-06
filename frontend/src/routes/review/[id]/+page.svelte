<script lang="ts">
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import FileText from '@lucide/svelte/icons/file-text';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import SearchX from '@lucide/svelte/icons/search-x';
	import { getBackend } from '#lib/backend/config.js';
	import { POLICY_TYPES, type Policy, type PolicyField } from '#lib/backend/types.js';
	import { formatGBP } from '#lib/format.js';
	import { validateReview, type FieldErrors } from '#lib/policies.js';
	import Badge from '#lib/ui/Badge.svelte';
	import BackendError from '#lib/ui/BackendError.svelte';
	import Button from '#lib/ui/Button.svelte';
	import Card from '#lib/ui/Card.svelte';
	import EmptyState from '#lib/ui/EmptyState.svelte';
	import PageHeader from '#lib/ui/PageHeader.svelte';
	import PolicyIcon from '#lib/ui/PolicyIcon.svelte';
	import { POLICY_TYPE_META } from '#lib/ui/policy-types.js';

	const LOW = 0.7;
	type Form = Record<PolicyField, string>;

	let policy = $state<Policy | null>(null);
	let form = $state<Form | null>(null);
	let error = $state<unknown>(null);
	let loading = $state(true);
	let notice = $state('');
	let errors = $state<FieldErrors>({});

	const toForm = (p: Policy): Form => ({
		type: p.type,
		provider: p.provider,
		policyNumber: p.policyNumber,
		insuredItem: p.insuredItem,
		premiumPence: (p.premiumPence / 100).toFixed(2),
		frequency: p.frequency,
		startDate: p.startDate,
		renewalDate: p.renewalDate,
		excessPence: (p.excessPence / 100).toFixed(2)
	});

	$effect(() => {
		const id = page.params.id ?? '';
		let cancelled = false;
		loading = true;
		error = null;
		policy = null;
		form = null;
		errors = {};
		notice = '';
		getBackend()
			.getPolicy(id)
			.then((p) => {
				if (cancelled) return;
				policy = p;
				form = p && toForm(p);
			})
			.catch((e: unknown) => {
				if (!cancelled) error = e;
			})
			.finally(() => {
				if (!cancelled) loading = false;
			});
		return () => {
			cancelled = true;
		};
	});

	const conf = (f: PolicyField) => policy?.confidence?.[f];
	const lowCount = $derived(
		policy?.confidence ? Object.values(policy.confidence).filter((c) => c < LOW).length : 0
	);

	const textFields: { key: PolicyField; label: string; money?: boolean; date?: boolean }[] = [
		{ key: 'provider', label: 'Provider' },
		{ key: 'policyNumber', label: 'Policy number' },
		{ key: 'insuredItem', label: 'What is insured' },
		{ key: 'premiumPence', label: 'Premium', money: true },
		{ key: 'excessPence', label: 'Excess', money: true },
		{ key: 'startDate', label: 'Start date', date: true },
		{ key: 'renewalDate', label: 'Renewal date', date: true }
	];

	function confirm(e: SubmitEvent) {
		e.preventDefault();
		if (!form) return;
		errors = validateReview(form);
		const n = Object.keys(errors).length;
		notice = n
			? `Fix ${n} field${n === 1 ? '' : 's'} before confirming.`
			: 'Looks good. Saving is not available yet, so nothing was stored.';
	}

	function discard() {
		if (policy) form = toForm(policy);
		errors = {};
		notice = 'Changes discarded.';
	}
</script>

<svelte:head><title>Review policy · Saan</title></svelte:head>

{#snippet confidence(f: PolicyField)}
	{@const c = conf(f)}
	{#if c !== undefined}
		<span class="conf" class:low={c < LOW} title="Read with {Math.round(c * 100)}% confidence">
			<span class="meter" aria-hidden="true"><span style:width="{c * 100}%"></span></span>
			<span class="num">{Math.round(c * 100)}%</span>
			<span class="visually-hidden">confidence</span>
		</span>
	{/if}
{/snippet}

{#snippet hint(f: PolicyField)}
	{#if errors[f]}
		<span class="error" id="err-{f}">{errors[f]}</span>
	{/if}
	{#if (conf(f) ?? 1) < LOW}
		<span class="check" id="hint-{f}"><TriangleAlert aria-hidden="true" /> Check this</span>
	{/if}
{/snippet}

{#if loading}
	<p class="muted" aria-busy="true">Loading…</p>
{:else if error}
	<PageHeader title="Review policy" />
	<BackendError {error} />
{:else if !policy || !form}
	<PageHeader title="Review policy" />
	<EmptyState title="Policy not found">
		{#snippet icon()}<SearchX aria-hidden="true" />{/snippet}
		There's no policy with this id. It may have been removed.
		{#snippet actions()}<a href={resolve('/policies')}>Back to policies</a>{/snippet}
	</EmptyState>
{:else}
	<PageHeader
		eyebrow={policy.status === 'draft' ? 'Needs review' : 'Policy details'}
		title="{policy.provider}, {POLICY_TYPE_META[policy.type].label.toLowerCase()}"
		description="Check what Saan read from the document and correct anything that looks off."
	/>

	<div class="panes">
		<Card tone="muted" padding="none">
			<div class="preview" aria-label="Document preview">
				<div class="sheet" aria-hidden="true">
					<div class="sheet-head">
						<PolicyIcon type={policy.type} size="sm" />
						<span class="line w40"></span>
					</div>
					<span class="line w80"></span>
					<span class="line w60"></span>
					<span class="line w70"></span>
					<span class="block"></span>
					<span class="line w50"></span>
					<span class="line w80"></span>
					<span class="line w30"></span>
				</div>
				<p class="preview-cap">
					<FileText aria-hidden="true" />
					<span>policy-schedule.pdf <span class="muted">· preview coming soon</span></span>
				</p>
			</div>
		</Card>

		<form class="fields" novalidate onsubmit={confirm}>
			{#if lowCount}
				<p class="summary warn">
					<TriangleAlert aria-hidden="true" />
					{lowCount} field{lowCount === 1 ? '' : 's'} need{lowCount === 1 ? 's' : ''} a closer look.
				</p>
			{:else}
				<p class="summary ok"><CircleCheck aria-hidden="true" /> Everything was read clearly.</p>
			{/if}

			<div class="row two">
				<div class="field" class:low={(conf('type') ?? 1) < LOW}>
					<div class="label-row">
						<label for="f-type">Type</label>
						{@render confidence('type')}
					</div>
					<select id="f-type" class="field-input" bind:value={form.type}>
						{#each POLICY_TYPES as t (t)}<option value={t}>
								{POLICY_TYPE_META[t].label}
							</option>{/each}
					</select>
					{@render hint('type')}
				</div>
				<div class="field" class:low={(conf('frequency') ?? 1) < LOW}>
					<div class="label-row">
						<label for="f-frequency">Paid</label>
						{@render confidence('frequency')}
					</div>
					<select id="f-frequency" class="field-input" bind:value={form.frequency}>
						<option value="monthly">Monthly</option>
						<option value="annual">Annually</option>
					</select>
					{@render hint('frequency')}
				</div>
			</div>

			{#each textFields as f (f.key)}
				{@const low = (conf(f.key) ?? 1) < LOW}
				{@const describedBy =
					[errors[f.key] && `err-${f.key}`, low && `hint-${f.key}`].filter(Boolean).join(' ') ||
					undefined}
				<div class="field" class:low class:invalid={!!errors[f.key]}>
					<div class="label-row">
						<label for="f-{f.key}">{f.label}</label>
						{@render confidence(f.key)}
					</div>
					{#if f.money}
						<div class="money">
							<span aria-hidden="true">£</span>
							<input
								id="f-{f.key}"
								class="field-input num"
								inputmode="decimal"
								autocomplete="off"
								aria-describedby={describedBy}
								aria-invalid={errors[f.key] ? 'true' : undefined}
								bind:value={form[f.key]}
							/>
						</div>
					{:else}
						<input
							id="f-{f.key}"
							class="field-input"
							type={f.date ? 'date' : 'text'}
							autocomplete="off"
							aria-describedby={describedBy}
							aria-invalid={errors[f.key] ? 'true' : undefined}
							bind:value={form[f.key]}
						/>
					{/if}
					{@render hint(f.key)}
				</div>
			{/each}

			<p class="muted small">
				Currently {formatGBP(policy.premiumPence)}
				{policy.frequency === 'monthly' ? 'a month' : 'a year'}.
				{#if policy.status === 'lapsed'}<Badge tone="danger">Lapsed</Badge>{/if}
			</p>

			<div class="actions">
				<Button type="submit">Confirm details</Button>
				<Button variant="secondary" onclick={discard}>Discard changes</Button>
			</div>
			{#if notice}<p class="notice" role="status">{notice}</p>{/if}
		</form>
	</div>
{/if}

<style>
	.panes {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr);
		gap: 1.5rem;
		align-items: start;
	}
	@media (max-width: 1023px) {
		.panes {
			grid-template-columns: minmax(0, 1fr);
		}
	}

	.preview {
		display: grid;
		gap: 1rem;
		padding: 1.5rem;
	}
	.sheet {
		display: grid;
		gap: 0.7rem;
		aspect-ratio: 1 / 1.3;
		max-height: 34rem;
		padding: 1.75rem 1.5rem;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius-sm);
		box-shadow: var(--shadow-lift);
		align-content: start;
	}
	.sheet-head {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		margin-bottom: 0.75rem;
	}
	.line {
		display: block;
		height: 0.5rem;
		border-radius: 999px;
		background: var(--surface-2);
	}
	.block {
		display: block;
		height: 4rem;
		margin: 0.5rem 0;
		border-radius: var(--radius-sm);
		background: var(--surface-2);
	}
	.w30 {
		width: 30%;
	}
	.w40 {
		width: 40%;
	}
	.w50 {
		width: 50%;
	}
	.w60 {
		width: 60%;
	}
	.w70 {
		width: 70%;
	}
	.w80 {
		width: 80%;
	}
	.preview-cap {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		font-size: var(--fs-sm);
		font-weight: 600;
	}
	.preview-cap :global(svg) {
		width: 1.1rem;
		height: 1.1rem;
		color: var(--muted);
	}

	.fields {
		display: grid;
		gap: 1rem;
	}
	.summary {
		display: flex;
		align-items: center;
		gap: 0.5rem;
		padding: 0.7rem 0.9rem;
		border-radius: var(--radius-sm);
		font-weight: 600;
		font-size: var(--fs-sm);
	}
	.summary :global(svg) {
		width: 1.1rem;
		height: 1.1rem;
	}
	.summary.warn {
		background: var(--warning-soft);
		color: var(--warning);
	}
	.summary.ok {
		background: var(--ok-soft);
		color: var(--ok);
	}
	.row.two {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 1rem;
	}
	.field {
		display: grid;
		gap: 0.35rem;
		padding: 0.6rem 0.75rem 0.75rem;
		margin: 0 -0.75rem;
		border-radius: var(--radius-sm);
		border-left: 3px solid transparent;
	}
	.field.low {
		background: var(--warning-soft);
		border-left-color: var(--warning-line);
	}
	.field.low .field-input {
		border-color: var(--warning-line);
	}
	.label-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 0.5rem;
	}
	label {
		font-size: var(--fs-sm);
		font-weight: 600;
	}
	.conf {
		display: inline-flex;
		align-items: center;
		gap: 0.4rem;
		font-size: var(--fs-xs);
		color: var(--muted);
	}
	.meter {
		width: 2.5rem;
		height: 0.3rem;
		border-radius: 999px;
		background: var(--border);
		overflow: hidden;
	}
	.meter span {
		display: block;
		height: 100%;
		background: var(--ok);
	}
	.conf.low {
		color: var(--warning);
		font-weight: 600;
	}
	.conf.low .meter span {
		background: var(--warning-line);
	}
	.check {
		display: inline-flex;
		align-items: center;
		gap: 0.3rem;
		font-size: var(--fs-sm);
		font-weight: 600;
		color: var(--warning);
	}
	.check :global(svg) {
		width: 0.9rem;
		height: 0.9rem;
	}
	.error {
		font-size: var(--fs-sm);
		font-weight: 600;
		color: var(--danger);
	}
	.field.invalid .field-input {
		border-color: var(--danger);
	}
	.money {
		position: relative;
	}
	.money span {
		position: absolute;
		left: 0.75rem;
		top: 50%;
		transform: translateY(-50%);
		color: var(--muted);
	}
	.money input {
		padding-left: 1.6rem;
	}
	.small {
		font-size: var(--fs-sm);
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: 0.75rem;
		padding-top: 0.5rem;
	}
	.notice {
		font-size: var(--fs-sm);
		color: var(--muted);
	}
</style>
