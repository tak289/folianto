import { readFileSync } from 'node:fs';
import sqlite3InitModule, { type Sqlite3Static } from '@sqlite.org/sqlite-wasm';
import { beforeAll, beforeEach, describe, expect, test } from 'vitest';
import { createApi, type User } from '#lib/api/client.ts';
import { DemoDatabase } from './database.ts';
import { DEMO_PASSWORD, LIBRARIES, USERS } from './seed.ts';
import { DemoServer } from './demo-api.ts';

let sqlite: Sqlite3Static;
let content: Uint8Array;
let db: DemoDatabase;
let server: DemoServer;
let api: ReturnType<typeof createApi>;

beforeAll(async () => {
	sqlite = await sqlite3InitModule();
	const files = new sqlite.oo1.DB(':memory:');
	files.exec(readFileSync(new URL('../../../demo/content.sql', import.meta.url), 'utf8'));
	files.exec(`
		INSERT INTO files (path, size, modified, status, page_count, title, metadata_title, author,
			language, error) VALUES
		('/srv/documents/history/speech.pdf', 10, '2026-01-01T00:00:00Z', 'indexed', 2, 'Speech',
			'Speech', 'Lincoln', 'en', NULL),
		('/srv/documents/literature/haus.pdf', 20, '2026-01-01T00:00:00Z', 'indexed', 1, 'haus',
			NULL, NULL, 'de', NULL),
		('/srv/documents/science/light.pdf', 30, '2026-01-01T00:00:00Z', 'indexed', 1, 'light',
			NULL, NULL, 'en', NULL),
		('/srv/documents/household/bill.pdf', 30, '2026-01-01T00:00:00Z', 'indexed', 1, 'bill',
			NULL, NULL, 'en', NULL),
		('/srv/documents/special/broken.pdf', 5, '2026-01-01T00:00:00Z', 'failed', NULL, 'broken',
			NULL, NULL, NULL, 'not a PDF'),
		('/srv/documents/philosophy/apology.pdf', 5, '2026-01-01T00:00:00Z', 'indexed', 1, 'apology',
			NULL, NULL, 'en', NULL);
		INSERT INTO pages (file_id, number, text) VALUES
			(1, 1, 'Four score and seven years ago'), (1, 2, 'a new nation, conceived in liberty'),
			(2, 1, 'Die Häuser der Nation'), (3, 1, 'The nation of light'), (4, 1, 'Pay this');
		INSERT INTO pages_fts (pages_fts) VALUES ('rebuild');
		INSERT INTO word_forms VALUES ('haus', 'de', 'haus'), ('häuser', 'de', 'haus');
	`);
	content = sqlite.capi.sqlite3_js_db_export(files);
	files.close();
});

beforeEach(async () => {
	db = new DemoDatabase(sqlite, content);
	server = new DemoServer(db, '1.2.3');
	await server.seed();
	api = createApi('http://demo.test', ((request: Request) =>
		server.handle(request)) as typeof fetch);
});

const login = (username: string, password = DEMO_PASSWORD) =>
	api.POST('/api/v1/session', { body: { username, password } });
const found = async (q: string, more = {}) => {
	const { data } = await api.GET('/api/v1/search', { params: { query: { q, ...more } } });
	return data!.hits.map((hit) => `${hit.document.title} ${hit.page}`);
};
const userId = async (name: string): Promise<number> => {
	const { data } = await api.GET('/api/v1/users');
	return (data as User[]).find((user) => user.username === name)!.id;
};

describe('session', () => {
	test('needs no setup, and a login for everything else', async () => {
		expect((await api.GET('/api/v1/setup')).data).toEqual({ setup_required: false });
		expect((await api.GET('/api/v1/health')).data).toEqual({ status: 'ok' });
		for (const path of ['/session', '/info', '/libraries', '/documents', '/users'] as const) {
			expect((await api.GET(`/api/v1${path}`)).response.status).toBe(401);
		}
		expect(server.fileOf(1)).toBeNull();
	});

	test.each(USERS)('$username can log in and out', async ({ username, is_admin }) => {
		const { data } = await login(username);
		expect(data).toMatchObject({ username, is_admin, source: 'local', theme: 'system' });
		expect((await api.DELETE('/api/v1/session')).response.status).toBe(204);
		expect((await api.GET('/api/v1/session')).response.status).toBe(401);
	});

	test('refuses wrong passwords and unknown users', async () => {
		expect((await login('admin', 'wrong')).error).toEqual({
			detail: 'wrong username or password'
		});
		expect((await login('nobody')).response.status).toBe(401);
	});

	test('changes the password and the theme', async () => {
		await login('anna');
		const preferences = { body: { theme: 'dark' as const } };
		expect((await api.PUT('/api/v1/session/preferences', preferences)).data?.theme).toBe(
			'dark'
		);
		const change = (current_password: string, new_password: string) =>
			api.PUT('/api/v1/session/password', {
				body: { current_password, new_password, revoke_tokens: true }
			});
		expect((await change('wrong', 'new-password')).response.status).toBe(400);
		expect((await change(DEMO_PASSWORD, 'short')).response.status).toBe(422);
		expect((await change(DEMO_PASSWORD, 'new-password')).response.status).toBe(204);
		expect((await api.GET('/api/v1/session')).response.status).toBe(401);
		expect((await login('anna')).response.status).toBe(401);
		expect((await login('anna', 'new-password')).data?.theme).toBe('dark');
	});

	test('explains that there are no tokens', async () => {
		await login('anna');
		expect((await api.GET('/api/v1/session/tokens')).data).toEqual([]);
		const { response, error } = await api.POST('/api/v1/session/tokens', {
			body: { name: 'x', scopes: ['documents:read'], expires_days: 1 }
		});
		expect(response.status).toBe(501);
		expect(error).toMatchObject({ detail: expect.stringContaining('no server') });
	});
});

