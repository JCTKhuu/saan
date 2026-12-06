import { NotImplementedError, type Backend, type Health, type Policy } from './types';

// Planned: on-device SQLite plus document parsing.
export class LocalBackend implements Backend {
	getHealth(): Promise<Health> {
		return Promise.reject(new NotImplementedError('Local mode'));
	}

	listPolicies(): Promise<Policy[]> {
		return Promise.reject(new NotImplementedError('Local mode'));
	}

	getPolicy(): Promise<Policy | null> {
		return Promise.reject(new NotImplementedError('Local mode'));
	}
}
