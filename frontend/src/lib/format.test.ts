import { describe, expect, it } from 'vitest';
import { documentName, fileName, formatBytes, formatDate, thumbnailUrl } from './format';

describe('format', () => {
	it('formats sizes', () => {
		expect(formatBytes(512)).toBe('512 B');
		expect(formatBytes(1536)).toBe('1.5 KB');
		expect(formatBytes(5 * 1024 ** 3)).toBe('5.0 GB');
	});

	it('formats dates and missing dates', () => {
		expect(formatDate(null)).toBe('–');
		expect(formatDate('2026-12-15T10:00:00Z', 'en-GB')).toMatch(/15 Dec 2026/);
	});

	it('names documents by title or file name', () => {
		expect(fileName('a/b/c.pdf')).toBe('c.pdf');
		expect(documentName({ title: ' ', path: 'a/manual.pdf' })).toBe('manual.pdf');
		expect(documentName({ title: 'Manual', path: 'a/manual.pdf' })).toBe('Manual');
	});

	it('links thumbnails', () => {
		expect(thumbnailUrl(7)).toBe('/api/v1/documents/7/thumbnail');
	});
});
