<script lang="ts">
	import 'pdfjs-dist/web/pdf_viewer.css';
	import type { PDFDocumentLoadingTask, PDFDocumentProxy } from 'pdfjs-dist';
	import ChevronLeft from '@lucide/svelte/icons/chevron-left';
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import { getBackend } from '#lib/backend/config.js';
	import Button from '#lib/ui/Button.svelte';
	import { loadPdfJs } from './pdfjs.js';
	import { findSnippet } from './snippet.js';
	import type { Highlight } from './types.js';

	let { documentId, highlight = null }: { documentId: string; highlight?: Highlight | null } =
		$props();

	let status = $state<'loading' | 'ready' | 'error'>('loading');
	let errorMsg = $state('');
	let pdf = $state.raw<PDFDocumentProxy | null>(null);
	let pageNo = $state(1);
	let width = $state(0);
	let rendering = $state(false);
	// Bumped after each page render so highlighting re-applies.
	let rendered = $state(0);
	let box = $state<HTMLDivElement>();
	let stage = $state<HTMLDivElement>();
	let renderedPage = 0;
	let items: string[] = [];
	let divs: HTMLElement[] = [];
	let marked: { div: HTMLElement; text: string }[] = [];

	const numPages = $derived(pdf?.numPages ?? 0);

	// Fetch and open the document.
	$effect(() => {
		const id = documentId;
		let cancelled = false;
		let task: PDFDocumentLoadingTask | null = null;
		status = 'loading';
		pdf = null;
		pageNo = 1;
		void (async () => {
			try {
				const [lib, bytes] = await Promise.all([loadPdfJs(), getBackend().getDocumentPreview(id)]);
				task = lib.getDocument({ data: new Uint8Array(bytes) });
				const doc = await task.promise;
				if (cancelled) return;
				pdf = doc;
				status = 'ready';
			} catch (e) {
				if (cancelled) return;
				errorMsg = e instanceof Error ? e.message : 'Could not load the preview.';
				status = 'error';
			}
		})();
		return () => {
			cancelled = true;
			void task?.destroy();
		};
	});

	// Track the available width, debounced so dragging a window edge doesn't re-render per frame.
	$effect(() => {
		if (!box) return;
		const el = box;
		width = Math.floor(el.clientWidth);
		let t: ReturnType<typeof setTimeout>;
		const ro = new ResizeObserver(() => {
			clearTimeout(t);
			t = setTimeout(() => (width = Math.floor(el.clientWidth)), 120);
		});
		ro.observe(el);
		return () => {
			clearTimeout(t);
			ro.disconnect();
		};
	});

	// Render the current page: canvas plus text layer, fitted to width.
	$effect(() => {
		const doc = pdf;
		const n = pageNo;
		const w = width;
		const target = stage;
		if (!doc || !target || w < 50) return;
		let cancelled = false;
		let cancel: (() => void) | null = null;
		rendering = true;
		void (async () => {
			try {
				const lib = await loadPdfJs();
				const page = await doc.getPage(n);
				const base = page.getViewport({ scale: 1 });
				const scale = w / base.width;
				const viewport = page.getViewport({ scale });
				const dpr = Math.min(window.devicePixelRatio || 1, 2);

				const canvas = document.createElement('canvas');
				canvas.width = Math.floor(viewport.width * dpr);
				canvas.height = Math.floor(viewport.height * dpr);
				canvas.style.width = `${Math.floor(viewport.width)}px`;
				canvas.style.height = `${Math.floor(viewport.height)}px`;
				canvas.setAttribute('aria-hidden', 'true');
				const textDiv = document.createElement('div');
				textDiv.className = 'textLayer';

				const task = page.render({
					canvas,
					viewport,
					transform: dpr === 1 ? undefined : [dpr, 0, 0, dpr, 0, 0]
				});
				const textLayer = new lib.TextLayer({
					textContentSource: page.streamTextContent(),
					container: textDiv,
					viewport
				});
				cancel = () => {
					task.cancel();
					textLayer.cancel();
				};
				await Promise.all([task.promise, textLayer.render()]);
				if (cancelled) return;

				target.style.setProperty('--total-scale-factor', String(scale));
				target.style.width = canvas.style.width;
				target.style.height = canvas.style.height;
				target.replaceChildren(canvas, textDiv);
				items = textLayer.textContentItemsStr;
				divs = textLayer.textDivs;
				marked = [];
				renderedPage = n;
				rendered++;
			} catch (e) {
				// A cancelled render is expected when the page or width changes.
				if (cancelled) return;
				errorMsg = e instanceof Error ? e.message : 'Could not draw this page.';
				status = 'error';
			} finally {
				if (!cancelled) rendering = false;
			}
		})();
		return () => {
			cancelled = true;
			cancel?.();
		};
	});

	// Jump to the highlighted field's page.
	$effect(() => {
		const p = highlight?.page;
		if (p && numPages) pageNo = Math.min(Math.max(1, p), numPages);
	});

	// Highlight the snippet once its page is drawn. No match, no highlight.
	$effect(() => {
		void rendered;
		const h = highlight;
		for (const m of marked) m.div.textContent = m.text;
		marked = [];
		if (!h?.snippet || (h.page && h.page !== renderedPage)) return;
		const segments = findSnippet(items, h.snippet);
		if (!segments) return;
		for (const { item, start, end } of segments) {
			const div = divs[item];
			const text = items[item];
			if (!div) continue;
			const mark = document.createElement('mark');
			mark.className = 'hl';
			mark.textContent = text.slice(start, end);
			div.replaceChildren(text.slice(0, start), mark, text.slice(end));
			marked.push({ div, text });
		}
		divs[segments[0].item]?.scrollIntoView({ block: 'center', inline: 'nearest' });
	});

	const go = (d: number) => (pageNo = Math.min(Math.max(1, pageNo + d), numPages));
