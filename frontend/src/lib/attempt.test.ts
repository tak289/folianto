import { describe, expect, it, vi } from 'vitest';
import { runAndReload } from './attempt.ts';

const fail = (message: string) => () => Promise.reject(new Error(message));

describe('runAndReload', () => {
	it('loads the data again after a change', async () => {
		const reload = vi.fn(async () => {});
		expect(await runAndReload(async () => {}, reload)).toEqual({ ok: true, error: '' });
		expect(reload).toHaveBeenCalledOnce();
	});

	it('loads the data again after a failed change and keeps its error', async () => {
		const reload = vi.fn(fail('offline'));
		const outcome = await runAndReload(fail('not allowed'), reload);
		expect(outcome).toEqual({ ok: false, error: 'not allowed' });
		expect(reload).toHaveBeenCalledOnce();
	});

	it('reports that loading failed although the change succeeded', async () => {
		const outcome = await runAndReload(async () => {}, fail('offline'));
		expect(outcome).toEqual({ ok: true, error: 'offline' });
	});
});
