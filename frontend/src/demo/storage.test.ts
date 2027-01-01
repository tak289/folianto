import { beforeEach, expect, test } from 'vitest';
import { StateStorage } from './storage.ts';

class MemoryStorage {
	full = false;
	[key: string]: unknown;
	getItem(key: string): string | null {
		return (this[`${key}`] as string) ?? null;
	}
	setItem(key: string, value: string): void {
		if (this.full) throw new Error('quota exceeded');
		this[key] = value;
	}
	removeItem(key: string): void {
		delete this[key];
	}
}

let memory: MemoryStorage;
const open = (version = '1') => new StateStorage(memory as unknown as Storage, version);
beforeEach(() => (memory = new MemoryStorage()));

test('returns what another page has saved, once', () => {
	const [mine, other] = [open(), open()];
	expect(mine.read()).toBeNull();
	other.write(new Uint8Array([0, 200, 7]));
	expect(mine.read()).toEqual(new Uint8Array([0, 200, 7]));
	expect(mine.read()).toBeNull();
	expect(other.read()).toBeNull();
});

test('forgets the data of other versions', () => {
	open('1').write(new Uint8Array([1]));
	expect(open('2').read()).toBeNull();
	expect(open('1').read()).toBeNull();
});

test('clears the data', () => {
	const storage = open();
	storage.write(new Uint8Array([1]));
	storage.clear();
	expect(open().read()).toBeNull();
});

test('goes on when the browser does not store anything', () => {
	memory.full = true;
	expect(() => open().write(new Uint8Array([1]))).not.toThrow();
});