</script>

<div class="viewer" role="region" aria-label="Document preview">
	{#if status === 'error'}
		<p class="state err" role="alert">Couldn't show the preview. {errorMsg}</p>
	{:else}
		{#if status === 'loading'}
			<p class="state" role="status" aria-busy="true">Loading preview…</p>
		{/if}
		<div class="box" bind:this={box} class:hidden={status !== 'ready'}>
			<div class="stage" bind:this={stage} aria-busy={rendering}></div>
		</div>
		{#if status === 'ready'}
			<div class="nav">
				<Button
					variant="secondary"
					size="sm"
					disabled={pageNo <= 1}
					aria-label="Previous page"
					onclick={() => go(-1)}
				>
					<ChevronLeft aria-hidden="true" />
				</Button>
				<span class="num" role="status" aria-live="polite">Page {pageNo} of {numPages}</span>
				<Button
					variant="secondary"
					size="sm"
					disabled={pageNo >= numPages}
					aria-label="Next page"
					onclick={() => go(1)}
				>
					<ChevronRight aria-hidden="true" />
				</Button>
			</div>
		{/if}
	{/if}
</div>

<style>
	.viewer {
		display: grid;
		gap: 0.75rem;
	}
	.box {
		width: 100%;
		overflow: hidden;
		background: var(--surface);
		border: 1px solid var(--border);
		border-radius: var(--radius-sm);
	}
	.box.hidden {
		visibility: hidden;
		height: 0;
		border: 0;
	}
	.stage {
		position: relative;
		background: #fff;
	}
	.stage :global(canvas) {
		display: block;
	}
	.stage :global(.textLayer) {
		position: absolute;
		inset: 0;
		--min-font-size: 1;
	}
	.stage :global(.textLayer mark.hl) {
		color: transparent;
		background: rgb(255 200 0 / 0.45);
		outline: 2px solid var(--primary);
		outline-offset: 1px;
		border-radius: 2px;
	}
	.nav {
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 0.75rem;
		font-size: var(--fs-sm);
	}
	.nav :global(svg) {
		width: 1rem;
		height: 1rem;
	}
	.state {
		padding: 2rem 1rem;
		text-align: center;
		color: var(--muted);
	}
	.err {
		color: var(--danger);
	}
</style>
