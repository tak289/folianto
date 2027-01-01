import { inline, paragraphs, readText, sections } from '../lib.js';

// A cookbook with one recipe card after the other.
const pot = `<svg viewBox="0 0 120 90" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"><path d="M20 42h80v30q0 12 -12 12h-56q-12 0 -12 -12zM12 42h96M20 54h-10M100 54h10"/><path d="M42 32q-6 -8 0 -14t0 -14M60 32q-6 -8 0 -14t0 -14M78 32q-6 -8 0 -14t0 -14"/></svg>`;
export default {
	path: 'household/boston-cooking-school-recipes.pdf',
	title: 'Recipes from the Boston Cooking-School',
	author: 'Fannie Merritt Farmer',
	language: 'en',
	fonts: ['satisfy/400', 'lora/400', 'lora/400-italic', 'lora/700'],
	css: `
		@page { size: 190mm 240mm; margin: 15mm; @bottom-center { content: counter(page); font: 10pt Lora } } @page :first { margin: 0; @bottom-center { content: none } } body { font: 10.5pt/1.55 Lora; hyphens: none }
		.cover { height: 240mm; break-after: page; display: grid; place-content: center; gap: 10mm; text-align: center; color: #fff; background: conic-gradient(#c1121f 25%, #e5383b 0 50%, #c1121f 0 75%, #e5383b 0) 0 0 / 24mm 24mm } .cover div { background: #780000; padding: 14mm; border-radius: 5mm } .cover h1 { font: 42pt/1.2 Satisfy } .cover svg { width: 50mm; margin: auto }
		article { break-inside: avoid; overflow: hidden; border: .4mm dashed #c1121f; border-radius: 4mm; padding: 6mm; margin-bottom: 7mm } h2 { font: 23pt/1.2 Satisfy; color: #c1121f; margin-bottom: 4mm } ul { float: left; width: 56mm; margin: 0 6mm 0 0; padding: 4mm 4mm 4mm 8mm; background: #fff1e6; border-radius: 3mm } li::marker { color: #c1121f } article > div { overflow: hidden } p { margin-bottom: 2mm }`,
	body: `<div class="cover"><div>${pot}<h1>Recipes from the Boston Cooking-School</h1><p>Fannie Merritt Farmer</p></div></div>
		${sections(readText('boston-recipes.txt'), /^# /).map(({ heading, text }) => {
			const [first, ...rest] = text.split(/\n\s*\n/);
			// Most recipes start with a list of ingredients: short lines without a full stop.
			const listed = rest.length > 0 && first.split('\n').every((line) => line.length < 50 && !line.endsWith('.'));
			return `<article><h2>${heading.slice(2)}</h2>${listed ? `<ul>${first.split('\n').map((line) => `<li>${inline(line)}</li>`).join('')}</ul>` : ''}<div>${paragraphs(listed ? rest.join('\n\n') : text)}</div></article>`;
		}).join('')}`
};
