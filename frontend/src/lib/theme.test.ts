import { readFileSync } from 'node:fs';
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
	DARK_QUERY,
	THEME_KEY,
	THEMES,
	ThemeController,
	isTheme,
	readTheme,
	resolveTheme,
	themeController,
	type Theme
} from './theme.ts';

class FakeStorage {
	values = new Map<string, string>();
	getItem(key: string): string | null {
		return this.values.get(key) ?? null;
	}
	setItem(key: string, value: string): void {
		this.values.set(key, value);
	}
}

class BrokenStorage {
	getItem(): string | null {
		throw new Error('storage disabled');
	}
	setItem(): void {
		throw new Error('storage disabled');
	}
}

type ChangeListener = (event: { matches: boolean }) => void;

class FakeMedia {
	listeners = new Set<ChangeListener>();
	constructor(public matches: boolean) {}
	addEventListener(_type: 'change', listener: ChangeListener): void {
		this.listeners.add(listener);
	}
	removeEventListener(_type: 'change', listener: ChangeListener): void {
		this.listeners.delete(listener);
	}
	change(matches: boolean): void {
		this.matches = matches;
		for (const listener of this.listeners) listener({ matches });
	}
}

function setup(stored: string | null, prefersDark: boolean) {
	const storage = new FakeStorage();
	if (stored !== null) storage.setItem(THEME_KEY, stored);
	const media = new FakeMedia(prefersDark);
	const root = { dataset: {} as DOMStringMap };
	const controller = new ThemeController(root, storage, media);
	return { storage, media, root, controller };
}

describe('isTheme', () => {
	it('accepts the three themes only', () => {
		for (const theme of THEMES) expect(isTheme(theme)).toBe(true);
		for (const value of ['', 'Dark', 'purple', null, undefined, 1]) {
			expect(isTheme(value)).toBe(false);
		}
	});
});

describe('readTheme', () => {
	it('returns the stored theme', () => {
		const storage = new FakeStorage();
		storage.setItem(THEME_KEY, 'dark');
		expect(readTheme(storage)).toBe('dark');
	});

	it('falls back to system for missing or invalid values', () => {
		const storage = new FakeStorage();
		expect(readTheme(storage)).toBe('system');
		storage.setItem(THEME_KEY, 'purple');
		expect(readTheme(storage)).toBe('system');
	});

	it('falls back to system when storage is unavailable', () => {
		expect(readTheme(new BrokenStorage())).toBe('system');
	});
});

describe('resolveTheme', () => {
	it('follows the browser for system', () => {
		expect(resolveTheme('system', true)).toBe('dark');
		expect(resolveTheme('system', false)).toBe('light');
	});

	it('ignores the browser for an explicit choice', () => {
		expect(resolveTheme('light', true)).toBe('light');
		expect(resolveTheme('dark', false)).toBe('dark');
	});
});

describe('ThemeController', () => {
	it('applies the cached theme at once', () => {
		const { root, controller } = setup('dark', false);
		expect(controller.theme).toBe('dark');
		expect(controller.scheme).toBe('dark');
		expect(root.dataset.theme).toBe('dark');
	});

	it('follows the browser when nothing is cached', () => {
		const { root, controller } = setup(null, true);
		expect(controller.theme).toBe('system');
		expect(root.dataset.theme).toBe('dark');
	});

	it('stores and applies a new theme', () => {
		const { storage, root, controller } = setup(null, false);
		controller.set('dark');
		expect(storage.getItem(THEME_KEY)).toBe('dark');
		expect(root.dataset.theme).toBe('dark');
		controller.set('light');
		expect(storage.getItem(THEME_KEY)).toBe('light');
		expect(root.dataset.theme).toBe('light');
	});

	it('reacts live to browser changes for system only', () => {
		const { media, root, controller } = setup('system', false);
		media.change(true);
		expect(root.dataset.theme).toBe('dark');
		media.change(false);
		expect(root.dataset.theme).toBe('light');

		controller.set('dark');
		media.change(false);
		expect(root.dataset.theme).toBe('dark');

		controller.set('system');
		expect(root.dataset.theme).toBe('light');
	});

	it('still applies the theme when storage is unavailable', () => {
		const root = { dataset: {} as DOMStringMap };
		const controller = new ThemeController(root, new BrokenStorage(), new FakeMedia(false));
		controller.set('dark');
		expect(root.dataset.theme).toBe('dark');
	});

	it('stops listening when destroyed', () => {
		const { media, controller } = setup('system', false);
		expect(media.listeners.size).toBe(1);
		controller.destroy();
		expect(media.listeners.size).toBe(0);
	});
});

describe('themeController', () => {
	afterEach(() => {
		vi.unstubAllGlobals();
	});

	it('creates one controller for the document', () => {
		const root = { dataset: {} as DOMStringMap };
		const media = new FakeMedia(true);
		const matchMedia = vi.fn(() => media);
		vi.stubGlobal('document', { documentElement: root });
		vi.stubGlobal('localStorage', new FakeStorage());
		vi.stubGlobal('matchMedia', matchMedia);
		const first = themeController();
		expect(themeController()).toBe(first);
		expect(matchMedia).toHaveBeenCalledWith(DARK_QUERY);
		expect(root.dataset.theme).toBe('dark');
	});
});

describe('inline script in app.html', () => {
	// The page applies the cached theme before the first paint, before any module loads. It
	// must reach the same result as the controller.
	const html = readFileSync(new URL('../app.html', import.meta.url), 'utf8');
	const start = html.indexOf('<script>') + '<script>'.length;
	const code = html.slice(start, html.indexOf('</script>', start));

	function run(
		stored: string | null,
		prefersDark: boolean,
		storage?: object
	): string | undefined {
		const fake = new FakeStorage();
		if (stored !== null) fake.setItem(THEME_KEY, stored);
		const root = { dataset: {} as DOMStringMap };
		const media = new FakeMedia(prefersDark);
		new Function('localStorage', 'matchMedia', 'document', code)(storage ?? fake, () => media, {
			documentElement: root
		});
		return root.dataset.theme;
	}

	it('exists', () => {
		expect(code).toContain(THEME_KEY);
	});

	it('agrees with resolveTheme', () => {
		const values: (Theme | 'purple' | null)[] = [...THEMES, 'purple', null];
		for (const stored of values) {
			for (const prefersDark of [true, false]) {
				const theme = isTheme(stored) ? stored : 'system';
				expect(run(stored, prefersDark), `${stored} ${prefersDark}`).toBe(
					resolveTheme(theme, prefersDark)
				);
			}
		}
	});

	it('follows the browser when storage is unavailable', () => {
		expect(run(null, true, new BrokenStorage())).toBe('dark');
		expect(run(null, false, new BrokenStorage())).toBe('light');
	});
});
