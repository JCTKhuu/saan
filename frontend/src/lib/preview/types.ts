/** A field's source to show in the preview; `nonce` makes repeat clicks re-trigger. */
export interface Highlight {
	page: number | null;
	snippet: string | null;
	nonce: number;
}
