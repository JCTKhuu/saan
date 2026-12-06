<script lang="ts">
	import { loadConfig, saveConfig, type BackendMode } from '#lib/backend/config.js';
	import { serviceStatus } from '#lib/service-status.svelte.js';
	import Button from '#lib/ui/Button.svelte';
	import Card from '#lib/ui/Card.svelte';
	import Logo from '#lib/ui/Logo.svelte';
	import PageHeader from '#lib/ui/PageHeader.svelte';
	import SegmentedControl from '#lib/ui/SegmentedControl.svelte';

	const initial = loadConfig();
	let mode = $state<BackendMode>(initial.mode);
	let baseUrl = $state(initial.mode === 'remote' ? initial.baseUrl : '');
	let saved = $state(false);

	const options = [
		{ value: 'remote' as const, label: 'Server' },
		{ value: 'demo' as const, label: 'Demo' },
		{
			value: 'local' as const,
			label: 'This device',
			badge: 'Soon',
			disabled: true,
			hint: 'On-device storage is planned'
		}
	];

	const descriptions: Record<BackendMode, string> = {
		remote: 'Connect to your self-hosted Saan server.',
		demo: 'Explore Saan with sample policies. Nothing is stored.',
		local: 'Keep everything on this device. Not available yet.'
	};

	function save(e: SubmitEvent) {
		e.preventDefault();
		saveConfig(mode === 'remote' ? { mode, baseUrl: baseUrl.trim() } : { mode });
		saved = true;
		void serviceStatus.refresh();
	}
</script>

<svelte:head><title>Settings · Saan</title></svelte:head>

<PageHeader title="Settings" />

<div class="stack">
	<Card>
		<form onsubmit={save} oninput={() => (saved = false)}>
			<div class="group">
				<h2 id="mode-h">Data source</h2>
				<p class="muted">{descriptions[mode]}</p>
				<SegmentedControl label="Data source" name="mode" {options} bind:value={mode} />
			</div>

			{#if mode === 'remote'}
				<div class="group">
					<label for="base-url">Server URL</label>
					<input
						id="base-url"
						class="field-input"
						type="url"
						bind:value={baseUrl}
						placeholder="https://saan.example.com"
						aria-describedby="base-url-hint"
					/>
					<p id="base-url-hint" class="muted small">
						Leave the server URL empty when you open Saan from the server itself.
					</p>
				</div>
			{/if}

			<div class="actions">
				<Button type="submit">Save</Button>
				{#if saved}<span class="saved" role="status">Saved</span>{/if}
			</div>
		</form>
	</Card>

	<Card>
		<div class="about">
			<Logo size={44} />
			<div>
				<h2>Saan</h2>
				<p class="muted">
					A self-hosted tracker for your insurance policies and renewals. Your documents stay on
					your own server.
				</p>
			</div>
		</div>
	</Card>
</div>

<style>
	.stack {
		display: grid;
		gap: 1.25rem;
		max-width: 40rem;
	}
	form {
		display: grid;
		gap: 1.5rem;
	}
	.group {
		display: grid;
		gap: 0.5rem;
		justify-items: start;
	}
	.group input {
		max-width: 28rem;
	}
	label {
		font-weight: 600;
	}
	.small {
		font-size: var(--fs-sm);
	}
	.actions {
		display: flex;
		align-items: center;
		gap: 1rem;
	}
	.saved {
		color: var(--ok);
		font-weight: 600;
	}
	.about {
		display: flex;
		gap: 1rem;
		align-items: flex-start;
	}
	.about h2 {
		font-family: var(--font-display);
		font-size: var(--fs-lg);
		margin-bottom: 0.25rem;
	}
</style>
