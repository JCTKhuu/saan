<script lang="ts">
	import { page } from '$app/state';
	import { resolve } from '$app/paths';
	import LayoutDashboard from '@lucide/svelte/icons/layout-dashboard';
	import Files from '@lucide/svelte/icons/files';
	import CloudUpload from '@lucide/svelte/icons/cloud-upload';
	import Settings from '@lucide/svelte/icons/settings';
	import ServerOff from '@lucide/svelte/icons/server-off';
	import TriangleAlert from '@lucide/svelte/icons/triangle-alert';
	import Info from '@lucide/svelte/icons/info';
	import X from '@lucide/svelte/icons/x';
	import { serviceStatus } from '#lib/service-status.svelte.js';
	import Logo from '#lib/ui/Logo.svelte';
	import './layout.css';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();

	const links = [
		{ href: '/' as const, label: 'Dashboard', icon: LayoutDashboard },
		{ href: '/policies' as const, label: 'Policies', icon: Files },
		{ href: '/upload' as const, label: 'Upload', icon: CloudUpload },
		{ href: '/settings' as const, label: 'Settings', icon: Settings }
	];

	const active = (href: string) =>
		href === '/'
			? page.url.pathname === '/'
			: page.url.pathname.startsWith(href) ||
				(href === '/policies' && page.url.pathname.startsWith('/review'));

	// Poll health app-wide; the banner, footer and upload page share this store.
	$effect(() => serviceStatus.start());
	const status = $derived(serviceStatus.status);
	const BANNER_ICONS = { danger: ServerOff, warning: TriangleAlert, info: Info };
</script>

