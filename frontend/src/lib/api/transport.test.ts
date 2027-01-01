import { expect, test } from 'vitest';
import { apiUrl, transport } from './transport.ts';

test('the interface talks to the server it was loaded from', () => {
	expect(transport).toBeUndefined();
	expect(apiUrl('/api/v1/documents/1/file')).toBe('/api/v1/documents/1/file');
});
