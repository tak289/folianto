import { isRedirect } from '@sveltejs/kit';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createApi } from '#lib/api/client.ts';
import { requireSetupPending } from './setup';

function status(setupRequired: boolean): typeof fetch {
	return async () =>
		new Response(JSON.stringify({ setup_required: setupRequired }), {
			headers: { 'Content-Type': 'application/json' }
		});
}

describe('requireSetupPending', () => {
	beforeEach(() => {
		for (const level of ['debug', 'info', 'warn', 'error'] as const) {
			vi.spyOn(console, level).mockImplementation(() => {});
		}
	});

	it('lets the setup wizard open while setup is still to be done', async () => {
		const api = createApi('http://folianto.test', status(true));
		await expect(requireSetupPending('/', api)).resolves.toBeUndefined();
	});

	it('sends visitors to the start page once setup is complete', async () => {
		const api = createApi('http://folianto.test', status(false));
		const thrown = await requireSetupPending('/base/', api).catch((e: unknown) => e);
		expect(isRedirect(thrown)).toBe(true);
		expect(thrown).toMatchObject({ status: 307, location: '/base/' });
	});

	it('passes on errors of the server', async () => {
		const api = createApi(
			'http://folianto.test',
			async () => new Response('', { status: 502 })
		);
		await expect(requireSetupPending('/', api)).rejects.toThrow('502');
	});
});
