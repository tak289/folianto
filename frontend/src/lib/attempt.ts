import { errorMessage } from '#lib/format.ts';

/** Runs a change, shows its result, and tells whether it succeeded. */
export type Attempt = (action: () => Promise<unknown>, done?: string) => Promise<boolean>;

export interface Outcome {
	ok: boolean;
	error: string;
}

/**
 * Runs a change and loads the data again, also when the change failed: the page then shows what
 * is really stored instead of what was tried. `ok` tells about the change alone; the error of
 * the change is more useful than one of loading the data again.
 */
export async function runAndReload(
	action: () => Promise<unknown>,
	reload: () => Promise<void>
): Promise<Outcome> {
	const outcome: Outcome = { ok: true, error: '' };
	try {
		await action();
	} catch (cause) {
		outcome.ok = false;
		outcome.error = errorMessage(cause);
	}
	try {
		await reload();
	} catch (cause) {
		outcome.error ||= errorMessage(cause);
	}
	return outcome;
}
