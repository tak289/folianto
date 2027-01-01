/**
 * The demo's API: answers the requests of the web interface in the browser, with the same
 * addresses, bodies and access rules as the server in `backend/src/folianto/api/v1/`.
 */

import type { components } from '#lib/api/schema.d.ts';
import type { DemoDatabase } from './database.ts';
import { hashPassword, verifyPassword } from './passwords.ts';
import { ftsQuery, MATCH_END, MATCH_START, tidySnippet } from './query.ts';
import { DEMO_PASSWORD, GROUPS, LIBRARIES, USERS } from './seed.ts';

type Schemas = components['schemas'];
type User = Schemas['UserOut'];
type DocumentInfo = Schemas['DocumentOut'];

const MIN_PASSWORD_LENGTH = 8;
const USERNAME = /^[A-Za-z0-9._@-]{1,64}$/;

/** An error the interface shows, like FastAPI's HTTPException. */
class Problem extends Error {
	constructor(
		readonly status: number,
		message: string
	) {
		super(message);
	}
}

const notInDemo = (what: string) => new Problem(501, `${what} in this demo; it has no server.`);

interface Context {
	id: number;
	query: URLSearchParams;
	// The bodies are typed by the routes that read them; the interface sends valid ones.
	// eslint-disable-next-line @typescript-eslint/no-explicit-any
	body: any;
}
type Handler = (context: Context) => unknown;

interface DocumentRow {
	id: number;
	library_id: number;
	library_name: string;
	folder: string;
	path: string;
	title: string;
	metadata_title: string | null;
	author: string | null;
	page_count: number | null;
	size: number;
	modified: string;
	language: string | null;
	status: DocumentInfo['status'];
	needs_ocr: number;
	text_source: DocumentInfo['text_source'];
	error: string | null;
	indexed_at: string;
}

const DOCUMENTS = `
	FROM documents d
	JOIN library_folders f ON f.id = d.folder_id
	JOIN libraries l ON l.id = f.library_id
	JOIN content.files c ON c.id = d.file_id
`;
const DOCUMENT_COLUMNS = `
	d.id, l.id AS library_id, l.name AS library_name, f.path AS folder, c.path, c.title,
	c.metadata_title, c.author, c.page_count, c.size, c.modified, c.language, c.status,
	c.needs_ocr, c.text_source, c.error, d.indexed_at
`;
/** Placeholders for a list of ids. */
const marks = (ids: number[]): string => `(${ids.map(() => '?').join(', ')})`;

export class DemoServer {
	readonly #db: DemoDatabase;
	readonly #version: string;
	readonly #routes: [string, RegExp, Handler][];

