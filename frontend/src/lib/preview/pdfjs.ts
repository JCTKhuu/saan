// Loaded only from the review route, so pdf.js stays out of the main bundle.
import type * as PdfJs from 'pdfjs-dist';

let loaded: Promise<typeof PdfJs> | null = null;

export function loadPdfJs(): Promise<typeof PdfJs> {
	loaded ??= (async () => {
		const [lib, worker] = await Promise.all([
			import('pdfjs-dist'),
			import('pdfjs-dist/build/pdf.worker.min.mjs?url')
		]);
		lib.GlobalWorkerOptions.workerSrc = worker.default;
		return lib;
	})().catch((e: unknown) => {
		loaded = null;
		throw e;
	});
	return loaded;
}
