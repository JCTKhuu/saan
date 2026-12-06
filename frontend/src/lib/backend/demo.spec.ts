import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { DemoBackend } from './demo';
import { POLICY_TYPES, ValidationError } from './types';

describe('DemoBackend', () => {
	const now = new Date(2026, 11, 6);
	const demo = new DemoBackend(now);
	const days = (iso: string | null) => {
		const [y, m, d] = (iso ?? '').split('-').map(Number);
		return Math.round((new Date(y, m - 1, d).getTime() - now.getTime()) / 86_400_000);
	};

	it('returns 6-10 well-formed policies', async () => {
		const list = await demo.listPolicies();
		expect(list.length).toBeGreaterThanOrEqual(6);
		expect(list.length).toBeLessThanOrEqual(10);
		expect(new Set(list.map((p) => p.id)).size).toBe(list.length);
		for (const p of list) {
			expect(POLICY_TYPES).toContain(p.type);
			expect(['monthly', 'annual']).toContain(p.frequency);
			expect(['active', 'draft', 'lapsed']).toContain(p.status);
			expect(Number.isInteger(p.premiumPence) && (p.premiumPence ?? 0) > 0).toBe(true);
			expect(
				p.excessPence === null || (Number.isInteger(p.excessPence) && p.excessPence >= 0)
			).toBe(true);
			expect(p.startDate).toMatch(/^\d{4}-\d{2}-\d{2}$/);
			expect((p.renewalDate ?? p.endDate ?? '') > (p.startDate ?? '')).toBe(true);
		}
	});

	it('covers the renewal and review scenarios the UI needs', async () => {
		const list = await demo.listPolicies();
		const active = list.filter((p) => p.status === 'active');
		expect(active.some((p) => days(p.renewalDate) >= 0 && days(p.renewalDate) <= 14)).toBe(true);
		expect(active.some((p) => days(p.renewalDate) > 14 && days(p.renewalDate) <= 60)).toBe(true);
		const draft = list.find((p) => p.status === 'draft');
		expect(Object.values(draft?.confidence ?? {}).some((c) => c < 0.7)).toBe(true);
		for (const t of ['life', 'critical_illness', 'income_protection'] as const) {
			const fixed = list.find((p) => p.type === t);
			expect(fixed).toMatchObject({ renewalDate: null, endDate: expect.any(String) as string });
		}
		const term = list.find((p) => p.type === 'life');
		expect(term).toMatchObject({ renewalDate: null, endDate: expect.any(String) as string });
	});

	it('gets by id and returns copies', async () => {
		const [first] = await demo.listPolicies();
		first.provider = 'changed';
		expect((await demo.getPolicy(first.id))?.provider).not.toBe('changed');
		expect(await demo.getPolicy('missing')).toBeNull();
		expect((await demo.getHealth()).status).toBe('demo');
	});

	it('updates, confirms and deletes in memory', async () => {
		const b = new DemoBackend(now);
		const draft = (await b.listPolicies()).find((p) => p.status === 'draft')!;
		await b.updatePolicy(draft.id, { renewalDate: null });
		await expect(b.confirmPolicy(draft.id)).rejects.toBeInstanceOf(ValidationError);
		await b.updatePolicy(draft.id, { renewalDate: '2027-12-01' });
		expect((await b.confirmPolicy(draft.id)).status).toBe('active');
		await b.deletePolicy(draft.id);
		expect(await b.getPolicy(draft.id)).toBeNull();
	});
});

describe('DemoBackend upload simulation', () => {
	beforeEach(() => vi.useFakeTimers());
	afterEach(() => vi.useRealTimers());

	const pdf = (name = 'schedule.pdf') => new File(['%PDF-1.7'], name, { type: 'application/pdf' });

	it('parses a PDF into a draft policy after the delay', async () => {
		const b = new DemoBackend(new Date(2026, 11, 6), 1000);
		const [res] = await b.uploadDocuments([pdf()]);
		expect(res).toMatchObject({ filename: 'schedule.pdf', status: 'processing', duplicate: false });
		expect((await b.getDocument(res.id)).status).toBe('processing');
		await vi.advanceTimersByTimeAsync(1000);
		const doc = await b.getDocument(res.id);
		expect(doc.status).toBe('parsed');
		const policy = await b.getPolicy(doc.policyId!);
		expect(policy).toMatchObject({ status: 'draft', documentId: res.id });
	});

	it('flags duplicates and fails non-PDFs', async () => {
		const b = new DemoBackend(new Date(), 1000);
		const [first] = await b.uploadDocuments([pdf()]);
		const [dup] = await b.uploadDocuments([pdf()]);
		expect(dup).toMatchObject({ id: first.id, duplicate: true });
		const [img] = await b.uploadDocuments([new File(['x'], 'notes.txt', { type: 'text/plain' })]);
		expect(img.status).toBe('failed');
		expect((await b.getDocument(img.id)).error).toMatch(/Unsupported/);
	});

	it('splits an email into children that parse on their own', async () => {
		const b = new DemoBackend(new Date(2026, 11, 6), 1000);
		const [res] = await b.uploadDocuments([new File(['From: a'], 'renewal.eml')]);
		expect(res.kind).toBe('email');
		await vi.advanceTimersByTimeAsync(1000);
		const parent = await b.getDocument(res.id);
		expect(parent.status).toBe('split');
		expect(parent.skippedAttachments).toBe(1);
		expect(parent.children.map((c) => c.kind)).toEqual(['pdf', 'email_body']);
		await vi.advanceTimersByTimeAsync(2000);
		const done = await b.getDocument(res.id);
		expect(done.children.every((c) => c.status === 'parsed' && c.policyId)).toBe(true);
		const body = done.children[1];
		expect(await b.getDocumentText(body.id)).toContain('Willowmere');
		await expect(b.getDocumentText(res.id)).rejects.toThrow();
	});

	it('serves the sample PDF for previewable docs only', async () => {
		const bytes = new ArrayBuffer(8);
		vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, arrayBuffer: () => bytes }));
		const b = new DemoBackend(new Date(), 1000);
		expect(await b.getDocumentPreview('demo-doc-sample')).toBe(bytes);
		const [em] = await b.uploadDocuments([new File(['x'], 'a.eml')]);
		await expect(b.getDocumentPreview(em.id)).rejects.toThrow('No preview');
		vi.unstubAllGlobals();
	});
});