	constructor(db: DemoDatabase, version: string) {
		this.#db = db;
		this.#version = version;
		const route = (
			method: string,
			path: string,
			handler: Handler
		): [string, RegExp, Handler] => [
			method,
			new RegExp(`^/api/v1${path.replace('{id}', '(\\d+)')}$`),
			handler
		];
		this.#routes = [
			route('GET', '/health', () => ({ status: 'ok' })),
			route('GET', '/setup', () => ({ setup_required: false })),
			route('GET', '/info', () => this.#info()),
			route('POST', '/session', ({ body }) => this.#login(body)),
			route('GET', '/session', () => this.#user()),
			route('DELETE', '/session', () => this.#db.run('DELETE FROM session')),
			route('PUT', '/session/password', ({ body }) => this.#changePassword(body)),
			route('PUT', '/session/preferences', ({ body }) => this.#preferences(body)),
			route('GET', '/session/tokens', () => (this.#user(), [])),
			route('POST', '/session/tokens', () => {
				this.#user();
				throw notInDemo('Agents cannot connect');
			}),
			route('GET', '/users', () => (this.#admin(), this.#users())),
			route('POST', '/users', ({ body }) => this.#createUser(body)),
			route('PATCH', '/users/{id}', ({ id, body }) => this.#updateUser(id, body)),
			route('DELETE', '/users/{id}', ({ id }) => this.#deleteUser(id)),
			route('GET', '/groups', () => {
				this.#admin();
				return this.#db.all('SELECT id, name, description FROM groups ORDER BY name');
			}),
			route('POST', '/groups', ({ body }) => this.#createGroup(body)),
			route('DELETE', '/groups/{id}', ({ id }) => {
				this.#admin();
				this.#mustExist('groups', id, 'group');
				this.#db.run('DELETE FROM groups WHERE id = ?', id);
			}),
			route('GET', '/libraries', () => this.#libraries()),
			route('POST', '/libraries', ({ body }) => this.#saveLibrary(null, body)),
			route('PUT', '/libraries/{id}', ({ id, body }) => this.#saveLibrary(id, body)),
			route('DELETE', '/libraries/{id}', ({ id }) => {
				this.#admin();
				this.#mustExist('libraries', id, 'library');
				this.#db.run('DELETE FROM libraries WHERE id = ?', id);
			}),
			route('POST', '/libraries/{id}/scan', ({ id }) => {
				this.#admin();
				this.#mustExist('libraries', id, 'library');
				this.#scan(id);
				return { queued: true };
			}),
			route('GET', '/documents', ({ query }) => this.#documents(query)),
			route('GET', '/documents/{id}', ({ id }) => this.#document(id)),
			route('GET', '/search', ({ query }) => this.#search(query)),
			route('GET', '/backups', () => this.#backups()),
			route('PUT', '/backups/schedule', ({ body }) => {
				this.#admin();
				this.#db.run(
					"INSERT OR REPLACE INTO app_state VALUES ('backup_schedule', ?)",
					JSON.stringify(body)
				);
				return body;
			}),
			route('POST', '/backups', () => {
				this.#admin();
				throw notInDemo('Backups cannot be made');
			})
		];
	}

	/** Fill an empty database with the users and libraries of the demo. */
	async seed(): Promise<void> {
		for (const group of GROUPS) {
			this.#db.insert(
				'INSERT INTO groups (name, description) VALUES (?, ?)',
				group.name,
				group.description
			);
		}
		for (const user of USERS) {
			const id = this.#db.insert(
				'INSERT INTO users (username, display_name, password_hash, is_admin) VALUES (?, ?, ?, ?)',
				user.username,
				user.display_name,
				await hashPassword(DEMO_PASSWORD),
				Number(user.is_admin)
			);
			this.#setGroups('user', id, this.#groupIds(user.groups));
		}
		for (const { groups, ...library } of LIBRARIES) {
			this.#storeLibrary(null, { ...library, group_ids: this.#groupIds(groups) });
		}
	}

	/** Answer a request of the web interface. */
	async handle(request: Request): Promise<Response> {
		const url = new URL(request.url);
		for (const [method, pattern, handler] of this.#routes) {
			const match = method === request.method ? pattern.exec(url.pathname) : null;
			if (!match) continue;
			try {
				const text = await request.text();
				const body = text ? JSON.parse(text) : undefined;
				const result = await handler({
					id: Number(match[1]),
					query: url.searchParams,
					body
				});
				return result === undefined
					? new Response(null, { status: 204 })
					: Response.json(result);
			} catch (error) {
				if (!(error instanceof Problem)) throw error;
				return Response.json({ detail: error.message }, { status: error.status });
			}
		}
		return Response.json({ detail: 'Not Found' }, { status: 404 });
	}

	/** The file behind a document the logged-in user may read: its id and path; else null. */
	fileOf(documentId: number): { id: number; path: string } | null {
		const user = this.#currentUser();
		const file = this.#db.first<{ id: number; path: string; library_id: number }>(
			`SELECT c.id, c.path, l.id AS library_id ${DOCUMENTS} WHERE d.id = ?`,
			documentId
		);
		if (!user || !file || !this.#readable(user).includes(file.library_id)) return null;
		return { id: file.id, path: file.path };
	}

	// --- Access ---------------------------------------------------------------------------

	#users(where = '', ...values: (string | number)[]): User[] {
		return this.#db
			.all<{
				id: number;
				username: string;
				display_name: string;
				is_admin: number;
				is_active: number;
				theme: User['theme'];
			}>(
				`SELECT id, username, display_name, is_admin, is_active, theme
				 FROM users ${where} ORDER BY username`,
				...values
			)
			.map((row) => ({
				...row,
				source: 'local',
				is_admin: Boolean(row.is_admin),
				is_active: Boolean(row.is_active),
				oauth_login: false,
				oauth_identity: null,
				groups: this.#groupsOf('user', row.id)
			}));
	}

	#currentUser(): User | undefined {
		return this.#users('WHERE is_active AND id IN (SELECT user_id FROM session)')[0];
	}

	#user(): User {
		const user = this.#currentUser();
		if (!user) throw new Problem(401, 'not logged in');
		return user;
	}

	#admin(): User {
		const user = this.#user();
		if (!user.is_admin) throw new Problem(403, 'administrators only');
		return user;
	}

	/** The ids of the libraries the user may read (all of them for administrators). */
	#readable(user: User): number[] {
		const rows = user.is_admin
			? this.#db.all<{ id: number }>('SELECT id FROM libraries')
			: this.#db.all<{ id: number }>(
					`SELECT DISTINCT lg.library_id AS id FROM library_groups lg
					 JOIN user_groups ug ON ug.group_id = lg.group_id WHERE ug.user_id = ?`,
					user.id
				);
		return rows.map((row) => row.id);
	}

	/** The readable libraries, or only the one the request asks for. */
	#scope(query: URLSearchParams): number[] {
		const ids = this.#readable(this.#user());
		const library = query.get('library_id');
		return library === null ? ids : ids.filter((id) => id === Number(library));
	}

	#mustExist(table: 'users' | 'groups' | 'libraries', id: number, name: string): void {
		if (!this.#db.first(`SELECT id FROM ${table} WHERE id = ?`, id)) {
			throw new Problem(404, `${name} not found`);
		}
	}

	// --- Session --------------------------------------------------------------------------

	async #login({ username, password }: Schemas['LoginRequest']): Promise<User> {
		const name = username.trim().toLowerCase();
		const stored = this.#db.first<{ id: number; password_hash: string }>(
			'SELECT id, password_hash FROM users WHERE username = ? AND is_active',
			name
		);
		if (!stored || !(await verifyPassword(stored.password_hash, password))) {
			throw new Problem(401, 'wrong username or password');
		}
		this.#db.run('DELETE FROM session');
		this.#db.run('INSERT INTO session VALUES (?)', stored.id);
		return this.#user();
	}

	async #changePassword(body: Schemas['PasswordChange']): Promise<void> {
		const user = this.#user();
		const stored = this.#db.first<{ password_hash: string }>(
			'SELECT password_hash FROM users WHERE id = ?',
			user.id
		);
		if (!stored || !(await verifyPassword(stored.password_hash, body.current_password))) {
			throw new Problem(400, 'current password is wrong');
		}
		await this.#setPassword(user.id, body.new_password);
	}

	async #setPassword(userId: number, password: string): Promise<void> {
		checkPassword(password);
		const hash = await hashPassword(password);
		this.#db.run('UPDATE users SET password_hash = ? WHERE id = ?', hash, userId);
		this.#db.run('DELETE FROM session WHERE user_id = ?', userId);
	}

	#preferences({ theme }: Schemas['Preferences']): User {
		this.#db.run('UPDATE users SET theme = ? WHERE id = ?', theme, this.#user().id);
		return this.#user();
	}

	#info(): Schemas['SystemInfo'] {
		const ids = this.#readable(this.#user());
		return {
			version: `${this.#version} (demo)`,
			database: `SQLite ${this.#db.first<{ v: string }>('SELECT sqlite_version() AS v')?.v}`,
			ldap_enabled: false,
			oauth_enabled: false,
			documents: this.#count(`WHERE l.id IN ${marks(ids)}`, ids),
			documents_pending: 0
		};
	}

	// --- Users and groups -----------------------------------------------------------------

	#groupIds(names: string[]): number[] {
		return names.map((name) =>
			Number(this.#db.first<{ id: number }>('SELECT id FROM groups WHERE name = ?', name)?.id)
		);
	}

	#groupsOf(kind: 'user' | 'library', id: number): Schemas['GroupRef'][] {
		return this.#db.all(
			`SELECT g.id, g.name FROM groups g JOIN ${kind}_groups m ON m.group_id = g.id
			 WHERE m.${kind}_id = ? ORDER BY g.name`,
			id
		);
	}

