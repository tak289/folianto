import { expect, test } from '@playwright/test';
import { library, setupCode } from '../playwright.config';

// One pass through the main path: first-run setup, a library, background indexing, search
// and the document viewer.
test('set up, index, search and open a document', async ({ page }) => {
	// The content security policy must allow everything the pages do.
	const violations: string[] = [];
	page.on('console', (message) => {
		if (message.text().includes('Content Security Policy')) violations.push(message.text());
	});

	await page.goto('/');
	await expect(page.getByRole('heading', { name: 'Welcome to Folianto' })).toBeVisible();
	await page.getByLabel(/^Setup code/).fill('wrong-code');
	await page.getByLabel('User name').fill('admin');
	await page.getByLabel(/^Password/).fill('e2e-password');
	await page.getByLabel('Repeat password').fill('e2e-password');
	await page.getByRole('button', { name: 'Create administrator' }).click();
	await expect(page.getByRole('alert')).toContainText('wrong setup code');
	await page.getByLabel(/^Setup code/).fill(setupCode);
	await page.getByRole('button', { name: 'Create administrator' }).click();

	await expect(page.getByRole('heading', { name: 'Libraries' })).toBeVisible();
	await page.getByLabel('Name', { exact: true }).fill('Manuals');
	await page.getByLabel(/^Folders/).fill(library);
	await page.getByRole('button', { name: 'Save library' }).click();
	await expect(page.getByRole('cell', { name: /Manuals/ })).toBeVisible();

	// The worker scans and indexes in the background; search until the document shows up.
	await expect(async () => {
		await page.goto('/?q=Trommel');
		await expect(page.getByRole('link', { name: 'Waschmaschine WTX' })).toBeVisible({
			timeout: 2_000
		});
	}).toPass({ timeout: 45_000 });
	await expect(page.getByText('p. 2')).toBeVisible();
	// The first page is shown as a thumbnail next to the result.
	await expect(page.locator('img.thumbnail').first()).toHaveJSProperty('naturalWidth', 240);

	// Junk-free title from the file name for a document without metadata.
	await page.goto('/?q=descale');
	await expect(page.getByRole('link', { name: 'coffee maker manual' })).toBeVisible();

	await page.goto('/?q=Trommel');
	await page.getByRole('link', { name: 'Waschmaschine WTX' }).click();
	await expect(page).toHaveURL(/\/document/);
	await expect(page.locator('canvas').first()).toBeVisible();
	await expect(
		page
			.locator('.textLayer')
			.getByText(/Trommel/)
			.first()
	).toBeVisible();

	// A scan stored as JBIG2 is drawn, not left blank.
	await page.goto('/?q=Rechnungsnummer');
	await page.getByRole('link', { name: 'scanned invoice', exact: true }).click();
	const canvas = page.locator('canvas').first();
	await expect(canvas).toBeVisible();
	await expect
		.poll(() =>
			canvas.evaluate((element: HTMLCanvasElement) => {
				const { width, height } = element;
				const centre = element.getContext('2d')?.getImageData(width / 2, height / 2, 1, 1);
				return Array.from(centre?.data ?? []);
			})
		)
		.toEqual([0, 0, 0, 255]);

	// An administrator resets a password in a dialog with hidden fields.
	await page.goto('/admin');
	await page.getByLabel('User name').fill('anna');
	await page.getByLabel(/^Password/).fill('first-password');
	await page.getByRole('button', { name: 'Create user' }).click();
	await page.getByRole('row', { name: /anna/ }).getByRole('button', { name: 'Password' }).click();
	const dialog = page.getByRole('dialog', { name: 'New password for anna' });
	await expect(dialog.getByLabel(/^New password/)).toHaveAttribute('type', 'password');
	await dialog.getByLabel(/^New password/).fill('second-password');
	await dialog.getByLabel('Repeat new password').fill('other-password');
	await dialog.getByRole('button', { name: 'Set password' }).click();
	await expect(dialog.getByRole('alert')).toHaveText('The passwords do not match.');
	await dialog.getByLabel('Repeat new password').fill('second-password');
	await dialog.getByRole('button', { name: 'Set password' }).click();
	await expect(dialog).toBeHidden();
	await expect(page.getByText('Password of “anna” changed.')).toBeVisible();

	// Saving a user's groups locks the row; a refused change shows what is stored.
	await page.getByLabel('Group name').fill('staff');
	await page.getByRole('button', { name: 'Create group' }).click();
	const keep = page.getByLabel(/^Keep the newest/);
	await page.getByLabel('Make backups automatically').check();
	await keep.fill('5');
	const anna = page.getByRole('row', { name: /anna/ });
	const staff = anna.getByLabel('staff');
	let answer = () => {};
	const held = new Promise<void>((resolve) => (answer = resolve));
	await page.route('**/api/v1/users/*', async (route) => {
		await held;
		await route.fulfill({ status: 409, json: { detail: 'Refused for the test.' } });
	});
	await staff.click();
	await expect(staff).toBeDisabled();
	answer();
	await expect(page.getByRole('alert')).toHaveText('Refused for the test.');
	await expect(staff).toBeEnabled();
	await expect(staff).not.toBeChecked();
	await page.unroute('**/api/v1/users/*');
	await staff.click();
	await expect(page.getByText('User “anna” updated.')).toBeVisible();
	await expect(staff).toBeChecked();
	// The other changes left the half-filled backup form alone.
	await expect(keep).toHaveValue('5');

	await page.goto('/api/docs');
	await expect(page.getByRole('heading', { name: /Folianto API/ })).toBeVisible();
	expect(violations).toEqual([]);
});
