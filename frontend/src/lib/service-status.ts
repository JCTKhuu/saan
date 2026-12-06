import type { BackendMode } from './backend/config';
import { ApiError, ApiTimeoutError, ApiUnreachableError, type Health } from './backend/types';

export type Level = 'info' | 'warning' | 'danger';
export type BannerKey = 'unreachable' | 'server' | 'database' | 'worker' | 'demo';

export interface Banner {
	key: BannerKey;
	level: Level;
	text: string;
	settingsLink: boolean;
}

export interface ServiceStatus {
	/** Footer dot. */
	tone: 'ok' | 'demo' | 'warning' | 'down' | 'pending';
	summary: string;
	banners: Banner[];
	/** false = reported down, null = unknown/not applicable. */
	workerOk: boolean | null;
}

export const PENDING: ServiceStatus = {
	tone: 'pending',
	summary: 'Checking…',
	banners: [],
	workerOk: null
};

const BANNERS: Record<BannerKey, Banner> = {
	unreachable: {
		key: 'unreachable',
		level: 'danger',
		text: "Can't reach the Saan server.",
		settingsLink: true
	},
	server: {
		key: 'server',
		level: 'danger',
		text: 'The Saan server ran into an error. Try again shortly, or check its logs.',
		settingsLink: false
	},
	database: {
		key: 'database',
		level: 'danger',
		text: "The server can't reach its database. Nothing can be saved or loaded.",
		settingsLink: false
	},
	worker: {
		key: 'worker',
		level: 'warning',
		text: "The document reader isn't running. Uploads will wait until it starts.",
		settingsLink: false
	},
	demo: {
		key: 'demo',
		level: 'info',
		text: "Demo mode — sample data only. Uploads aren't read or saved.",
		settingsLink: true
	}
};

export type HealthResult = { health: Health } | { error: unknown };

/** Maps the backend mode and a health result to what the UI shows. */
export function deriveStatus(mode: BackendMode, result: HealthResult | null): ServiceStatus {
	if (mode === 'demo') {
		return { tone: 'demo', summary: 'Demo data', banners: [BANNERS.demo], workerOk: null };
	}
	if (mode === 'local') {
		return {
			tone: 'pending',
			summary: 'This device (not available yet)',
			banners: [],
			workerOk: null
		};
	}
	if (!result) return PENDING;

	if ('error' in result) {
		// A 503 from health itself means the API is up but its database is not.
		if (result.error instanceof ApiError && result.error.status === 503) {
			return {
				tone: 'down',
				summary: 'Database unavailable',
				banners: [BANNERS.database],
				workerOk: null
			};
		}
		const e = result.error;
		if (e instanceof ApiUnreachableError || e instanceof ApiTimeoutError) {
			return {
				tone: 'down',
				summary: 'Server unreachable',
				banners: [BANNERS.unreachable],
				workerOk: null
			};
		}
		// Reached the server but it errored (5xx, or an unexpected response).
		return { tone: 'down', summary: 'Server error', banners: [BANNERS.server], workerOk: null };
	}

	const { health } = result;
	const dbOk = health.checks?.database?.ok ?? true;
	const workerOk = health.checks?.worker?.ok ?? null;
	const banners: Banner[] = [];
	if (!dbOk) banners.push(BANNERS.database);
	if (workerOk === false) banners.push(BANNERS.worker);
	const summary = !dbOk
		? 'Database unavailable'
		: workerOk === false
			? 'Document reader stopped'
			: `Server ${health.status} · v${health.version}`;
	return {
		tone: !dbOk ? 'down' : workerOk === false ? 'warning' : 'ok',
		summary,
		banners,
		workerOk
	};
}
