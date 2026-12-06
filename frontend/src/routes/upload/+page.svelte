<script lang="ts">
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import CloudUpload from '@lucide/svelte/icons/cloud-upload';
	import FileText from '@lucide/svelte/icons/file-text';
	import Mail from '@lucide/svelte/icons/mail';
	import Share2 from '@lucide/svelte/icons/share-2';
	import X from '@lucide/svelte/icons/x';
	import ArrowRight from '@lucide/svelte/icons/arrow-right';
	import { getBackend, loadConfig } from '#lib/backend/config.js';
	import { serviceStatus } from '#lib/service-status.svelte.js';
	import { clearStashedFiles, readStashedFiles } from '#lib/shared-files.js';
	import { formatBytes } from '#lib/format.js';
	import {
		ACCEPT,
		FORMAT_CHIPS,
		childRows,
		isAcceptedFile,
		uploadErrorMessage,
		skippedNote,
		waitForDocument,
		type ChildRow
	} from '#lib/upload.js';
	import type { DocumentInfo } from '#lib/backend/types.js';
	import Badge, { type Tone } from '#lib/ui/Badge.svelte';
	import Button from '#lib/ui/Button.svelte';
	import Card from '#lib/ui/Card.svelte';
	import PageHeader from '#lib/ui/PageHeader.svelte';

	type State = 'queued' | 'uploading' | 'processing' | 'parsed' | 'split' | 'failed';
	interface Item {
		key: string;
		file: File;
		shared: boolean;
		state: State;
		duplicate: boolean;
		error: string | null;
		policyId: string | null;
		children: ChildRow[];
		skipped: number | null;
	}

	const LABELS: Record<State, { text: string; tone: Tone }> = {
		queued: { text: 'Ready', tone: 'neutral' },
		uploading: { text: 'Uploading…', tone: 'primary' },
		processing: { text: 'Reading…', tone: 'primary' },
		parsed: { text: 'Parsed', tone: 'ok' },
		split: { text: 'Email read', tone: 'ok' },
		failed: { text: 'Failed', tone: 'danger' }
	};

	const WORKER_GRACE_MS = 60_000;
	const WORKER_DOWN_MSG =
		"The document reader isn't running, so this file hasn't been read yet. It will be read once the reader starts.";

	// Stops polling if the server reports the worker down for about a minute.
	function workerCheck(): string | null {
		void serviceStatus.refreshIfStale(10_000);
		return serviceStatus.workerDownFor() > WORKER_GRACE_MS ? WORKER_DOWN_MSG : null;
	}

	const simulated = loadConfig().mode === 'demo';
	let items = $state<Item[]>([]);
	let dragging = $state(false);
	const queued = $derived(items.filter((i) => i.state === 'queued'));
	const busy = $derived(items.some((i) => i.state === 'uploading' || i.state === 'processing'));

	// Stops polling when leaving the page.
	const controller = new AbortController();
	$effect(() => () => controller.abort());

	$effect(() => {
		if (page.url.searchParams.get('shared') === '1') {
			void readStashedFiles().then(async (files) => {
				await clearStashedFiles();
				add(files, true);
				void uploadAll();
			});
		}
	});

	const keyOf = (f: File) => `${f.name}:${f.size}:${f.lastModified}`;

	function add(files: Iterable<File> | null | undefined, shared = false) {
		if (!files) return;
		for (const file of files) {
			if (!isAcceptedFile(file)) continue;
			const key = keyOf(file);
			if (items.some((i) => i.key === key)) continue;
			items.push({
				key,
				file,
				shared,
				state: 'queued',
				duplicate: false,
				error: null,
				policyId: null,
				children: [],
				skipped: null
			});
		}
	}

	async function uploadOne(item: Item) {
		const backend = getBackend();
		item.state = 'uploading';
		try {
			// One file per request so a rejected file doesn't fail the others.
			const [res] = await backend.uploadDocuments([item.file]);
			item.duplicate = res.duplicate;
			item.state = res.status === 'failed' ? 'failed' : 'processing';
			const doc = await waitForDocument(backend, res.id, {
				signal: controller.signal,
				check: workerCheck,
				onUpdate: (d) => {
					if (d.status === 'processing' || d.status === 'uploaded') item.state = 'processing';
				}
			});
			item.state = doc.status === 'parsed' ? 'parsed' : doc.status === 'split' ? 'split' : 'failed';
			item.policyId = doc.policyId;
			item.error = doc.error;
			if (doc.status === 'split') {
				item.children = childRows(doc.children);
				item.skipped = doc.skippedAttachments;
				// Each child is parsed on its own, so poll them independently.
				await Promise.all(item.children.map((c) => pollChild(item, c.id)));
			}
		} catch (e) {
			if (controller.signal.aborted) return;
			item.state = 'failed';
			item.error = uploadErrorMessage(e);
		}
	}

	async function pollChild(item: Item, id: string) {
		const row = () => item.children.find((c) => c.id === id);
		const update = (d: DocumentInfo) => {
			const r = row();
			if (!r) return;
			r.state = d.status === 'parsed' ? 'parsed' : d.status === 'failed' ? 'failed' : 'processing';
			r.policyId = d.policyId;
		};
		try {
			update(
				await waitForDocument(getBackend(), id, {
					signal: controller.signal,
					check: workerCheck,
					onUpdate: update
				})
			);
		} catch (e) {
			if (controller.signal.aborted) return;
			const r = row();
			if (r) r.state = 'failed';
			item.error = uploadErrorMessage(e);
		}
	}

	// Items read from the $state array are proxies, so mutating them is reactive.
	const uploadAll = () => Promise.all(items.filter((i) => i.state === 'queued').map(uploadOne));

	function onDrop(e: DragEvent) {
		e.preventDefault();
		dragging = false;
		add(e.dataTransfer?.files);
	}
