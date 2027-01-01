/**
 * How the interface reaches the API: on the server it was loaded from. Every address and every
 * request goes through this module, so that a build can bring its own API (see `src/demo/`).
 */

/** The function that sends the requests; undefined: the browser's `fetch`. */
export const transport: typeof fetch | undefined = undefined;

/** Address of a file of the API that the browser loads by itself (images, downloads, PDFs). */
export function apiUrl(path: string): string {
	return path;
}
