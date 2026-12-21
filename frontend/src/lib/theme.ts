/**
 * Colour theme of the web interface: light, dark, or `system` (follow the browser).
 *
 * The theme is applied as `data-theme="light|dark"` on `<html>`; the stylesheet defines all
 * colours as custom properties per theme. The user's choice is stored on the server (part of the
 * user) and cached in localStorage, so that the inline script in `app.html` can apply it before
 * the first paint. Keep that script in step with {@link resolveTheme} (a test checks both).
 */

import type { User } from '#lib/api/client.ts';
import { getLogger } from '#lib/logger.ts';

export type Theme = User['theme'];
export type Scheme = 'light' | 'dark';

export const THEMES: readonly Theme[] = ['system', 'light', 'dark'];
export const THEME_KEY = 'folianto.theme';
export const DARK_QUERY = '(prefers-color-scheme: dark)';

const log = getLogger('theme');

type ThemeStorage = Pick<Storage, 'getItem' | 'setItem'>;
type ChangeListener = (event: { matches: boolean }) => void;
interface ColorSchemeQuery {
	readonly matches: boolean;
	addEventListener(type: 'change', listener: ChangeListener): void;
	removeEventListener(type: 'change', listener: ChangeListener): void;
}

export function isTheme(value: unknown): value is Theme {
	return typeof value === 'string' && (THEMES as readonly string[]).includes(value);
}

/** The cached theme, or `system` if none is cached or storage is not available. */
export function readTheme(storage: Pick<Storage, 'getItem'>): Theme {
	try {
		const value = storage.getItem(THEME_KEY);
		return isTheme(value) ? value : 'system';
	} catch {
		return 'system';
	}
}

/** The colours to show for a theme, given whether the browser prefers dark colours. */
export function resolveTheme(theme: Theme, prefersDark: boolean): Scheme {
	if (theme === 'system') return prefersDark ? 'dark' : 'light';
	return theme;
}

/** Applies the theme to the page and follows the browser's setting while it is `system`. */
export class ThemeController {
	#theme: Theme;
	readonly #root: { dataset: DOMStringMap };
	readonly #storage: ThemeStorage;
	readonly #media: ColorSchemeQuery;
	readonly #onChange: ChangeListener = () => this.#apply();

	constructor(root: { dataset: DOMStringMap }, storage: ThemeStorage, media: ColorSchemeQuery) {
		this.#root = root;
		this.#storage = storage;
		this.#media = media;
		this.#theme = readTheme(storage);
		this.#media.addEventListener('change', this.#onChange);
		this.#apply();
	}

	get theme(): Theme {
		return this.#theme;
	}

	get scheme(): Scheme {
		return resolveTheme(this.#theme, this.#media.matches);
	}

	/** Switch to a theme and remember it on this device. */
	set(theme: Theme): void {
		this.#theme = theme;
		try {
			this.#storage.setItem(THEME_KEY, theme);
		} catch (cause) {
			log.debug('cannot cache the theme', cause);
		}
		this.#apply();
	}

	destroy(): void {
		this.#media.removeEventListener('change', this.#onChange);
	}

	#apply(): void {
		const scheme = this.scheme;
		if (this.#root.dataset.theme !== scheme) log.debug(`theme ${this.#theme} → ${scheme}`);
		this.#root.dataset.theme = scheme;
	}
}

let controller: ThemeController | null = null;

/** The controller of this page, created on first use. */
export function themeController(): ThemeController {
	controller ??= new ThemeController(
		document.documentElement,
		localStorage,
		matchMedia(DARK_QUERY)
	);
	return controller;
}
