/** The logged-in user, shared by all pages. */

import { api, call, whenSessionIsLost, type User } from '#lib/api/client.ts';
import { getLogger } from '#lib/logger.ts';
import { themeController } from '#lib/theme.ts';

const log = getLogger('session');

export const session = $state<{ user: User | null; setupRequired: boolean; loaded: boolean }>({
	user: null,
	setupRequired: false,
	loaded: false
});

// The layout then shows the login page, and returns to the current page after the login.
whenSessionIsLost(() => {
	if (!session.user) return; // a failed login, or nobody was logged in anyway
	log.warn('the session has ended');
	session.user = null;
});

/** Ask the server whether setup is needed and who is logged in. */
export async function loadSession(): Promise<void> {
	const setup = await call(api.GET('/api/v1/setup'));
	session.setupRequired = setup.setup_required;
	const { data } = await api.GET('/api/v1/session');
	session.user = data ?? null;
	if (session.user) themeController().set(session.user.theme);
	session.loaded = true;
	log.debug('session loaded', { user: session.user?.username, setup: setup.setup_required });
}

export function setUser(user: User | null): void {
	session.user = user;
	session.setupRequired = false;
	// The server keeps the user's theme; the cached one only bridges the time until login.
	if (user) themeController().set(user.theme);
	log.info(user ? `logged in as ${user.username}` : 'logged out');
}
