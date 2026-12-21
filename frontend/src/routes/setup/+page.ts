import { resolve } from '$app/paths';
import { requireSetupPending } from '#lib/setup.ts';
import type { PageLoad } from './$types';

// Once the setup is done, the wizard is gone: visitors land on the start page instead.
export const load: PageLoad = () => requireSetupPending(resolve('/'));
