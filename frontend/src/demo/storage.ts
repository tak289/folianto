/** Keeps the visitor's data in the browser, for the version of the demo it was made with. */

const PREFIX = 'folianto.demo.';

const encode = (bytes: Uint8Array): string => {
	let text = '';
	for (const byte of bytes) text += String.fromCharCode(byte);
	return btoa(text);
};
const decode = (text: string): Uint8Array => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));

export class StateStorage {
	readonly #storage: Storage;
	readonly #key: string;
	#last: string | null = null;

	/** Data of other versions is removed: it refers to files that may be gone. */
	constructor(storage: Storage, version: string) {
		this.#storage = storage;
		this.#key = PREFIX + version;
		for (const key of Object.keys(storage)) {
			if (key.startsWith(PREFIX) && key !== this.#key) storage.removeItem(key);
		}
	}

	/** The saved data if it is not what this page saved or read last (another tab wrote it). */
	read(): Uint8Array | null {
		const saved = this.#storage.getItem(this.#key);
		if (saved === null || saved === this.#last) return null;
		this.#last = saved;
		return decode(saved);
	}

	/** Save the data. Without space or permission it lasts until the page is closed. */
	write(state: Uint8Array): void {
		const text = encode(state);
		this.#last = text;
		try {
			this.#storage.setItem(this.#key, text);
		} catch {
			this.#last = null;
		}
	}

	clear(): void {
		this.#storage.removeItem(this.#key);
		this.#last = null;
	}
}
