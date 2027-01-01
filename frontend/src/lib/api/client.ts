/** Typed client for the Folianto API, generated from its OpenAPI schema (`npm run api:types`). */

import createClient, { type Client, type Middleware } from 'openapi-fetch';
import { apiUrl, transport } from '#lib/api/transport.ts';
import { getLogger } from '#lib/logger.ts';
import type { components, paths } from './schema';

type Schemas = components['schemas'];
export type User = Schemas['UserOut'];
export type Group = Schemas['GroupOut'];
export type Library = Schemas['LibraryOut'];
export type DocumentInfo = Schemas['DocumentOut'];
export type SearchHit = Schemas['SearchHit'];
export type SystemInfo = Schemas['SystemInfo'];
export type ApiToken = Schemas['TokenOut'];
export type CreatedToken = Schemas['TokenCreated'];
export type BackupOverview = Schemas['BackupOverview'];
export type Backup = Schemas['BackupOut'];
export type BackupSchedule = Schemas['BackupSchedule'];

const log = getLogger('api');

/** An error response of the API, with the server's explanation in `message`. */
export class ApiError extends Error {
	readonly status: number;

	constructor(status: number, message: string) {
		super(message);
		this.name = 'ApiError';
		this.status = status;
	}
}

function detail(error: unknown, response: Response): string {
	if (error && typeof error === 'object' && 'detail' in error) {
		const value = (error as { detail: unknown }).detail;
		if (typeof value === 'string') return value;
		if (Array.isArray(value) && value.length > 0) {
			// Validation errors: [{loc: [...], msg: "..."}]
			return value
				.map((item: { loc?: unknown[]; msg?: string }) =>
					[item.loc?.slice(1).join('.'), item.msg].filter(Boolean).join(': ')
				)
				.join('; ');
		}
	}
	return `${response.status} ${response.statusText}`.trim();
}

/** Log every request with its duration; debug for success, warn/error for failures. */
export function loggingMiddleware(now: () => number = () => performance.now()): Middleware {
	const started = new Map<string, number>();
	return {
		onRequest({ request, id }) {
			started.set(id, now());
			log.debug(`→ ${request.method} ${new URL(request.url).pathname}`);
		},
		onResponse({ request, response, id }) {
			const ms = Math.round(now() - (started.get(id) ?? now()));
			started.delete(id);
			const line = `← ${request.method} ${new URL(request.url).pathname} ${response.status} (${ms} ms)`;
			if (response.status >= 500) log.error(line);
			else if (response.status >= 400 && response.status !== 401) log.warn(line);
			else log.debug(line);
		},
		onError({ request, error, id }) {
			started.delete(id);
			log.error(`✗ ${request.method} ${new URL(request.url).pathname}`, error);
		}
	};
}

/**
 * Called when the server no longer accepts the session, for example because it has expired.
 * Set by the session module, which knows whether somebody was logged in.
 */
let onSessionLost: () => void = () => {};

export function whenSessionIsLost(handler: () => void): void {
	onSessionLost = handler;
}

const sessionMiddleware: Middleware = {
	onResponse({ response }) {
		if (response.status === 401) onSessionLost();
	}
};

export function createApi(
	baseUrl: string = globalThis.location?.origin ?? '',
	fetcher: typeof fetch | undefined = transport
): Client<paths> {
	const client = createClient<paths>({ baseUrl, fetch: fetcher });
	client.use(loggingMiddleware(), sessionMiddleware);
	return client;
}

export const api = createApi();

/** Await an API call and return its data, or throw an {@link ApiError}. */
export async function call<T>(
	request: Promise<{ data?: T; error?: unknown; response: Response }>
): Promise<T> {
	const { data, error, response } = await request;
	if (!response.ok) throw new ApiError(response.status, detail(error, response));
	return data as T;
}

/** URL of the original file of a document. */
export function fileUrl(documentId: number): string {
	return apiUrl(`/api/v1/documents/${documentId}/file`);
}
