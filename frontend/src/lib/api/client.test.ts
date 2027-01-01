import { beforeEach, describe, expect, it, vi } from 'vitest';
import { clearEntries, recentEntries, setDebug } from '#lib/logger.ts';
import { ApiError, call, createApi, fileUrl, loggingMiddleware, whenSessionIsLost } from './client';

function json(body: unknown, status = 200): Response {
	return new Response(JSON.stringify(body), {
		status,
		statusText: status === 200 ? 'OK' : 'Error',
		headers: { 'Content-Type': 'application/json' }
	});
}

describe('api client', () => {
	beforeEach(() => {
		for (const level of ['debug', 'info', 'warn', 'error'] as const) {
			vi.spyOn(console, level).mockImplementation(() => {});
		}
		setDebug(true, null);
		clearEntries();
	});

	it('returns the data of a successful call and logs it', async () => {
		const fetcher = vi.fn().mockResolvedValue(json({ setup_required: true }));
		const api = createApi('http://folianto.test', fetcher);
		await expect(call(api.GET('/api/v1/setup'))).resolves.toEqual({ setup_required: true });
		const request: Request = fetcher.mock.calls[0][0];
		expect(request.url).toBe('http://folianto.test/api/v1/setup');
		expect(recentEntries().map((e) => e.message)).toEqual([
			'→ GET /api/v1/setup',
			expect.stringMatching(/^← GET \/api\/v1\/setup 200 \(\d+ ms\)$/)
		]);
	});

	it('tells when the session is no longer accepted', async () => {
		const lost = vi.fn();
		whenSessionIsLost(lost);
		const answer = (status: number) =>
			createApi('http://folianto.test', async () => json({}, status));
		await answer(200).GET('/api/v1/setup');
		await answer(403).GET('/api/v1/setup');
		expect(lost).not.toHaveBeenCalled();
		await answer(401).GET('/api/v1/setup');
		expect(lost).toHaveBeenCalledOnce();
		whenSessionIsLost(() => {});
	});

	it('throws the server explanation', async () => {
		const api = createApi('http://folianto.test', async () => json({ detail: 'nope' }, 409));
		const error = await call(api.GET('/api/v1/setup')).catch((e: unknown) => e);
		expect(error).toBeInstanceOf(ApiError);
		expect(error).toMatchObject({ status: 409, message: 'nope' });
		expect(recentEntries().at(-1)?.level).toBe('warn');
	});

	it('summarises validation errors', async () => {
		const detail = [{ loc: ['body', 'password'], msg: 'too short' }, { msg: 'bad' }];
		const api = createApi('http://folianto.test', async () => json({ detail }, 422));
		await expect(call(api.GET('/api/v1/setup'))).rejects.toThrow('password: too short; bad');
	});

	it('falls back to the status line', async () => {
		const api = createApi(
			'http://folianto.test',
			async () => new Response('', { status: 502 })
		);
		await expect(call(api.GET('/api/v1/setup'))).rejects.toThrow('502');
		expect(recentEntries().at(-1)?.level).toBe('error');
	});

	it('does not warn about missing logins', async () => {
		const api = createApi('http://folianto.test', async () => json({ detail: 'x' }, 401));
		await api.GET('/api/v1/session');
		expect(recentEntries().at(-1)?.level).toBe('debug');
	});

	it('logs network errors', async () => {
		const api = createApi('http://folianto.test', async () => {
			throw new TypeError('offline');
		});
		await expect(api.GET('/api/v1/setup')).rejects.toThrow('offline');
		expect(recentEntries().at(-1)?.message).toBe('✗ GET /api/v1/setup');
	});

	it('measures request durations', async () => {
		const times = [100, 142];
		const middleware = loggingMiddleware(() => times.shift() ?? 0);
		const request = new Request('http://x/api/v1/info');
		const base = { request, id: '1', schemaPath: '', params: {}, options: {} } as never;
		await middleware.onRequest?.(base);
		await middleware.onResponse?.({ ...(base as object), response: new Response('') } as never);
		expect(recentEntries().at(-1)?.message).toBe('← GET /api/v1/info 200 (42 ms)');
	});

	it('builds file URLs', () => {
		expect(fileUrl(7)).toBe('/api/v1/documents/7/file');
	});
});
