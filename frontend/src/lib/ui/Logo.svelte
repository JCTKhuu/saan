<script lang="ts">
	// Umbrella mark from static/icon.svg, drawn with currentColor so it themes.
	let { size = 32, title }: { size?: number; title?: string } = $props();
</script>

<svg
	class="logo"
	width={size}
	height={size}
	viewBox="0 0 512 512"
	role={title ? 'img' : undefined}
	aria-hidden={title ? undefined : 'true'}
>
	{#if title}<title>{title}</title>{/if}
	<rect width="512" height="512" rx="120" fill="var(--primary)" />
	<g
		fill="none"
		stroke="var(--on-primary)"
		stroke-width="28"
		stroke-linecap="round"
		stroke-linejoin="round"
	>
		<path d="M96 280a160 160 0 0 1 320 0Z" fill="var(--on-primary)" />
		<path d="M256 280v110a34 34 0 0 1-68 0" />
		<path d="M256 100v-24" />
	</g>
</svg>

<style>
	.logo {
		flex: none;
		display: block;
	}
</style>
