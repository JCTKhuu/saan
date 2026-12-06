import { NotImplementedError, type Backend, type Health, type Policy } from './types';

export class RemoteBackend implements Backend {
	private readonly base: string;

	constructor(baseUrl = '') {
		this.base = `${baseUrl.replace(/\/+$/, '')}/api`;
	}

	private async request<T>(path: string, init?: RequestInit): Promise<T> {
		const res = await fetch(`${this.base}${path}`, init);
		if (!res.ok) throw new Error(`API ${res.status} ${res.statusText}`);
		return (await res.json()) as T;
	}

	getHealth() {
		return this.request<Health>('/health');
	}

	// The API has no policy endpoints yet.
	listPolicies(): Promise<Policy[]> {
		return Promise.reject(new NotImplementedError('Listing policies'));
	}

	getPolicy(_id: string): Promise<Policy | null> {
		return Promise.reject(new NotImplementedError('Fetching a policy'));
	}
}
