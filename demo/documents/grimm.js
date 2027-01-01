import { paragraphs, readText, sections } from '../lib.js';

// An illustrated book of fairy tales.
const PICTURES = [
	'<rect width="200" height="90" fill="#8ecae6"/><circle cx="150" cy="26" r="20" fill="#fff"/><path d="M0 90L60 40L110 90Z" fill="#577590"/><g fill="#fff">' + Array.from({ length: 50 }, (_, i) => `<circle cx="${(i * 47) % 200}" cy="${(i * 29) % 88}" r="${1 + (i % 3)}"/>`).join('') + '</g><path d="M115 90V58l22-16l22 16V90Z" fill="#6d4c41"/><path d="M110 60l27-22l27 22Z" fill="#fff"/><rect x="130" y="66" width="13" height="13" fill="#ffd166"/>',
	'<rect width="200" height="90" fill="#d8f3dc"/>' + Array.from({ length: 11 }, (_, i) => `<path d="M${i * 20 - 8} 90l14 -${56 + (i % 3) * 13}l14 ${56 + (i % 3) * 13}Z" fill="${i % 2 ? '#2d6a4f' : '#40916c'}"/>`).join('') + '<path d="M92 90l10-30l10 30Z" fill="#d00000"/><circle cx="102" cy="58" r="7" fill="#ffe0bd"/><path d="M94 58a8 8 0 0 1 16 0l-3-3h-10z" fill="#d00000"/>',
	'<rect width="200" height="90" fill="#1d2d50"/><g fill="#ffd166">' + Array.from({ length: 26 }, (_, i) => `<path transform="translate(${(i * 61) % 196} ${(i * 23) % 70}) scale(${0.5 + (i % 3) * 0.25})" d="M5 0l1.6 3.4L10 4l-2.5 2.4L8 10L5 8.2L2 10l.5-3.6L0 4l3.4-.6z"/>`).join('') + '</g><path d="M0 90q100 -28 200 0Z" fill="#40916c"/><path d="M93 84l7-22l7 22Z" fill="#fff"/><circle cx="100" cy="59" r="5" fill="#ffe0bd"/>'
];
export default {
	path: 'literature/grimm-three-fairy-tales.pdf',
	title: 'Three Fairy Tales',
	author: 'Jacob and Wilhelm Grimm',
	language: 'en',
	fonts: ['fondamento/400', 'fondamento/400-italic'],
	css: `
		@page { size: 210mm 210mm; margin: 20mm 24mm; @bottom-center { content: '❦ ' counter(page); font: 13pt Fondamento; color: #9c6644 } } body { font: 15pt/1.5 Fondamento; color: #3d2b1f; hyphens: none } section { break-before: page } section:first-child { break-before: auto }
		h1 { font: 34pt Fondamento; color: #9c1c1c; text-align: center; margin: 4mm 0 } svg { width: 100%; border-radius: 6mm; border: 1mm solid #9c6644; display: block } p { text-align: justify; margin-bottom: 2.5mm } h1 + p::first-letter { font-size: 52pt; line-height: .8; float: left; color: #9c1c1c; padding-right: 2mm }`,
	body: sections(readText('grimm-three-tales.txt'), /^# /).map(({ heading, text }, i) => `<section><svg viewBox="0 0 200 90">${PICTURES[i]}</svg><h1>${heading.slice(2)}</h1>${paragraphs(text)}</section>`).join('')
};