describe('reading', () => {
	test('users see only the libraries of their groups', async () => {
		await login('guest');
		const { data } = await api.GET('/api/v1/libraries');
		expect(data?.map((library) => library.name)).toEqual(['Law and history', 'Literature']);
		expect(data?.[0]).toMatchObject({ document_count: 1, folders: null, groups: null });
		expect(await found('nation')).toEqual(expect.arrayContaining(['Speech 2', 'haus 1']));
		expect(await found('light')).toEqual([]);
		expect((await api.GET('/api/v1/info')).data).toMatchObject({
			version: '1.2.3 (demo)',
			database: expect.stringMatching(/^SQLite 3\./),
			documents: 2
		});
	});

	test('a document of another library does not exist', async () => {
		await login('admin');
		const all = (await api.GET('/api/v1/documents')).data!;
		expect(all.total).toBe(LIBRARIES.length);
		const light = all.items.find((item) => item.title === 'light')!.id;
		const get = () =>
			api.GET('/api/v1/documents/{document_id}', {
				params: { path: { document_id: light } }
			});
		expect((await get()).data).toMatchObject({ path: 'light.pdf', library_name: 'Science' });
		expect(server.fileOf(light)?.path).toBe('/srv/documents/science/light.pdf');
		await login('guest');
		expect((await get()).response.status).toBe(404);
		expect(server.fileOf(light)).toBeNull();
	});

	test('lists documents by library, status, text and page', async () => {
		await login('admin');
		const list = async (query: object) =>
			(await api.GET('/api/v1/documents', { params: { query } })).data!;
		expect((await list({ status: 'failed' })).items[0]).toMatchObject({ error: 'not a PDF' });
		expect((await list({ q: 'LINCOLN' })).items[0].title).toBe('Speech');
		expect((await list({ q: 'srv' })).total).toBe(0);
		const page = await list({ limit: 2, offset: 5 });
		expect([page.items.length, page.total]).toEqual([1, 6]);
	});

	test('searches forms of words, phrases and languages', async () => {
		await login('admin');
		expect(await found('haus')).toEqual(['haus 1']);
		expect(await found('"new nation"')).toEqual(['Speech 2']);
		expect(await found('nation -light -new')).toEqual(['haus 1']);
		expect(await found('nation', { language: 'de' })).toEqual(['haus 1']);
		expect(await found('nation', { limit: 1, offset: 3 })).toEqual([]);
		expect(await found('***')).toEqual([]);
		const { data } = await api.GET('/api/v1/search', { params: { query: { q: 'liberty' } } });
		expect(data?.hits[0].snippet).toBe('a new nation, conceived in \u0002liberty\u0003');
		const semantic = { params: { query: { q: 'x', mode: 'semantic' as const } } };
		expect((await api.GET('/api/v1/search', semantic)).response.status).toBe(400);
	});

	test('searches one library', async () => {
		await login('admin');
		const libraries = (await api.GET('/api/v1/libraries')).data!;
		const id = libraries.find((library) => library.name === 'Science')!.id;
		expect(await found('nation', { library_id: id })).toEqual(['light 1']);
	});
});

