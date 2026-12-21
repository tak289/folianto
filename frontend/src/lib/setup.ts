/** Guard for the first-run setup wizard. */

import { redirect } from '@sveltejs/kit';
import { api, call } from '#lib/api/client.ts';

/**
 * Open the setup wizard only while the setup is still to be done; afterwards send the visitor
 * to `home` (by throwing SvelteKit's redirect), so the wizard can no longer be reached.
 */
export async function requireSetupPending(home: string, client: typeof api = api): Promise<void> {
	const status = await call(client.GET('/api/v1/setup'));
	if (!status.setup_required) redirect(307, home);
}
