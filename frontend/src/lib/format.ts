/** Formatting helpers for the user interface. */

import { apiUrl } from '#lib/api/transport.ts';

const UNITS = ['B', 'KB', 'MB', 'GB', 'TB'];

export function formatBytes(bytes: number): string {
	let value = bytes;
	let unit = 0;
	while (value >= 1024 && unit < UNITS.length - 1) {
		value /= 1024;
		unit += 1;
	}
	return `${unit === 0 ? value : value.toFixed(1)} ${UNITS[unit]}`;
}

export function formatDate(value: string | null | undefined, locale?: string): string {
	if (!value) return '–';
	return new Date(value).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short' });
}

/** The file name of a path, for documents without a title. */
export function fileName(path: string): string {
	return path.split('/').pop() ?? path;
}

/** A readable name for a document: its title, otherwise its file name. */
export function documentName(doc: { title?: string | null; path: string }): string {
	return doc.title?.trim() || fileName(doc.path);
}

/** URL of the first-page thumbnail of a document (JPEG, 240 pixels wide). */
export function thumbnailUrl(documentId: number): string {
	return apiUrl(`/api/v1/documents/${documentId}/thumbnail`);
}

/** The text of a caught error. */
export function errorMessage(cause: unknown): string {
	return cause instanceof Error ? cause.message : String(cause);
}
