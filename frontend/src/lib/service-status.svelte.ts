import { getBackend, loadConfig } from './backend/config';
import { deriveStatus, PENDING, type BannerKey, type ServiceStatus } from './service-status';

const POLL_MS = 30_000;
const DISMISS_KEY = 'saan.dismissed';

function readDismissed(): BannerKey[] {
	try {
		return JSON.parse(sessionStorage.getItem(DISMISS_KEY) ?? '[]') as BannerKey[];
	} catch {
		return [];
	}
}

/** App-wide backend health, shared by the banner, footer and upload page. */
class ServiceStatusStore {
	status = $state<ServiceStatus>(PENDING);
	dismissed = $state<BannerKey[]>(readDismissed());
	private checkedAt = 0;
	private workerDownSince: number | null = null;
	private seq = 0;

	visibleBanners = $derived(
		this.status.banners.filter((b) => b.level !== 'info' || !this.dismissed.includes(b.key))
	);

	async refresh(): Promise<void> {
		const mode = loadConfig().mode;
		const id = ++this.seq;
		this.checkedAt = Date.now();
		if (mode !== 'remote') {
			this.status = deriveStatus(mode, null);
			this.workerDownSince = null;
			return;
		}
		const result = await getBackend()
			.getHealth()
			.then((health) => ({ health }))
			.catch((error: unknown) => ({ error }));
		if (id !== this.seq) return; // a newer check won
		this.status = deriveStatus(mode, result);
		if (this.status.workerOk === false) this.workerDownSince ??= Date.now();
		else this.workerDownSince = null;
	}

	/** Refreshes only if the last check is older than `maxAgeMs`. */
	refreshIfStale(maxAgeMs: number): Promise<void> {
		return Date.now() - this.checkedAt > maxAgeMs ? this.refresh() : Promise.resolve();
	}

	/** How long the worker has been reported down, in ms (0 if not down). */
	workerDownFor(): number {
		return this.workerDownSince === null ? 0 : Date.now() - this.workerDownSince;
	}

	dismiss(key: BannerKey) {
		this.dismissed = [...this.dismissed, key];
		try {
			sessionStorage.setItem(DISMISS_KEY, JSON.stringify(this.dismissed));
		} catch {
			// session-only convenience
		}
	}

	/** Starts polling: now, every 30s and on window focus. Returns a stop function. */
	start(): () => void {
		void this.refresh();
		const timer = setInterval(() => void this.refresh(), POLL_MS);
		const onFocus = () => void this.refresh();
		window.addEventListener('focus', onFocus);
		return () => {
			clearInterval(timer);
			window.removeEventListener('focus', onFocus);
		};
	}
}

export const serviceStatus = new ServiceStatusStore();
