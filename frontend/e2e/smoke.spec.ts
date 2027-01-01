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

	await page.goto('/api/docs');
	await expect(page.getByRole('heading', { name: /Folianto API/ })).toBeVisible();
	expect(violations).toEqual([]);
});
