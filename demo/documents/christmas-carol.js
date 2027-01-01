import { chapters } from '../lib.js';

// A book for the winter, with snow and holly.
const snow = Array.from({ length: 90 }, (_, i) => `<circle cx="${(i * 53) % 140}" cy="${(i * 37) % 160}" r="${0.4 + (i % 4) * 0.3}"/>`).join('');
export default {
	path: 'literature/dickens-christmas-carol.pdf',
	title: 'A Christmas Carol',
	author: 'Charles Dickens',
	language: 'en',
	fonts: ['mountains-of-christmas/400', 'mountains-of-christmas/700', 'lora/400', 'lora/400-italic'],
	css: `
		@page { size: 140mm 190mm; margin: 18mm 16mm; @bottom-center { content: '❄ ' counter(page) ' ❄'; font: 11pt 'Mountains of Christmas'; color: #0b6e4f } } @page :first { margin: 0; @bottom-center { content: none } }
		body { font: 9.4pt/1.55 Lora } .cover { height: 190mm; background: #a4161a; color: #fff; break-after: page; position: relative; text-align: center; padding-top: 20mm } .cover svg { position: absolute; inset: 0; width: 100%; height: 100% } .cover h1 { font: 700 47pt/1.05 'Mountains of Christmas' } .cover p { font: 700 19pt 'Mountains of Christmas'; margin-top: 5mm; text-indent: 0; text-align: center }
		section + section { break-before: page } h2 { font: 700 25pt/1.15 'Mountains of Christmas'; color: #a4161a; text-align: center; margin: 6mm 0 8mm } h2::after { content: '❦'; display: block; color: #0b6e4f } p { text-align: justify; text-indent: 4mm } h2 + p { text-indent: 0 } .inset { text-align: center; font-style: italic; margin: 3mm 0 }`,
	body: `<div class="cover"><svg viewBox="0 0 140 190"><g fill="#fff">${snow}</g><path d="M0 190V158q35 -16 70 -4t70 -6V190z" fill="#fff"/><path d="M26 156v-26l12 -11l12 11v26zM88 152v-34l15 -13l15 13v34z" fill="#3b0d0f"/><path d="M33 134h9v9h-9zM97 124h11v11h-11z" fill="#ffd166"/></svg><h1>A Christmas Carol</h1><p>Charles Dickens</p></div>${chapters('christmas-carol.txt')}`
};
