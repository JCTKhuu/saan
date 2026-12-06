<script lang="ts">
	import { page } from '$app/state';
	import CloudUpload from '@lucide/svelte/icons/cloud-upload';
	import FileText from '@lucide/svelte/icons/file-text';
	import FileImage from '@lucide/svelte/icons/file-image';
	import Mail from '@lucide/svelte/icons/mail';
	import Share2 from '@lucide/svelte/icons/share-2';
	import X from '@lucide/svelte/icons/x';
	import { clearStashedFiles, readStashedFiles } from '#lib/shared-files.js';
	import { formatBytes } from '#lib/format.js';
	import Badge from '#lib/ui/Badge.svelte';
	import Button from '#lib/ui/Button.svelte';
	import Card from '#lib/ui/Card.svelte';
	import PageHeader from '#lib/ui/PageHeader.svelte';

	const ACCEPT = '.pdf,.eml,.msg,image/*';
	const FORMATS = ['PDF', 'EML', 'MSG', 'JPG', 'PNG', 'HEIC'];

	let selected = $state<File[]>([]);
	let shared = $state<File[]>([]);
	let dragging = $state(false);

	$effect(() => {
		if (page.url.searchParams.get('shared') === '1') {
			// TODO: the real upload will replace holding shared files in page state.
			void readStashedFiles().then(async (files) => {
				shared = files;
				await clearStashedFiles();
			});
		}
	});

	const key = (f: File) => `${f.name}:${f.size}:${f.lastModified}`;

	function add(files: FileList | null | undefined) {
		if (!files) return;
		const seen = new Set(selected.map(key));
		selected = [...selected, ...[...files].filter((f) => !seen.has(key(f)))];
	}

	function iconFor(f: File) {
		if (f.type.startsWith('image/')) return FileImage;
		if (/\.(eml|msg)$/i.test(f.name) || f.type === 'message/rfc822') return Mail;
		return FileText;
	}

	function onDrop(e: DragEvent) {
		e.preventDefault();
		dragging = false;
		add(e.dataTransfer?.files);
	}
</script>

<svelte:head><title>Upload · Saan</title></svelte:head>

<PageHeader
	title="Upload a document"
	description="Add a policy schedule, renewal letter or confirmation email. Saan will read the details for you to check."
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
	<span class="muted">Up to a few documents at a time</span>
	<span class="formats" aria-label="Accepted formats">
		{#each FORMATS as f (f)}<Badge>{f}</Badge>{/each}
	</span>
</label>

{#if selected.length}
	<section class="section" aria-labelledby="sel-h">
		<h2 id="sel-h">Selected <span class="muted">({selected.length})</span></h2>
		<Card padding="none">
			<ul class="files">
				{#each selected as f (key(f))}
					{@const Icon = iconFor(f)}
					<li>
						<Icon aria-hidden="true" />
						<span class="fname">{f.name}</span>
						<span class="muted num">{formatBytes(f.size)}</span>
						<Button
							variant="ghost"
							size="sm"
							aria-label="Remove {f.name}"
							onclick={() => (selected = selected.filter((x) => x !== f))}
						>
							<X aria-hidden="true" />
						</Button>
					</li>
				{/each}
			</ul>
		</Card>
	</section>
{/if}

{#if shared.length}
	<section class="section" aria-labelledby="shared-h">
		<h2 id="shared-h"><Share2 aria-hidden="true" /> Shared to Saan</h2>
		<Card padding="none">
			<ul class="files">
				{#each shared as f, i (i)}
					{@const Icon = iconFor(f)}
					<li>
						<Icon aria-hidden="true" />
						<span class="fname">{f.name}</span>
						<span class="muted num">{formatBytes(f.size)}</span>
					</li>
				{/each}
			</ul>
		</Card>
	</section>
{/if}

<div class="submit">
	<Button disabled aria-describedby="upload-hint">Upload and read</Button>
	<p id="upload-hint" class="muted">Uploading is coming soon. Nothing leaves your device yet.</p>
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
	.files li {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		min-height: 3.25rem;
		padding: 0.4rem 0.6rem 0.4rem 1rem;
		font-size: var(--fs-sm);
	}
	.files li + li {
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
		flex: 1;
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
		font-weight: 600;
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
