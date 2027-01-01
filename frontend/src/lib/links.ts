/** Links to pages of the web interface. */

/** `path` with these parameters, without the empty ones. */
export function withQuery(path: string, parameters: Record<string, string | number>): string {
	const query = new URLSearchParams(
		Object.entries(parameters)
			.filter(([, value]) => value !== '')
			.map(([name, value]) => [name, String(value)])
	);
	return query.size > 0 ? `${path}?${query}` : path;
}
