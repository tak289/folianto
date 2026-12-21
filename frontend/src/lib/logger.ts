/**
 * Application logger. Use it instead of `console.*` (enforced by ESLint).
 *
 * Every entry is kept in a small in-memory buffer, shown on the About page. Debug entries are
 * recorded and printed only when debugging is on: open any page with `?debug=1` (stored in
 * localStorage under `folianto.debug`, `?debug=0` turns it off again).
 */

export type Level = 'debug' | 'info' | 'warn' | 'error';

export interface LogEntry {
	time: Date;
	level: Level;
	logger: string;
	message: string;
	data?: unknown;
}

const PRIORITY: Record<Level, number> = { debug: 10, info: 20, warn: 30, error: 40 };
export const DEBUG_KEY = 'folianto.debug';
export const BUFFER_SIZE = 300;

type Listener = (entries: readonly LogEntry[]) => void;

const state = {
	debug: false,
	entries: [] as LogEntry[],
	listeners: new Set<Listener>()
};

export interface Logger {
	debug(message: string, data?: unknown): void;
	info(message: string, data?: unknown): void;
	warn(message: string, data?: unknown): void;
	error(message: string, data?: unknown): void;
}

function emit(entry: LogEntry): void {
	if (PRIORITY[entry.level] < PRIORITY[state.debug ? 'debug' : 'info']) return;
	state.entries.push(entry);
	if (state.entries.length > BUFFER_SIZE) state.entries.shift();
	const line = `${entry.time.toISOString()} ${entry.level.toUpperCase()} ${entry.logger}: ${entry.message}`;
	const args = entry.data === undefined ? [line] : [line, entry.data];
	console[entry.level](...args);
	for (const listener of state.listeners) listener(state.entries);
}

/** A logger named after the module or component that uses it, e.g. `api` or `search`. */
export function getLogger(name: string): Logger {
	const log =
		(level: Level) =>
		(message: string, data?: unknown): void =>
			emit({ time: new Date(), level, logger: name, message, data });
	return { debug: log('debug'), info: log('info'), warn: log('warn'), error: log('error') };
}

export function debugEnabled(): boolean {
	return state.debug;
}

/** Turn debug logging on or off, remembered in `storage` (normally localStorage). */
export function setDebug(
	enabled: boolean,
	storage: Pick<Storage, 'setItem' | 'removeItem'> | null
): void {
	state.debug = enabled;
	if (enabled) storage?.setItem(DEBUG_KEY, '1');
	else storage?.removeItem(DEBUG_KEY);
}

/** Read the debug setting from the URL (`?debug=1` or `?debug=0`) or from storage. */
export function initLogging(url: URL, storage: Storage | null): void {
	const param = url.searchParams.get('debug');
	if (param !== null) setDebug(param === '1' || param === 'true', storage);
	else state.debug = storage?.getItem(DEBUG_KEY) === '1';
	getLogger('logger').debug('debug logging enabled');
}

/** The recorded entries, oldest first. */
export function recentEntries(): readonly LogEntry[] {
	return state.entries;
}

/** Call `listener` whenever an entry is recorded. Returns a function that unsubscribes. */
export function subscribe(listener: Listener): () => void {
	state.listeners.add(listener);
	return () => state.listeners.delete(listener);
}

export function clearEntries(): void {
	state.entries = [];
	for (const listener of state.listeners) listener(state.entries);
}

/** Log uncaught errors and rejected promises of the page. */
export function captureGlobalErrors(target: Pick<Window, 'addEventListener'>): void {
	const log = getLogger('window');
	target.addEventListener('error', (event: ErrorEvent) =>
		log.error(event.message, { source: event.filename, line: event.lineno })
	);
	target.addEventListener('unhandledrejection', (event: PromiseRejectionEvent) =>
		log.error('unhandled promise rejection', event.reason)
	);
}