describe('administration', () => {
	test('is only for administrators', async () => {
		await login('anna');
		for (const path of ['/users', '/groups', '/backups'] as const) {
			expect((await api.GET(`/api/v1${path}`)).response.status).toBe(403);
		}
	});

	test('creates, changes and deletes users', async () => {
		await login('admin');
		const groups = (await api.GET('/api/v1/groups')).data!;
		const create = (username: string, group_ids: number[] = [], password = 'a-password') =>
			api.POST('/api/v1/users', {
				body: { username, password, group_ids, display_name: '', is_admin: false }
			});
		const { data: carl } = await create('Carl', [groups[0].id]);
		expect(carl).toMatchObject({ username: 'carl', display_name: 'carl' });
		expect(carl?.groups).toEqual([{ id: groups[0].id, name: groups[0].name }]);
		expect((await create('carl')).response.status).toBe(409);
		expect((await create('not valid')).response.status).toBe(422);
		expect((await create('x', [], 'short')).response.status).toBe(422);
		expect((await create('x', [99])).response.status).toBe(422);

		const update = (user_id: number, body: object) =>
			api.PATCH('/api/v1/users/{user_id}', { params: { path: { user_id } }, body });
		const changed = await update(carl!.id, {
			group_ids: [],
			is_active: false,
			display_name: 'Carl C.'
		});
		expect(changed.data).toMatchObject({ groups: [], is_active: false });
		expect((await login('carl', 'a-password')).response.status).toBe(401);
		await update(carl!.id, { is_active: true, password: 'other-password' });
		const admin = await userId('admin');
		expect((await update(admin, { is_admin: false })).response.status).toBe(409);
		expect((await update(99, {})).response.status).toBe(404);

		const remove = (user_id: number) =>
			api.DELETE('/api/v1/users/{user_id}', { params: { path: { user_id } } });
		expect((await remove(admin)).response.status).toBe(409);
		expect((await login('carl', 'other-password')).response.status).toBe(200);
		await login('admin');
		expect((await remove(carl!.id)).response.status).toBe(204);
		expect((await remove(carl!.id)).response.status).toBe(404);
	});

	test('creates and deletes groups', async () => {
		await login('admin');
		const body = { name: 'staff', description: '' };
		const { data } = await api.POST('/api/v1/groups', { body });
		expect(data).toMatchObject(body);
		expect((await api.POST('/api/v1/groups', { body })).response.status).toBe(409);
		const params = { params: { path: { group_id: data!.id } } };
		expect((await api.DELETE('/api/v1/groups/{group_id}', params)).response.status).toBe(204);
		expect((await api.DELETE('/api/v1/groups/{group_id}', params)).response.status).toBe(404);
	});

	test('manages libraries on the made-up disk', async () => {
		await login('admin');
		const create = (name: string, folders: string[], group_ids: number[] = []) =>
			api.POST('/api/v1/libraries', {
				body: { name, folders, group_ids, description: '' }
			});
		const { data: all } = await create('All', ['/srv/documents/']);
		expect(all).toMatchObject({ document_count: 6, folders: [{ path: '/srv/documents' }] });
		const paths = (await api.GET('/api/v1/documents', {
			params: { query: { library_id: all!.id } }
		}))!.data!.items.map((item) => item.path);
		expect(paths).toContain('history/speech.pdf');
		expect((await create('All', ['/srv/documents'])).response.status).toBe(409);
		expect((await create('B', ['srv'])).response.status).toBe(409);
		expect((await create('B', ['/home'])).error).toMatchObject({
			detail: expect.stringContaining("does not exist: '/home'")
		});
		expect((await create('B', [])).response.status).toBe(409);
		expect((await create('B', ['/srv/documents'], [99])).response.status).toBe(409);

		const path = { params: { path: { library_id: all!.id } } };
		const body = {
			name: 'Some',
			description: 'd',
			group_ids: [],
			folders: ['/srv/documents/science']
		};
		expect(
			(await api.PUT('/api/v1/libraries/{library_id}', { ...path, body })).data
		).toMatchObject({
			name: 'Some',
			document_count: 1
		});
		expect((await api.POST('/api/v1/libraries/{library_id}/scan', path)).data).toEqual({
			queued: true
		});
		const remove = () => api.DELETE('/api/v1/libraries/{library_id}', path);
		expect((await remove()).response.status).toBe(204);
		expect((await remove()).response.status).toBe(404);
	});

	test('keeps the backup schedule, but makes no backups', async () => {
		await login('admin');
		const { data } = await api.GET('/api/v1/backups');
		expect(data).toMatchObject({ backups: [], schedule: { enabled: false } });
		const body = { ...data!.schedule, enabled: true };
		await api.PUT('/api/v1/backups/schedule', { body });
		expect((await api.GET('/api/v1/backups')).data?.schedule).toEqual(body);
		expect((await api.POST('/api/v1/backups')).response.status).toBe(501);
	});
});

test('the saved data continues where the visitor stopped', async () => {
	await login('admin');
	await api.POST('/api/v1/groups', { body: { name: 'mine', description: '' } });
	const copy = new DemoDatabase(sqlite, content);
	copy.restore(db.save());
	server = new DemoServer(copy, '1.2.3');
	const { data } = await api.GET('/api/v1/groups');
	expect(data?.map((group) => group.name)).toContain('mine');
	expect(await found('nation')).toHaveLength(3);
});

test('unknown addresses and programming errors', async () => {
	const ask = (method: string) =>
		server.handle(new Request('http://demo.test/api/v1/nothing', { method }));
	expect((await ask('GET')).status).toBe(404);
	const broken = new Request('http://demo.test/api/v1/session', { method: 'POST', body: '{' });
	await expect(server.handle(broken)).rejects.toThrow(SyntaxError);
});