</script>

<svelte:head><title>Upload · Saan</title></svelte:head>

<PageHeader
	title="Upload a document"
	description="Add a policy schedule or renewal letter. Saan will read the details for you to check."
/>

<label
	class="drop"
	class:dragging
	ondragenter={(e) => (e.preventDefault(), (dragging = true))}
	ondragover={(e) => e.preventDefault()}
	ondragleave={() => (dragging = false)}
	ondrop={onDrop}
>
	<input
		class="visually-hidden"
		type="file"
		multiple
		accept={ACCEPT}
		onchange={(e) => {
			add(e.currentTarget.files);
			e.currentTarget.value = '';
		}}
	/>
	<span class="drop-icon"><CloudUpload aria-hidden="true" /></span>
	<span class="drop-title">Drop files here, or <u>browse</u></span>
	<span class="muted">Up to 10 documents, 20 MB each</span>
	<span class="formats" aria-label="Accepted formats">
		{#each FORMAT_CHIPS as chip (chip)}<Badge>{chip}</Badge>{/each}
	</span>
</label>

{#if items.length}
	<section class="section" aria-labelledby="sel-h">
		<h2 id="sel-h">Documents <span class="muted">({items.length})</span></h2>
		<Card padding="none">
			<ul class="files" aria-live="polite">
				{#each items as item (item.key)}
					{@const label = LABELS[item.state]}
					<li>
						{#if item.shared}
							<Share2 aria-label="Shared to Saan" />
						{:else}
							<FileText aria-hidden="true" />
						{/if}
						<span class="fname">
							<span class="name">{item.file.name}</span>
							<span class="meta muted">
								<span class="num">{formatBytes(item.file.size)}</span>
								{#if item.duplicate}· already uploaded{/if}
								{#if item.error}<span class="err">· {item.error}</span>{/if}
							</span>
						</span>
						{#if simulated && item.state !== 'queued'}<Badge tone="primary">Simulated</Badge>{/if}
						{#if item.state === 'parsed' && item.policyId}
							<a class="review" href={resolve('/review/[id]', { id: item.policyId })}>
								Review <ArrowRight aria-hidden="true" />
							</a>
						{:else}
							<Badge tone={label.tone}>{label.text}</Badge>
						{/if}
						{#if item.state === 'queued' || item.state === 'failed' || item.state === 'parsed'}
							<Button
								variant="ghost"
								size="sm"
								aria-label="Remove {item.file.name} from list"
								onclick={() => (items = items.filter((x) => x.key !== item.key))}
							>
								<X aria-hidden="true" />
							</Button>
						{/if}
					</li>
					{#if skippedNote(item.skipped)}
						<li class="children-row muted small">{skippedNote(item.skipped)}</li>
					{/if}
					{#if item.children.length}
						<li class="children-row">
							<ul class="children" aria-label="Contents of {item.file.name}">
								{#each item.children as child (child.id)}
									{@const cl = LABELS[child.state]}
									<li>
										{#if child.kind === 'email_body'}
											<Mail aria-hidden="true" />
										{:else}
											<FileText aria-hidden="true" />
										{/if}
										<span class="fname">
											<span class="name">{child.filename}</span>
											{#if child.duplicate}
												<span class="meta muted">already uploaded</span>
											{/if}
										</span>
										{#if child.state === 'parsed' && child.policyId}
											<a class="review" href={resolve('/review/[id]', { id: child.policyId })}>
												Review <ArrowRight aria-hidden="true" />
											</a>
										{:else}
											<Badge tone={cl.tone}>{cl.text}</Badge>
										{/if}
									</li>
								{/each}
							</ul>
						</li>
					{:else if item.state === 'split'}
						<li class="children-row muted small">Nothing to review was found in this email.</li>
					{/if}
				{/each}
			</ul>
		</Card>
	</section>
{/if}

<div class="submit">
	<Button disabled={!queued.length || busy} onclick={() => void uploadAll()}>
		{busy
			? 'Uploading…'
			: `Upload ${queued.length || ''} ${queued.length === 1 ? 'file' : 'files'}`}
	</Button>
	<p class="muted">
		{simulated
			? 'Demo mode: uploads are simulated and nothing is read or saved.'
			: "Files go to your own Saan server. You'll review the details before saving."}
	</p>
</div>

<style>
	.drop {
		display: grid;
		justify-items: center;
		gap: 0.5rem;
		padding: clamp(2rem, 6vw, 3.5rem) 1.5rem;
		text-align: center;
		border: 2px dashed var(--border-strong);
		border-radius: var(--radius-lg);
		background: var(--surface);
		cursor: pointer;
		transition:
			border-color var(--t) var(--ease),
			background-color var(--t) var(--ease);
	}
	.drop:hover,
	.dragging {
		border-color: var(--primary);
		background: var(--primary-soft);
	}
	.drop:has(input:focus-visible) {
		box-shadow: var(--focus);
		border-color: var(--primary);
	}
	.drop-icon {
		display: grid;
		place-items: center;
		width: 3.5rem;
		height: 3.5rem;
		margin-bottom: 0.25rem;
		border-radius: 50%;
		background: var(--primary-soft);
		color: var(--primary);
	}
	.drop-icon :global(svg) {
		width: 1.75rem;
		height: 1.75rem;
	}
	.drop-title {
		font-family: var(--font-display);
		font-size: var(--fs-lg);
	}
	.drop-title u {
		color: var(--primary);
		text-underline-offset: 0.2em;
	}
	.formats {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		gap: 0.35rem;
		margin-top: 0.5rem;
	}

	.section {
		margin-top: 1.75rem;
	}
	.section h2 {
		display: flex;
		align-items: center;
		gap: 0.4rem;
		margin-bottom: 0.75rem;
	}
	.section h2 :global(svg) {
		width: 1.1rem;
		height: 1.1rem;
		color: var(--primary);
	}
	.files {
		list-style: none;
		margin: 0;
		padding: 0;
	}
	.files > li:not(.children-row) {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		min-height: 3.25rem;
		padding: 0.4rem 0.6rem 0.4rem 1rem;
		font-size: var(--fs-sm);
	}
	.children-row {
		padding: 0 0.6rem 0.5rem 2.75rem;
	}
	.children {
		list-style: none;
		margin: 0;
		padding: 0;
		border-left: 2px solid var(--border);
	}
	.children li {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		min-height: 2.75rem;
		padding: 0.3rem 0.5rem 0.3rem 0.75rem;
	}
	.children li > :global(svg) {
		flex: none;
		width: 1.1rem;
		height: 1.1rem;
		color: var(--muted);
	}
	.files > li + li {
		border-top: 1px solid var(--border);
	}
	.files li > :global(svg) {
		flex: none;
		width: 1.25rem;
		height: 1.25rem;
		color: var(--muted);
	}
	.files li :global(button svg) {
		width: 1rem;
		height: 1rem;
	}
	.fname {
		display: grid;
		flex: 1;
		min-width: 0;
	}
	.name {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-weight: 600;
	}
	.meta {
		font-size: var(--fs-xs);
	}
	.err {
		color: var(--danger);
	}
	.small {
		font-size: var(--fs-sm);
	}
	.review {
		display: inline-flex;
		align-items: center;
		gap: 0.25rem;
		padding: 0.3rem 0.7rem;
		border-radius: var(--radius-sm);
		background: var(--primary);
		color: var(--on-primary);
		font-weight: 600;
		text-decoration: none;
	}
	.review:hover {
		background: var(--primary-hover);
	}
	.review :global(svg) {
		width: 1rem;
		height: 1rem;
	}

	.submit {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 0.75rem 1rem;
		margin-top: 1.75rem;
	}
	.submit p {
		font-size: var(--fs-sm);
	}
</style>
