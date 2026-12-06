import { NotImplementedError, type Backend } from './types';

const no = () => Promise.reject(new NotImplementedError('Local mode'));

// Planned: on-device SQLite plus document parsing.
export class LocalBackend implements Backend {
	getHealth = no;
	listPolicies = no;
	getPolicy = no;
	updatePolicy = no;
	confirmPolicy = no;
	deletePolicy = no;
	uploadDocuments = no;
	getDocument = no;
	documentFileUrl = () => null;
	getDocumentPreview = no;
	getDocumentText = no;
}
