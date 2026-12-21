import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
	BUFFER_SIZE,
	DEBUG_KEY,
	captureGlobalErrors,
	clearEntries,
	debugEnabled,
	getLogger,
	initLogging,
	recentEntries,
	setDebug,
	subscribe
} from './logger';

function memoryStorage(): Storage {
	const data = new Map<string, string>();
	return {
		get length() {
			return data.size;
		},
		clear: () => data.clear(),
		getItem: (key) => data.get(key) ?? null,
		key: (index) => [...data.keys()][index] ?? null,
		removeItem: (key) => void data.delete(key),
		setItem: (key, value) => void data.set(key, value)
	};
}

describe('logger', () => {
	beforeEach(() => {
		for (const level of ['debug', 'info', 'warn', 'error'] as const) {
			vi.spyOn(console, level).mockImplementation(() => {});
		}
		setDebug(false, null);
		clearEntries();
	});
	afterEach(() => vi.restoreAllMocks());

	it('records info and above, and prints to the console', () => {
		const log = getLogger('test');
		log.debug('hidden');
		log.info('shown', { n: 1 });
		log.error('failed');
		expect(recentEntries().map((e) => [e.level, e.logger, e.message])).toEqual([
			['info', 'test', 'shown'],
			['error', 'test', 'failed']
		]);
		expect(console.info).toHaveBeenCalledWith(expect.stringContaining('INFO test: shown'), {
			n: 1
		});
		expect(console.debug).not.toHaveBeenCalled();
	});

	it('records debug messages when debugging is on', () => {
		const storage = memoryStorage();
		setDebug(true, storage);
		getLogger('test').debug('details');
		expect(storage.getItem(DEBUG_KEY)).toBe('1');
		expect(recentEntries().at(-1)?.message).toBe('details');
		setDebug(false, storage);
		expect(storage.getItem(DEBUG_KEY)).toBeNull();
	});

	it('reads the debug flag from the URL first, then from storage', () => {
		const storage = memoryStorage();
		initLogging(new URL('http://x/?debug=1'), storage);
		expect(debugEnabled()).toBe(true);
		initLogging(new URL('http://x/'), storage);
		expect(debugEnabled()).toBe(true);
		initLogging(new URL('http://x/?debug=0'), storage);
		expect(debugEnabled()).toBe(false);
		initLogging(new URL('http://x/'), null);
		expect(debugEnabled()).toBe(false);
	});

	it('keeps only the latest entries', () => {
		const log = getLogger('test');
		for (let i = 0; i < BUFFER_SIZE + 5; i++) log.warn(`message ${i}`);
		expect(recentEntries()).toHaveLength(BUFFER_SIZE);
		expect(recentEntries()[0].message).toBe('message 5');
	});

	it('notifies subscribers until they unsubscribe', () => {
		const listener = vi.fn();
		const unsubscribe = subscribe(listener);
		getLogger('test').info('one');
		unsubscribe();
		getLogger('test').info('two');
		expect(listener).toHaveBeenCalledTimes(1);
	});

	it('logs uncaught errors of the page', () => {
		const handlers: Record<string, (event: unknown) => void> = {};
		captureGlobalErrors({
			addEventListener: (type: string, handler: (event: unknown) => void) => {
				handlers[type] = handler;
			}
		} as unknown as Window);
		handlers.error({ message: 'boom', filename: 'app.js', lineno: 3 });
		handlers.unhandledrejection({ reason: 'nope' });
		expect(recentEntries().map((e) => e.message)).toEqual([
			'boom',
			'unhandled promise rejection'
		]);
	});
});
