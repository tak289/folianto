/**
 * Tells whether an answer is still wanted. Requests can be answered in another order than they
 * were sent, for example when the filter changes while a slow one is under way:
 *
 *     const begin = latestOnly();
 *     const current = begin();
 *     const result = await request();
 *     if (current()) show(result);
 */
export function latestOnly(): () => () => boolean {
	let newest = 0;
	return () => {
		const mine = ++newest;
		return () => mine === newest;
	};
}
