/**
 * The demo's replacement for `src/lib/api/transport.ts` (see `vite.demo.config.ts`): requests
 * are answered in the browser, files come from the folder the demo is published in.
 */

import sqlite3InitModule from '@sqlite.org/sqlite-wasm';
import { mount } from 'svelte';
import { resolve } from '$app/paths';
import packageJson from '../../package.json';
import { DemoDatabase } from './database.ts';
import DemoPanel from './DemoPanel.svelte';
import { DemoServer } from './demo-api.ts';
import { StateStorage } from './storage.ts';

const DATA = `${resolve('/')}demo-data`;
const READS = ['GET', 'HEAD'];

let server: DemoServer | undefined;

interface Demo {
	server: DemoServer;
	db: DemoDatabase;
	storage: StateStorage;
}

async function load(name: string): Promise<Response> {
	const response = await fetch(`${DATA}/${name}`);
	if (!response.ok) throw new Error(`cannot load ${name} (${response.status})`);
	return response;
}

async function start(): Promise<Demo> {
	const { version } = (await (await load('version.json')).json()) as { version: string };
	const [sqlite, packed] = await Promise.all([
		sqlite3InitModule(),
		load(`content.sqlite.gz?${version}`)
	]);
	const unpacked = packed.body!.pipeThrough(new DecompressionStream('gzip'));
	const content = new Uint8Array(await new Response(unpacked).arrayBuffer());
	const storage = new StateStorage(localStorage, version);
	const saved = storage.read();
	const db = new DemoDatabase(sqlite, content, saved ?? undefined);
	server = new DemoServer(db, packageJson.version);
	if (!saved) {
		await server.seed();
		storage.write(db.save());
	}
	return { server, db, storage };
}

let started: Promise<Demo> | undefined;

export const transport: typeof fetch = async (input, init) => {
	const { server, db, storage } = await (started ??= start());
	const request = new Request(input, init);
	const newer = storage.read();
	if (newer) db.restore(newer);
	const response = await server.handle(request);
	if (!READS.includes(request.method)) storage.write(db.save());
	return response;
};

export function apiUrl(path: string): string {
	if (path === '/api/docs') return new URL('../api/', new URL(resolve('/'), location.href)).href;
	const [, id, kind] = /^\/api\/v1\/documents\/(\d+)\/(file|thumbnail)$/.exec(path) ?? [];
	const file = id ? server?.fileOf(Number(id)) : undefined;
	if (!file) return `${DATA}/not-available`;
	if (kind === 'thumbnail') return `${DATA}/thumbnails/${file.id}.jpg`;
	return DATA + file.path.split('/').map(encodeURIComponent).join('/').replace('/srv', '');
}

/** Forget everything the visitor has changed. */
async function reset(): Promise<void> {
	(await started)?.storage.clear();
	location.assign(resolve('/'));
}

/** Log in as one of the demo's users, without typing. */
async function login(username: string, password: string): Promise<boolean> {
	const response = await transport(new URL('/api/v1/session', location.href), {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ username, password })
	});
	if (response.ok) location.assign(resolve('/'));
	return response.ok;
}

mount(DemoPanel, { target: document.body, props: { login, reset } });