	#checkGroups(ids: number[], status: number): void {
		for (const id of ids) {
			if (!this.#db.first('SELECT id FROM groups WHERE id = ?', id)) {
				throw new Problem(status, 'unknown group');
			}
		}
	}

	#setGroups(kind: 'user' | 'library', id: number, groupIds: number[]): void {
		this.#db.run(`DELETE FROM ${kind}_groups WHERE ${kind}_id = ?`, id);
		for (const groupId of new Set(groupIds)) {
			this.#db.run(`INSERT INTO ${kind}_groups VALUES (?, ?)`, id, groupId);
		}
	}

	async #createUser(body: Schemas['UserCreate']): Promise<User> {
		this.#admin();
		const username = body.username.trim().toLowerCase();
		if (!USERNAME.test(username)) throw new Problem(422, 'username: not a valid user name');
		checkPassword(body.password);
		const groups = body.group_ids ?? [];
		this.#checkGroups(groups, 422);
		const hash = await hashPassword(body.password);
		if (this.#users('WHERE username = ?', username).length > 0) {
			throw new Problem(409, `user '${username}' already exists`);
		}
		const id = this.#db.insert(
			'INSERT INTO users (username, display_name, password_hash, is_admin) VALUES (?, ?, ?, ?)',
			username,
			body.display_name || username,
			hash,
			Number(body.is_admin ?? false)
		);
		this.#setGroups('user', id, groups);
		return this.#users('WHERE id = ?', id)[0];
	}

	async #updateUser(id: number, body: Schemas['UserUpdate']): Promise<User> {
		const admin = this.#admin();
		this.#mustExist('users', id, 'user');
		if (id === admin.id && (body.is_admin === false || body.is_active === false)) {
			throw new Problem(409, 'you cannot demote or disable yourself');
		}
		if (body.group_ids) this.#checkGroups(body.group_ids, 422);
		if (body.password) await this.#setPassword(id, body.password);
		for (const column of ['display_name', 'is_admin', 'is_active'] as const) {
			const value = body[column];
			if (value === undefined || value === null) continue;
			const stored = typeof value === 'boolean' ? Number(value) : value;
			this.#db.run(`UPDATE users SET ${column} = ? WHERE id = ?`, stored, id);
		}
		if (body.group_ids) this.#setGroups('user', id, body.group_ids);
		return this.#users('WHERE id = ?', id)[0];
	}

	#deleteUser(id: number): void {
		const admin = this.#admin();
		this.#mustExist('users', id, 'user');
		if (id === admin.id) throw new Problem(409, 'you cannot delete yourself');
		this.#db.run('DELETE FROM users WHERE id = ?', id);
	}

	#createGroup({ name, description }: Schemas['GroupIn']): Schemas['GroupOut'] {
		this.#admin();
		if (this.#db.first('SELECT id FROM groups WHERE name = ?', name)) {
			throw new Problem(409, `group '${name}' already exists`);
		}
		const text = description ?? '';
		const id = this.#db.insert(
			'INSERT INTO groups (name, description) VALUES (?, ?)',
			name,
			text
		);
		return { id, name, description: text };
	}

	// --- Libraries ------------------------------------------------------------------------

	#libraries(): Schemas['LibraryOut'][] {
		const user = this.#user();
		const ids = this.#readable(user);
		return this.#db
			.all<{ id: number; name: string; description: string }>(
				`SELECT id, name, description FROM libraries WHERE id IN ${marks(ids)} ORDER BY name`,
				...ids
			)
			.map((library) => this.#libraryOut(library, user.is_admin));
	}

	#libraryOut(
		library: { id: number; name: string; description: string },
		admin: boolean
	): Schemas['LibraryOut'] {
		const folders = () =>
			this.#db
				.all<{ path: string; last_scan_at: string }>(
					`SELECT path, last_scan_at FROM library_folders WHERE library_id = ? ORDER BY path`,
					library.id
				)
				.map((f) => ({ ...f, scan_problem: null, scan_needs_confirmation: false }));
		return {
			...library,
			kind: 'folders',
			document_count: this.#count('WHERE l.id = ?', [library.id]),
			folders: admin ? folders() : null,
			groups: admin ? this.#groupsOf('library', library.id) : null
		};
	}

	#saveLibrary(id: number | null, body: Schemas['LibraryIn']): Schemas['LibraryOut'] {
		this.#admin();
		if (id !== null) this.#mustExist('libraries', id, 'library');
		const saved = this.#db.transaction(() => this.#storeLibrary(id, body));
		return this.#libraryOut(
			this.#db.first('SELECT id, name, description FROM libraries WHERE id = ?', saved)!,
			true
		);
	}

	#storeLibrary(id: number | null, body: Schemas['LibraryIn']): number {
		const name = body.name.trim();
		const duplicate = this.#db.first<{ id: number }>(
			'SELECT id FROM libraries WHERE name = ?',
			name
		);
		if (duplicate && duplicate.id !== id) {
			throw new Problem(409, `library '${name}' already exists`);
		}
		const folders = [...new Set(body.folders.map((path) => this.#folder(path)))];
		if (folders.length === 0) throw new Problem(409, 'a library needs at least one folder');
		const groups = body.group_ids ?? [];
		this.#checkGroups(groups, 409);
		const description = body.description ?? '';
		if (id === null) {
			id = this.#db.insert(
				'INSERT INTO libraries (name, description) VALUES (?, ?)',
				name,
				description
			);
		} else {
			this.#db.run(
				'UPDATE libraries SET name = ?, description = ? WHERE id = ?',
				name,
				description,
				id
			);
		}
		this.#setGroups('library', id, groups);
		this.#db.run(
			`DELETE FROM library_folders WHERE library_id = ?
			 AND path NOT IN (SELECT value FROM json_each(?))`,
			id,
			JSON.stringify(folders)
		);
		for (const path of folders) {
			this.#db.run(
				'INSERT OR IGNORE INTO library_folders (library_id, path) VALUES (?, ?)',
				id,
				path
			);
		}
		this.#scan(id);
		return id;
	}

	/** The normalised path of a folder that exists on the demo's made-up disk. */
	#folder(path: string): string {
		if (!path.startsWith('/'))
			throw new Problem(409, `folder must be an absolute path: '${path}'`);
		const normalized = `/${path.split('/').filter(Boolean).join('/')}`;
		if (!this.#db.first('SELECT id FROM content.files WHERE path GLOB ?', `${normalized}/*`)) {
			throw new Problem(
				409,
				`folder does not exist: '${normalized}' (the demo has /srv/documents and its folders)`
			);
		}
		return normalized;
	}

	/** Add the files in the library's folders that are not in it yet. */
	#scan(libraryId: number): void {
		const now = new Date().toISOString();
		this.#db.run(
			`INSERT OR IGNORE INTO documents (folder_id, file_id, indexed_at)
			 SELECT f.id, c.id, ? FROM library_folders f
			 JOIN content.files c ON c.path GLOB f.path || '/*'
			 WHERE f.library_id = ? ORDER BY c.path`,
			now,
			libraryId
		);
		this.#db.run(
			'UPDATE library_folders SET last_scan_at = ? WHERE library_id = ?',
			now,
			libraryId
		);
	}

	// --- Documents and search -------------------------------------------------------------

	#count(where: string, values: (string | number)[]): number {
		const row = this.#db.first<{ n: number }>(
			`SELECT count(*) AS n ${DOCUMENTS} ${where}`,
			...values
		);
		return row?.n ?? 0;
	}

	#documents(query: URLSearchParams): Schemas['DocumentPage'] {
		const ids = this.#scope(query);
		const conditions = [`l.id IN ${marks(ids)}`];
		const values: (string | number)[] = [...ids];
		const status = query.get('status');
		if (status) {
			conditions.push('c.status = ?');
			values.push(status);
		}
		const text = query.get('q')?.trim().toLowerCase();
		if (text) {
			conditions.push(
				`instr(lower(substr(c.path, length(f.path) + 2) || char(10)
				 || ifnull(c.metadata_title, '') || char(10) || ifnull(c.author, '')), ?) > 0`
			);
			values.push(text);
		}
		const where = `WHERE ${conditions.join(' AND ')}`;
		const rows = this.#db.all<DocumentRow>(
			`SELECT ${DOCUMENT_COLUMNS} ${DOCUMENTS} ${where} ORDER BY l.name, c.path LIMIT ? OFFSET ?`,
			...values,
			Number(query.get('limit') ?? 100),
			Number(query.get('offset') ?? 0)
		);
		return { items: rows.map(documentOut), total: this.#count(where, values) };
	}

	#document(id: number): DocumentInfo {
		const readable = this.#readable(this.#user());
		const row = this.#db.first<DocumentRow>(
			`SELECT ${DOCUMENT_COLUMNS} ${DOCUMENTS} WHERE d.id = ?`,
			id
		);
		if (!row || !readable.includes(row.library_id)) {
			throw new Problem(404, 'document not found');
		}
		return documentOut(row);
	}

	/** Other forms of a word in the documents ("house" → "houses"), prepared with the texts. */
	#forms(word: string): string[] {
		return this.#db
			.all<{ word: string }>(
				`SELECT DISTINCT other.word FROM content.word_forms own
				 JOIN content.word_forms other USING (language, stem) WHERE own.word = ?`,
				word
			)
			.map((row) => row.word);
	}

	#search(query: URLSearchParams): Schemas['SearchResult'] {
		const q = query.get('q') ?? '';
		const ids = this.#scope(query);
		if (['semantic', 'hybrid'].includes(query.get('mode') ?? '')) {
			throw new Problem(400, 'semantic search is not configured');
		}
		const expression = ftsQuery(q, (word) => this.#forms(word));
		if (expression === null) return { query: q, hits: [] };
		const language = query.get('language');
		const rows = this.#db.all<DocumentRow & { page: number; rank: number; snippet: string }>(
			`SELECT ${DOCUMENT_COLUMNS}, p.number AS page, -t.rank AS rank,
			        snippet(pages_fts, 0, '${MATCH_START}', '${MATCH_END}', ' … ', 35) AS snippet
			 FROM content.pages_fts t
			 JOIN content.pages p ON p.id = t.rowid
			 JOIN content.files c ON c.id = p.file_id
			 JOIN documents d ON d.file_id = c.id
			 JOIN library_folders f ON f.id = d.folder_id
			 JOIN libraries l ON l.id = f.library_id
			 WHERE pages_fts MATCH ? AND l.id IN ${marks(ids)} AND (? IS NULL OR c.language = ?)
			 ORDER BY t.rank, d.id, p.number LIMIT ? OFFSET ?`,
			expression,
			...ids,
			language,
			language,
			Number(query.get('limit') ?? 50),
			Number(query.get('offset') ?? 0)
		);
		return {
			query: q,
			hits: rows.map((row) => ({
				document: documentOut(row),
				page: row.page,
				rank: row.rank,
				snippet: tidySnippet(row.snippet),
				match: 'text'
			}))
		};
	}

	#backups(): Schemas['BackupOverview'] {
		this.#admin();
		const saved = this.#db.first<{ value: string }>(
			"SELECT value FROM app_state WHERE key = 'backup_schedule'"
		);
		return {
			directory: '/var/backups/folianto',
			schedule: saved
				? (JSON.parse(saved.value) as Schemas['BackupSchedule'])
				: {
						enabled: false,
						frequency: 'daily',
						time: '02:30',
						weekday: 6,
						timezone: 'UTC',
						keep: 7
					},
			running: false,
			last_attempt: null,
			last_success: null,
			last_error: null,
			backups: []
		};
	}
}

function checkPassword(password: string): void {
	if (password.length < MIN_PASSWORD_LENGTH) {
		throw new Problem(422, `password: at least ${MIN_PASSWORD_LENGTH} characters`);
	}
}

function documentOut({ folder, path, needs_ocr, ...row }: DocumentRow): DocumentInfo {
	return {
		id: row.id,
		library_id: row.library_id,
		library_name: row.library_name,
		path: path.slice(folder.length + 1),
		title: row.title,
		metadata_title: row.metadata_title,
		author: row.author,
		page_count: row.page_count,
		size: row.size,
		modified: row.modified,
		language: row.language,
		status: row.status,
		needs_ocr: Boolean(needs_ocr),
		text_source: row.text_source,
		error: row.error,
		indexed_at: row.indexed_at
	};
}
