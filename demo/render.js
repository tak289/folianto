/** Renders the documents in documents/ to PDF files, with Chromium: node render.js OUTPUT */
import { mkdirSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium } from 'playwright';
import { page as html } from './lib.js';

const PARALLEL = 4;

const output = resolve(process.argv[2] ?? 'out');
const only = process.argv.slice(3);
const folder = new URL('documents/', import.meta.url);
const names = readdirSync(folder).filter((name) => name.endsWith('.js'));
const documents = (await Promise.all(names.map((name) => import(new URL(name, folder)))))
	.map((module) => module.default)
	.filter((doc) => only.length === 0 || only.some((part) => doc.path.includes(part)));

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
const work = join(output, 'html');
mkdirSync(work, { recursive: true });

async function render(doc) {
	const source = join(work, `${doc.path.replaceAll('/', '-')}.html`);
	writeFileSync(source, html(doc));
	const page = await browser.newPage(doc.scan ? { viewport: doc.scan, deviceScaleFactor: 2 } : {});
	await page.goto(pathToFileURL(source).href);
	await page.evaluate(() => document.fonts.ready);
	// A scan is a picture of the page; finish.py makes the PDF from it.
	const target = join(output, 'pdf', doc.scan ? `${doc.path}.png` : doc.path);
	mkdirSync(dirname(target), { recursive: true });
	if (doc.scan) await page.screenshot({ path: target });
	else await page.pdf({ path: target, preferCSSPageSize: true, printBackground: true, outline: true, tagged: true });
	await page.close();
	process.stdout.write(`${doc.path}\n`);
}

const waiting = [...documents];
await Promise.all(
	Array.from({ length: PARALLEL }, async () => {
		for (let doc = waiting.shift(); doc; doc = waiting.shift()) await render(doc);
	})
);
await browser.close();
rmSync(work, { recursive: true });
writeFileSync(
	join(output, 'documents.json'),
	JSON.stringify(documents.map(({ path, title, author, form }) => ({ path, title, author, form })), null, 2)
);
