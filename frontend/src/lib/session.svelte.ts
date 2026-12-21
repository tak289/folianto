/** The logged-in user, shared by all pages. */

import { api, call, type User } from '#lib/api/client.ts';
import { getLogger } from '#lib/logger.ts';

const log = getLogger('session');

export const session = $state<{ user: User | null; setupRequired: boolean; loaded: boolean }>({
	user: null,
	setupRequired: false,
	loaded: false
});

/** Ask the server whether setup is needed and who is logged in. */
export async function loadSession(): Promise<void> {
	const setup = await call(api.GET('/api/v1/setup'));
	session.setupRequired = setup.setup_required;
	const { data } = await api.GET('/api/v1/session');
	session.user = data ?? null;
	session.loaded = true;
	log.debug('session loaded', { user: session.user?.username, setup: setup.setup_required });
}

export function setUser(user: User | null): void {
	session.user = user;
	session.setupRequired = false;
	log.info(user ? `logged in as ${user.username}` : 'logged out');
}