<div class="shell">
	<aside class="sidebar">
		<a class="wordmark" href={resolve('/')} aria-label="Saan home">
			<Logo size={36} />
			<span class="name">Saan</span>
		</a>
		<nav aria-label="Main">
			{#each links as { href, label, icon: Icon } (href)}
				<a href={resolve(href)} aria-current={active(href) ? 'page' : undefined}>
					<Icon aria-hidden="true" />
					<span>{label}</span>
				</a>
			{/each}
		</nav>
		<p class="tagline">Your policies,<br />under one umbrella.</p>
	</aside>

	<header class="topbar">
		<a class="wordmark" href={resolve('/')} aria-label="Saan home">
			<Logo size={30} />
			<span class="name">Saan</span>
		</a>
	</header>

	<main>
		{#each serviceStatus.visibleBanners as b (b.key)}
			{@const Icon = BANNER_ICONS[b.level]}
			<div class="banner {b.level}" role={b.level === 'info' ? 'status' : 'alert'}>
				<Icon aria-hidden="true" />
				<span class="banner-text">
					{b.text}
					{#if b.settingsLink}<a href={resolve('/settings')}>Settings</a>{/if}
				</span>
				{#if b.level === 'info'}
					<button
						type="button"
						class="dismiss"
						aria-label="Dismiss for this session"
						onclick={() => serviceStatus.dismiss(b.key)}
					>
						<X aria-hidden="true" />
					</button>
				{/if}
			</div>
		{/each}
		{@render children()}
		<footer class="status">
			<a href={resolve('/settings')}>
				<span class="dot {status.tone}" aria-hidden="true"></span>
				<span role="status">{status.summary}</span>
			</a>
		</footer>
	</main>

	<nav class="tabbar" aria-label="Main">
		{#each links as { href, label, icon: Icon } (href)}
			<a href={resolve(href)} aria-current={active(href) ? 'page' : undefined}>
				<Icon aria-hidden="true" />
				<span>{label}</span>
			</a>
		{/each}
	</nav>
</div>

<style>
	.shell {
		min-height: 100dvh;
	}

	.wordmark {
		display: flex;
		align-items: center;
		gap: 0.6rem;
		color: var(--ink);
		text-decoration: none;
		border-radius: var(--radius-sm);
	}
	.name {
		font-family: var(--font-display);
		font-size: var(--fs-lg);
		font-weight: 600;
		letter-spacing: -0.01em;
	}

	/* Desktop sidebar */
	.sidebar {
		position: fixed;
		inset: 0 auto 0 0;
		width: var(--sidebar-w);
		display: flex;
		flex-direction: column;
		gap: 2rem;
		padding: 1.5rem 1rem;
		background: var(--surface);
		border-right: 1px solid var(--border);
	}
	.sidebar .wordmark {
		padding: 0 0.5rem;
	}
	.sidebar nav {
		display: grid;
		gap: 0.25rem;
	}
	.sidebar nav a {
		display: flex;
		align-items: center;
		gap: 0.75rem;
		padding: 0.6rem 0.75rem;
		border-radius: var(--radius-sm);
		color: var(--muted);
		font-weight: 600;
		text-decoration: none;
		transition:
			background-color var(--t) var(--ease),
			color var(--t) var(--ease);
	}
	.sidebar nav a:hover {
		background: var(--surface-2);
		color: var(--ink);
	}
	.sidebar nav a[aria-current='page'] {
		background: var(--primary-soft);
		color: var(--primary);
		box-shadow: inset 3px 0 0 var(--primary);
	}
	.sidebar nav :global(svg) {
		width: 1.25rem;
		height: 1.25rem;
	}
	.tagline {
		margin-top: auto;
		padding: 0 0.5rem;
		font-family: var(--font-display);
		font-size: var(--fs-sm);
		color: var(--muted);
	}

	main {
		max-width: 72rem;
		margin-left: var(--sidebar-w);
		padding: 2.5rem clamp(1rem, 4vw, 3rem) 1.5rem;
	}

	.banner {
		display: flex;
		align-items: flex-start;
		gap: 0.6rem;
		margin-bottom: 1rem;
		padding: 0.8rem 1rem;
		border: 1px solid var(--tone);
		border-radius: var(--radius);
		background: var(--tone-soft);
		color: var(--ink);
		font-size: var(--fs-sm);
	}
	.banner:last-of-type {
		margin-bottom: 1.5rem;
	}
	.banner.danger {
		--tone: var(--danger);
		--tone-soft: var(--danger-soft);
	}
	.banner.warning {
		--tone: var(--warning-line);
		--tone-soft: var(--warning-soft);
		--tone-ink: var(--warning);
	}
	.banner.info {
		--tone: var(--primary);
		--tone-soft: var(--primary-soft);
	}
	.banner :global(svg) {
		flex: none;
		width: 1.1rem;
		height: 1.1rem;
		margin-top: 0.1rem;
		color: var(--tone-ink, var(--tone));
	}
	.banner-text {
		flex: 1;
	}
	.banner a {
		font-weight: 600;
		color: var(--ink);
		border-radius: var(--radius-sm);
	}
	.dismiss {
		display: grid;
		place-items: center;
		width: 1.75rem;
		height: 1.75rem;
		margin: -0.25rem -0.4rem -0.25rem 0;
		border: 0;
		border-radius: var(--radius-sm);
		background: transparent;
		color: var(--muted);
		cursor: pointer;
	}
	.dismiss:hover {
		background: var(--surface);
	}
	.dismiss :global(svg) {
		margin: 0;
		color: currentColor;
	}
	.status {
		margin-top: 3rem;
		padding-top: 1rem;
		border-top: 1px solid var(--border);
		font-size: var(--fs-sm);
	}
	.status a {
		display: inline-flex;
		align-items: center;
		gap: 0.5rem;
		color: var(--muted);
		text-decoration: none;
		border-radius: var(--radius-sm);
	}
	.status a:hover {
		color: var(--ink);
	}
	.dot {
		width: 0.5rem;
		height: 0.5rem;
		border-radius: 50%;
		background: var(--muted);
	}
	.dot.ok {
		background: var(--ok);
	}
	.dot.demo {
		background: var(--primary);
	}
	.dot.down {
		background: var(--danger);
	}
	.dot.warning {
		background: var(--warning-line);
	}

	.topbar,
	.tabbar {
		display: none;
	}

	/* Mobile: top wordmark plus bottom tab bar */
	@media (max-width: 767px) {
		.sidebar {
			display: none;
		}
		.topbar {
			display: flex;
			position: sticky;
			top: 0;
			z-index: 10;
			padding: calc(0.75rem + env(safe-area-inset-top)) 1rem 0.75rem;
			background: color-mix(in srgb, var(--bg) 88%, transparent);
			backdrop-filter: blur(8px);
			border-bottom: 1px solid var(--border);
		}
		main {
			margin-left: 0;
			padding: 1.5rem 1rem calc(var(--tabbar-h) + env(safe-area-inset-bottom) + 1rem);
		}
		.tabbar {
			display: grid;
			grid-template-columns: repeat(4, 1fr);
			position: fixed;
			inset: auto 0 0;
			z-index: 10;
			padding: 0 env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left);
			background: var(--surface);
			border-top: 1px solid var(--border);
		}
		.tabbar a {
			display: grid;
			justify-items: center;
			align-content: center;
			gap: 0.15rem;
			height: var(--tabbar-h);
			color: var(--muted);
			font-size: var(--fs-xs);
			font-weight: 600;
			text-decoration: none;
			border-radius: var(--radius-sm);
		}
		.tabbar a[aria-current='page'] {
			color: var(--primary);
		}
		.tabbar a[aria-current='page'] :global(svg) {
			background: var(--primary-soft);
		}
		.tabbar :global(svg) {
			width: 3rem;
			height: 1.75rem;
			padding: 0.2rem 0;
			border-radius: 999px;
			transition: background-color var(--t) var(--ease);
		}
	}
</style>
