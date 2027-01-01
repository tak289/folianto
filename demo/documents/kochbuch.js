import { blocks, inline, prose, readText, sections } from '../lib.js';

// A kitchen of blue and white tiles: every recipe with its ingredients beside it.
const tile = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" fill="#fff" stroke="#1d4e89"/><g fill="none" stroke="#1d4e89" stroke-width="1.5"><circle cx="20" cy="20" r="6"/><path d="M20 4q8 8 0 10q-8 -2 0 -10M20 36q8 -8 0 -10q-8 2 0 10M4 20q8 8 10 0q-2 -8 -10 0M36 20q-8 8 -10 0q2 -8 10 0"/><path d="M0 9q9 0 9 -9M40 9q-9 0 -9 -9M0 31q9 0 9 9M40 31q-9 0 -9 9"/></g></svg>';
const ingredient = /^(\d|1\/|etwas |ein wenig|Salz|Pfeffer|Zucker|Butter|Fett|Wasser|Mehl|Milch)/i;
// The ingredients are the first block of a recipe, one on each line.
const isList = (block) => block && block.split('\n').every((line) => line.length < 62) && ingredient.test(block);
const recipe = ({ heading, text }) => {
	const all = blocks(text);
	const list = heading && isList(all[0]) ? all.shift().split('\n') : null;
	const steps = prose(all.join('\n\n')).replace(/<p>## (.*?)<\/p>/g, '</div></div><div class="part">$1</div><div class="recipe long"><div class="steps">');
	return `<div class="recipe${text.length > 1500 ? ' long' : ''}">${heading ? `<h2>${inline(heading.slice(2))}</h2>` : ''}${list ? `<div class="ingredients">${list.map(inline).join('<br>')}</div>` : ''}<div class="steps">${steps}</div></div>`;
};
const recipes = sections(readText('volks-kochbuch.txt'), /^# /).map(recipe).join('').replace(/<div class="recipe[^"]*"><div class="steps">\s*<\/div><\/div>/g, '');
export default {
	path: 'household/heyl-volks-kochbuch.pdf',
	title: 'Volks-Kochbuch',
	author: 'Hedwig Heyl',
	language: 'de',
	fonts: ['josefin-sans/700', 'andika/400', 'andika/400-italic'],
	css: `
		@page { size: 170mm 230mm; margin: 16mm 15mm; @bottom-center { content: counter(page); font: 700 11pt 'Josefin Sans'; color: #1d4e89 } } @page :first { margin: 0; @bottom-center { content: none } }
		body { font: 9pt/1.45 Andika } .cover { height: 230mm; background: url('data:image/svg+xml,${encodeURIComponent(tile)}') 0 0 / 34mm 34mm; display: grid; place-items: center; break-after: page } .cover div { background: #fff; border: 1.5mm solid #1d4e89; padding: 14mm 10mm; text-align: center; color: #1d4e89 } .cover h1 { font: 700 35pt/1.1 'Josefin Sans' } .cover p { font: 700 14pt 'Josefin Sans'; margin-top: 5mm }
		.part { font: 700 25pt/1.1 'Josefin Sans'; color: #fff; background: #1d4e89; padding: 5mm 5mm 3mm; margin-bottom: 6mm; break-before: page } .recipe { display: grid; grid-template-columns: 42mm 1fr; gap: 0 6mm; margin-bottom: 7mm; break-inside: avoid } .recipe.long { break-inside: auto } h2 { grid-column: 1 / -1; font: 700 12pt/1.25 'Josefin Sans'; color: #1d4e89; border-bottom: .4mm solid #1d4e89; margin-bottom: 2mm; break-after: avoid } .ingredients { background: #e8f1fa; padding: 2mm 3mm; align-self: start; font-size: 8.2pt } .steps { grid-column: 2 } .steps:nth-child(2) { grid-column: 1 / -1 } .steps p { margin-bottom: 1.5mm }`,
	body: `<div class="cover"><div><h1>Volks-<br>Kochbuch</h1><p>Hedwig Heyl</p></div></div>${recipes}`
};
