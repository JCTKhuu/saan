<script lang="ts">
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import { goto } from '$app/navigation';
	import FileText from '@lucide/svelte/icons/file-text';
	import Download from '@lucide/svelte/icons/download';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import CircleCheck from '@lucide/svelte/icons/circle-check';
	import SearchX from '@lucide/svelte/icons/search-x';
	import { getBackend } from '#lib/backend/config.js';
	import PdfViewer from '#lib/preview/PdfViewer.svelte';
	import EmailText from '#lib/preview/EmailText.svelte';
	import type { Highlight } from '#lib/preview/types.js';
	import {
		POLICY_TYPES,
		ValidationError,
		type DocumentInfo,
		type FieldErrors,
		type Policy,
		type PolicyField
	} from '#lib/backend/types.js';
	import { formatGBP } from '#lib/format.js';
	import {
		changedFields,
		formToUpdate,
		policyToForm,
		validateReview,
		amountErrors,
		missingRequired,
		notFoundFields,
		assumedFields,
		reviewSummary,
		type PolicyForm
	} from '#lib/policies.js';
	import Badge from '#lib/ui/Badge.svelte';
	import BackendError from '#lib/ui/BackendError.svelte';
	import Button from '#lib/ui/Button.svelte';
	import Card from '#lib/ui/Card.svelte';
	import EmptyState from '#lib/ui/EmptyState.svelte';
	import PageHeader from '#lib/ui/PageHeader.svelte';
	import { POLICY_TYPE_META } from '#lib/ui/policy-types.js';

	const LOW = 0.7;

	let policy = $state<Policy | null>(null);
	let form = $state<PolicyForm | null>(null);
	let error = $state<unknown>(null);
	let loading = $state(true);
	let busy = $state(false);
	let notice = $state('');
	let errors = $state<FieldErrors>({});
	let dialog = $state<HTMLDialogElement>();
	let doc = $state<DocumentInfo | null>(null);
	let docError = $state(false);
	let highlight = $state<Highlight | null>(null);
	let nonce = 0;

	// Load the source document's metadata to choose the preview.
	$effect(() => {
		const docId = policy?.documentId;
		doc = null;
		docError = false;
		highlight = null;
		if (!docId) return;
		let cancelled = false;
		getBackend()
			.getDocument(docId)
			.then((d) => {
				if (!cancelled) doc = d;
			})
			.catch(() => {
				if (!cancelled) docError = true;
			});
		return () => {
			cancelled = true;
		};
	});

	/** Focusing or clicking a field's label or input shows its source in the preview. */
	function focusField(field: PolicyField) {
		const s = policy?.sources?.[field];
		highlight = s && (s.page || s.snippet) ? { ...s, nonce: ++nonce } : null;
	}
	const sourceFocus = (field: PolicyField) => (node: HTMLElement) => {
		const on = () => focusField(field);
		node.addEventListener('focusin', on);
		node.addEventListener('click', on);
		return () => {
			node.removeEventListener('focusin', on);
			node.removeEventListener('click', on);
		};
	};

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
				form = p && policyToForm(p);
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
	const assumed = $derived(policy ? assumedFields(policy) : []);
	// Assumed defaults count as needing a closer look.
	const lowCount = $derived(
		(policy?.confidence ? Object.values(policy.confidence).filter((c) => c < LOW).length : 0) +
			assumed.length
	);
	const isLow = (f: PolicyField) => assumed.includes(f) || (conf(f) ?? 1) < LOW;
	const notFound = $derived(policy ? notFoundFields(policy) : []);
	const missingCount = $derived(policy ? missingRequired(policy).length : 0);
	const summary = $derived(reviewSummary(lowCount, missingCount));
	// Hint shows until the user types something in.
	const showNotFound = (f: PolicyField) => notFound.includes(f) && !form?.[f].trim();
	const isDraft = $derived(policy?.status === 'draft');
	const title = $derived(
		policy?.provider.trim() ||
			`New ${POLICY_TYPE_META[policy?.type ?? 'other'].label.toLowerCase()} policy`
	);
	const fileUrl = $derived(
		policy?.documentId && doc?.kind !== 'email_body'
			? getBackend().documentFileUrl(policy.documentId)
			: null
	);

	const textFields: {
		key: PolicyField;
		label: string;
		money?: boolean;
		date?: boolean;
		help?: string;
	}[] = [
		{ key: 'provider', label: 'Provider' },
		{ key: 'policyNumber', label: 'Policy number' },
		{ key: 'insuredItem', label: 'What is insured' },
		{ key: 'premiumPence', label: 'Premium', money: true },
		{ key: 'excessPence', label: 'Excess', money: true },
		{ key: 'startDate', label: 'Start date', date: true },
		{ key: 'renewalDate', label: 'Renewal date', date: true },
		{
			key: 'endDate',
			label: 'End date',
			date: true,
			help: 'For fixed-term cover like life insurance'
		}
	];

	/** PATCHes changed fields, if any. Returns the latest policy. */
	async function persist(p: Policy, f: PolicyForm): Promise<Policy> {
		const patch = changedFields(p, formToUpdate(f));
		if (!Object.keys(patch).length) return p;
		const updated = await getBackend().updatePolicy(p.id, patch);
		policy = updated;
		return updated;
	}

	async function run(action: () => Promise<void>) {
		busy = true;
		notice = '';
		try {
			await action();
		} catch (e) {
			if (e instanceof ValidationError) {
				errors = e.fields;
				notice = e.fields.form ?? 'The server flagged some details. Fix them and try again.';
			} else {
				notice = e instanceof Error ? e.message : 'Something went wrong.';
			}
		} finally {
			busy = false;
		}
	}

	function save() {
		const p = policy;
		const f = form;
		if (!p || !f) return;
		// Drafts may be incomplete; only amounts must parse.
		errors = amountErrors(f);
		if (Object.keys(errors).length) return;
		void run(async () => {
			const updated = await persist(p, f);
			form = policyToForm(updated);
			notice = 'Saved.';
		});
	}

	function confirm(e: SubmitEvent) {
		e.preventDefault();
		const p = policy;
		const f = form;
		if (!p || !f) return;
		errors = validateReview(f);
		const n = Object.keys(errors).length;
		if (n) {
			notice = `Fix ${n} field${n === 1 ? '' : 's'} before confirming.`;
			return;
		}
		void run(async () => {
			await persist(p, f);
			await getBackend().confirmPolicy(p.id);
			await goto(resolve('/policies'));
		});
	}

	function remove() {
		const p = policy;
		if (!p) return;
		dialog?.close();
		void run(async () => {
			await getBackend().deletePolicy(p.id);
			await goto(resolve('/policies'));
		});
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
	{#if showNotFound(f)}
		<span class="not-found" id="nf-{f}">Not found — please fill in</span>
	{:else if assumed.includes(f)}
		<span class="check" id="hint-{f}">
			<TriangleAlert aria-hidden="true" /> Assumed — check this
		</span>
	{:else if (conf(f) ?? 1) < LOW}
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
		eyebrow="{policy.status === 'draft' ? 'Needs review' : 'Policy details'} · {POLICY_TYPE_META[
			policy.type
		].label}"
		{title}
		description="Check what Saan read from the document and correct anything that looks off."
	/>

	<div class="panes">
		<Card tone="muted" padding="none">
			<div class="preview">
				{#if !policy.documentId}
					<p class="state">
						<FileText aria-hidden="true" /> No document is attached to this policy.
					</p>
				{:else if docError}
					<p class="state err" role="alert">Couldn't load the document details.</p>
				{:else if !doc}
					<p class="state" role="status" aria-busy="true">Loading preview…</p>
				{:else if doc.kind === 'email_body'}
					<EmailText documentId={doc.id} {highlight} />
				{:else if doc.hasPreview}
					<PdfViewer documentId={doc.id} {highlight} />
				{:else}
					<p class="state">
						<FileText aria-hidden="true" /> No preview is available for this document.
					</p>
				{/if}
				{#if fileUrl}
					<!-- eslint-disable-next-line svelte/no-navigation-without-resolve -- API file, not an app route -->
					<a class="download" href={fileUrl} download rel="external">
						<Download aria-hidden="true" /> Download original
					</a>
				{/if}
			</div>
		</Card>

		<form class="fields" novalidate onsubmit={confirm} aria-busy={busy}>
			{#if summary}
				<p class="summary warn">
					<TriangleAlert aria-hidden="true" />
					{summary}.
				</p>
			{:else}
				<p class="summary ok"><CircleCheck aria-hidden="true" /> Everything was read clearly.</p>
			{/if}

			<div class="row two">
				<div class="field" class:low={isLow('type')} {@attach sourceFocus('type')}>
					<div class="label-row">
						<label for="f-type">Type</label>
						{@render confidence('type')}
					</div>
					<select
						id="f-type"
						class="field-input"
						aria-describedby={isLow('type') ? 'hint-type' : undefined}
						bind:value={form.type}
					>
						{#each POLICY_TYPES as t (t)}<option value={t}>
								{POLICY_TYPE_META[t].label}
							</option>{/each}
					</select>
					{@render hint('type')}
				</div>
				<div class="field" class:low={isLow('frequency')} {@attach sourceFocus('frequency')}>
					<div class="label-row">
						<label for="f-frequency">Paid</label>
						{@render confidence('frequency')}
					</div>
					<select
						id="f-frequency"
						class="field-input"
						aria-describedby={isLow('frequency') ? 'hint-frequency' : undefined}
						bind:value={form.frequency}
					>
						<option value="monthly">Monthly</option>
						<option value="annual">Annually</option>
					</select>
					{@render hint('frequency')}
				</div>
			</div>

			{#each textFields as f (f.key)}
				{@const low = (conf(f.key) ?? 1) < LOW}
				{@const describedBy =
					[
						f.help && `help-${f.key}`,
						errors[f.key] && `err-${f.key}`,
						showNotFound(f.key) ? `nf-${f.key}` : low && `hint-${f.key}`
					]
						.filter(Boolean)
						.join(' ') || undefined}
				<div class="field" class:low class:invalid={!!errors[f.key]} {@attach sourceFocus(f.key)}>
					<div class="label-row">
						<label for="f-{f.key}">{f.label}</label>
						{@render confidence(f.key)}
					</div>
					{#if f.help}<span class="help muted" id="help-{f.key}">{f.help}</span>{/if}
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
				{#if policy.premiumPence === null}
					No premium saved yet.
				{:else}
					Currently {formatGBP(policy.premiumPence)}
					{policy.frequency === 'monthly' ? 'a month' : 'a year'}.
				{/if}
				{#if policy.status === 'lapsed'}<Badge tone="danger">Lapsed</Badge>{/if}
			</p>

			<div class="actions">
				{#if isDraft}
					<Button type="submit" disabled={busy}>Confirm details</Button>
				{/if}
				<Button variant={isDraft ? 'secondary' : 'primary'} disabled={busy} onclick={save}>
					Save{isDraft ? ' draft' : ' changes'}
				</Button>
				<Button variant="danger" disabled={busy} onclick={() => dialog?.showModal()}>
					{isDraft ? 'Discard' : 'Delete'}
				</Button>
			</div>
			{#if notice}<p class="notice" class:bad={!!errors.form} role="status">{notice}</p>{/if}
		</form>
	</div>

	<dialog bind:this={dialog} aria-labelledby="del-h">
		<h2 id="del-h">{isDraft ? 'Discard this draft?' : 'Delete this policy?'}</h2>
		<p class="muted">
			It will be removed from your policies{policy.documentId
				? ', along with the link to its document'
				: ''}.
		</p>
		<div class="actions">
			<Button variant="secondary" onclick={() => dialog?.close()}>Cancel</Button>
			<Button variant="danger" onclick={remove}>{isDraft ? 'Discard' : 'Delete'}</Button>
		</div>
	</dialog>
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
		padding: 1rem;
	}
	.state {
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 0.5rem;
		padding: 2rem 1rem;
		font-size: var(--fs-sm);
		color: var(--muted);
	}
	.state :global(svg) {
		width: 1.1rem;
		height: 1.1rem;
	}
	.state.err {
		color: var(--danger);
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
	.not-found {
		font-size: var(--fs-sm);
		font-weight: 600;
		color: var(--muted);
	}
	.help {
		font-size: var(--fs-sm);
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
	.notice.bad {
		color: var(--danger);
		font-weight: 600;
	}
	.download {
		display: inline-flex;
		align-items: center;
		gap: 0.4rem;
		justify-self: start;
		font-weight: 600;
		border-radius: var(--radius-sm);
	}
	.download :global(svg) {
		width: 1rem;
		height: 1rem;
	}
	dialog {
		max-width: min(26rem, calc(100vw - 2rem));
		padding: 1.5rem;
		border: 1px solid var(--border);
		border-radius: var(--radius);
		background: var(--surface);
		color: var(--ink);
		box-shadow: var(--shadow-lift);
	}
	dialog::backdrop {
		background: rgb(16 27 30 / 0.45);
	}
	dialog h2 {
		font-family: var(--font-display);
		font-size: var(--fs-lg);
		margin-bottom: 0.5rem;
	}
	dialog .actions {
		justify-content: flex-end;
		margin-top: 1.25rem;
	}
</style>
