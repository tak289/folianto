/** What a visitor finds in the demo: groups, users and libraries. */

export const DEMO_PASSWORD = 'folianto-demo';

export const GROUPS = [
	{ name: 'family', description: 'May read the household documents' },
	{ name: 'readers', description: 'May read literature and history' },
	{ name: 'students', description: 'May read the scientific documents' }
];

export interface SeedUser {
	username: string;
	display_name: string;
	is_admin: boolean;
	groups: string[];
	/** Shown next to the user on the login page. */
	hint: string;
}

export const USERS: SeedUser[] = [
	{
		username: 'admin',
		display_name: 'Ada (administrator)',
		is_admin: true,
		groups: [],
		hint: 'sees and manages everything'
	},
	{
		username: 'anna',
		display_name: 'Anna',
		is_admin: false,
		groups: ['family', 'readers'],
		hint: 'household, literature, law and history'
	},
	{
		username: 'ben',
		display_name: 'Ben',
		is_admin: false,
		groups: ['students'],
		hint: 'science and special cases'
	},
	{
		username: 'guest',
		display_name: 'Guest',
		is_admin: false,
		groups: ['readers'],
		hint: 'literature, law and history'
	}
];

export const LIBRARIES = [
	{
		name: 'Law and history',
		description: 'Declarations, constitutions and speeches',
		folders: ['/srv/documents/history'],
		groups: ['readers']
	},
	{
		name: 'Literature',
		description: 'Novels, poems and fairy tales',
		folders: ['/srv/documents/literature'],
		groups: ['readers']
	},
	{
		name: 'Science',
		description: 'Books and articles',
		folders: ['/srv/documents/science'],
		groups: ['students']
	},
	{
		name: 'Household',
		description: 'Manuals, invoices, recipes and music',
		folders: ['/srv/documents/household'],
		groups: ['family']
	},
	{
		name: 'Special cases',
		description: 'Scans, forms, slides, other scripts and a damaged file',
		folders: ['/srv/documents/special'],
		groups: ['students']
	}
];
