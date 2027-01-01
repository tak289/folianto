/**
 * The demo's database: SQLite, running in the browser.
 *
 * Two databases are open on one connection. `content` comes with the demo and never changes: it
 * stands for the files on a server's disk, with their text already extracted. `main` holds what
 * belongs to the visitor (users, groups, libraries, documents) and is small enough to be kept in
 * the browser's local storage after every change.
 */

import type { Database, SqlValue, Sqlite3Static } from '@sqlite.org/sqlite-wasm';

const SCHEMA = `
CREATE TABLE app_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE users (
	id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE, display_name TEXT NOT NULL,
	password_hash TEXT NOT NULL, is_admin INTEGER NOT NULL, is_active INTEGER NOT NULL DEFAULT 1,
	theme TEXT NOT NULL DEFAULT 'system'
);
CREATE TABLE groups (
	id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, description TEXT NOT NULL
);
CREATE TABLE user_groups (
	user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE,
	group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE,
	PRIMARY KEY (user_id, group_id)
);
CREATE TABLE libraries (
	id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, description TEXT NOT NULL
);
CREATE TABLE library_groups (
	library_id INTEGER NOT NULL REFERENCES libraries ON DELETE CASCADE,
	group_id INTEGER NOT NULL REFERENCES groups ON DELETE CASCADE,
	PRIMARY KEY (library_id, group_id)
);
CREATE TABLE library_folders (
	id INTEGER PRIMARY KEY, library_id INTEGER NOT NULL REFERENCES libraries ON DELETE CASCADE,
	path TEXT NOT NULL, last_scan_at TEXT, UNIQUE (library_id, path)
);
CREATE TABLE documents (
	id INTEGER PRIMARY KEY, folder_id INTEGER NOT NULL REFERENCES library_folders ON DELETE CASCADE,
	file_id INTEGER NOT NULL, indexed_at TEXT NOT NULL, UNIQUE (folder_id, file_id)
);
CREATE TABLE session (user_id INTEGER NOT NULL REFERENCES users ON DELETE CASCADE);
`;

export type Row = Record<string, SqlValue>;

export class DemoDatabase {
	readonly #sqlite: Sqlite3Static;
	readonly #content: Uint8Array;
	#db: Database;

	/** `content` is the database file that comes with the demo, `state` a visitor's saved one. */
	constructor(sqlite: Sqlite3Static, content: Uint8Array, state?: Uint8Array) {
		this.#sqlite = sqlite;
		this.#content = content;
		this.#db = this.#open(state);
	}

	#open(state?: Uint8Array): Database {
		const db = new this.#sqlite.oo1.DB(':memory:');
		if (state) this.#load(db, 'main', state);
		db.exec("ATTACH ':memory:' AS content");
		this.#load(db, 'content', this.#content);
		db.exec('PRAGMA foreign_keys = ON');
		if (!state) db.exec(SCHEMA);
		return db;
	}

	#load(db: Database, schema: string, bytes: Uint8Array): void {
		const { capi, wasm } = this.#sqlite;
		const memory = wasm.allocFromTypedArray(bytes);
		const code = capi.sqlite3_deserialize(
			db.pointer!,
			schema,
			memory,
			bytes.byteLength,
			bytes.byteLength,
			capi.SQLITE_DESERIALIZE_FREEONCLOSE | capi.SQLITE_DESERIALIZE_RESIZEABLE
		);
		db.checkRc(code);
	}

	/** Replace the visitor's data with a saved copy. */
	restore(state: Uint8Array): void {
		const db = this.#open(state);
		this.#db.close();
		this.#db = db;
	}

	/** The visitor's data, as the bytes of a database file. */
	save(): Uint8Array {
		return this.#sqlite.capi.sqlite3_js_db_export(this.#db, 'main');
	}

	all<T = Row>(sql: string, ...values: SqlValue[]): T[] {
		const bind = values.length > 0 ? values : undefined;
		return this.#db.exec({ sql, bind, rowMode: 'object', returnValue: 'resultRows' }) as T[];
	}

	first<T = Row>(sql: string, ...values: SqlValue[]): T | undefined {
		return this.all<T>(sql, ...values)[0];
	}

	run(sql: string, ...values: SqlValue[]): void {
		this.all(sql, ...values);
	}

	/** Insert a row and return its id. */
	insert(sql: string, ...values: SqlValue[]): number {
		this.run(sql, ...values);
		return Number(this.first<{ id: number }>('SELECT last_insert_rowid() AS id')?.id);
	}

	/** Run `action` completely or, if it fails, not at all. */
	transaction<T>(action: () => T): T {
		return this.#db.transaction(action);
	}
}
