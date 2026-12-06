import { DemoBackend } from './demo';
import { LocalBackend } from './local';
import { RemoteBackend } from './remote';
import type { Backend } from './types';

export type BackendConfig =
	{ mode: 'remote'; baseUrl: string } | { mode: 'demo' } | { mode: 'local' };
export type BackendMode = BackendConfig['mode'];

const KEY = 'saan.backend';
export const DEFAULT_CONFIG: BackendConfig = { mode: 'remote', baseUrl: '' };

export function loadConfig(): BackendConfig {
	try {
		const raw = localStorage.getItem(KEY);
		if (raw) {
			const c = JSON.parse(raw) as Partial<BackendConfig>;
			// 'local' is hidden for now; fall back so no one is stuck on it.
			if (c.mode === 'demo') return { mode: 'demo' };
			if (c.mode === 'remote' && typeof c.baseUrl === 'string') {
				return { mode: 'remote', baseUrl: c.baseUrl };
			}
		}
	} catch {
		// storage unavailable or corrupt: use default
	}
	return { ...DEFAULT_CONFIG };
}

export function saveConfig(config: BackendConfig): void {
	localStorage.setItem(KEY, JSON.stringify(config));
}

export function createBackend(config: BackendConfig): Backend {
	switch (config.mode) {
		case 'local':
			return new LocalBackend();
		case 'demo':
			return new DemoBackend();
		case 'remote':
			return new RemoteBackend(config.baseUrl);
	}
}

// Reuse one instance per config so demo state survives navigation.
let cached: { key: string; backend: Backend } | null = null;

export function getBackend(): Backend {
	const config = loadConfig();
	const key = JSON.stringify(config);
	if (cached?.key !== key) cached = { key, backend: createBackend(config) };
	return cached.backend;
}
