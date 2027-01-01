import { expect, test } from '@playwright/test';

test('a visitor logs in, searches, reads and changes the demo', async ({ page }) => {
	const problems: string[] = [];
	page.on('response', (response) => {
		if (response.status() >= 400) problems.push(`${response.status()} ${response.url()}`);
	});
	page.on('pageerror', (error) => problems.push(String(error)));

	await page.goto('');
	await expect(page).toHaveURL(/\/folianto\/demo\/login/);
	await page.getByRole('button', { name: 'guest' }).click();
	await expect(page.getByRole('link', { name: 'Guest' })).toBeVisible();
	await expect(page.getByRole('link', { name: 'Administration' })).toBeHidden();

	// Search, and open the document at the page that was found
	await page.getByRole('searchbox').fill('"new birth of freedom"');
	await page.getByRole('button', { name: 'Search', exact: true }).click();
	await expect(page.locator('mark').first()).toHaveText(/new/);
	await expect(page.locator('img.thumbnail').first()).toHaveJSProperty('naturalWidth', 240);
	await page.getByRole('link', { name: 'The Gettysburg Address', exact: true }).click();
	await expect(page.locator('canvas').first()).toBeVisible();
	await expect(
		page
			.locator('.textLayer')
			.getByText(/Liberty/)
			.first()
	).toBeVisible();
	await expect(page.getByRole('link', { name: 'Download' })).toHaveAttribute(
		'href',
		'/folianto/demo/demo-data/documents/history/gettysburg-address.pdf'
	);

	// Changes stay in this browser, also after loading the page again
	await page.getByRole('button', { name: 'Log out' }).click();
	await page.getByLabel('User name').fill('admin');
	await page.getByLabel('Password').fill('folianto-demo');
	await page.getByRole('button', { name: 'Log in' }).click();
	await page.getByRole('link', { name: 'Administration' }).click();
	await page.getByLabel('Group name').fill('visitors');
	await page.getByRole('button', { name: 'Create group' }).click();
	await expect(page.getByText('Group “visitors” created.')).toBeVisible();
	await page.reload();
	await expect(page.getByRole('listitem').filter({ hasText: 'visitors' })).toBeVisible();

	// The text of the scan was recognised; the damaged file is reported
	await page.goto('?q=lighthouse');
	await expect(page.getByRole('link', { name: 'scanned letter 1962' })).toBeVisible();
	await page.goto('documents/?status=failed');
	await expect(page.getByRole('status')).toHaveText('1 document');
	await expect(page.getByRole('link', { name: 'damaged file' })).toBeVisible();

	// Reset
	page.on('dialog', (dialog) => void dialog.accept());
	await page.getByRole('button', { name: 'Demo' }).click();
	await page.getByRole('button', { name: 'Reset the demo' }).click();
	await expect(page).toHaveURL(/\/login/);
	await page.getByRole('button', { name: 'admin' }).click();
	await page.getByRole('link', { name: 'Administration' }).click();
	await expect(page.getByRole('cell', { name: /^Literature/ })).toBeVisible();
	await expect(page.getByText('visitors')).toBeHidden();

	// The damaged file has no thumbnail
	expect(problems.filter((problem) => !/not-available|thumbnails/.test(problem))).toEqual([]);
});

test('every visitor has their own demo', async ({ browser, baseURL }) => {
	const [one, other] = await Promise.all([browser.newPage(), browser.newPage()]);
	for (const page of [one, other]) {
		await page.goto(baseURL!);
		await page.getByRole('button', { name: 'admin' }).click();
		await page.getByRole('link', { name: 'Administration' }).click();
	}
	await one.getByLabel('Group name').fill('only-mine');
	await one.getByRole('button', { name: 'Create group' }).click();
	await expect(one.getByText('Group “only-mine” created.')).toBeVisible();
	await other.reload();
	await expect(other.getByRole('listitem').filter({ hasText: 'family' })).toBeVisible();
	await expect(other.getByText('only-mine')).toBeHidden();
});

test('every page fits a small phone', async ({ page }) => {
	await page.setViewportSize({ width: 360, height: 740 });
	const fits = async (name: string): Promise<void> => {
		const width = await page.evaluate(() => document.documentElement.scrollWidth);
		expect(width, `width of ${name}`).toBeLessThanOrEqual(360);
	};

	await page.goto('');
	await expect(page.getByRole('button', { name: 'Log in' })).toBeVisible();
	await fits('login');
	await page.getByRole('button', { name: 'admin' }).click();
	await expect(page.getByRole('link', { name: 'Administration' })).toBeVisible();

	for (const [path, text] of [
		['?q=freedom', 'The Gettysburg Address'],
		['documents/', 'Magna Carta'],
		['admin/', '/srv/documents/literature'],
		['account/', 'No tokens yet.'],
		['about/', 'Copy report']
	]) {
		await page.goto(path);
		await expect(page.getByText(text).first()).toBeVisible();
		await fits(path);
	}

	// The page of the document fills the width, also after turning the phone
	await page.goto('?q=freedom');
	await page.getByRole('link', { name: 'The Gettysburg Address', exact: true }).click();
	const sheet = page.locator('.pdfViewer .page').first();
	const sheetWidth = async (): Promise<number> => (await sheet.boundingBox())?.width ?? 0;
	await expect(page.locator('canvas').first()).toBeVisible();
	await fits('document');
	expect(await sheetWidth()).toBeGreaterThan(340);
	await page.setViewportSize({ width: 740, height: 360 });
	await expect.poll(sheetWidth).toBeGreaterThan(650);
});
