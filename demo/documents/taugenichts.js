import { chapters } from '../lib.js';

// A wanderer's book with a painted landscape.
export default {
	path: 'literature/eichendorff-taugenichts.pdf',
	title: 'Aus dem Leben eines Taugenichts',
	author: 'Joseph von Eichendorff',
	language: 'de',
	fonts: ['alegreya/400', 'alegreya/400-italic', 'alegreya/700', 'pinyon-script/400'],
	css: `
		@page { size: 120mm 180mm; margin: 16mm 14mm; @bottom-center { content: counter(page); font: italic 10pt Alegreya; color: #40798c } } @page :first { margin: 0; @bottom-center { content: none } }
		body { font: 10.2pt/1.45 Alegreya } .cover { height: 180mm; position: relative; break-after: page; text-align: center; padding-top: 16mm; color: #1f363d } .cover svg { position: absolute; inset: 0; width: 100%; height: 100%; z-index: -1 } .cover h1 { font: 400 33pt/1.05 'Pinyon Script' } .cover p { font: 700 11pt Alegreya; margin-bottom: 4mm; text-indent: 0; text-align: center }
		section + section { break-before: page } h2 { font: 400 25pt 'Pinyon Script'; color: #40798c; text-align: center; margin: 10mm 0 6mm } p { text-align: justify; text-indent: 4mm } h2 + p { text-indent: 0 } .inset { font-style: italic; margin: 3mm 0 3mm 12mm; text-indent: 0; text-align: left; break-inside: avoid }`,
	body: `<div class="cover"><svg viewBox="0 0 120 180" preserveAspectRatio="none"><defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#bde0fe"/><stop offset=".7" stop-color="#fff1d0"/></linearGradient></defs><rect width="120" height="180" fill="url(#sky)"/><circle cx="90" cy="76" r="9" fill="#ffd97d"/><path d="M0 112l24 -22l20 16l26 -28l24 24l26 -16v94H0z" fill="#8fb8ca"/><path d="M0 128q32 -18 62 -3t58 -7v62H0z" fill="#9ac18b"/><path d="M0 150q40 -20 120 -4v34H0z" fill="#6a994e"/><path d="M52 180q16 -18 4 -28t16 -20" fill="none" stroke="#f2e8cf" stroke-width="5"/><g fill="#1f363d"><circle cx="61" cy="139" r="2"/><path d="M58.500 141h5l1 9h-2l-1.500 7h-1l.5 -7h-2z"/><path d="M63 143l7 -5" stroke="#7f4f24" stroke-width="1.400"/></g></svg><p>Joseph von Eichendorff</p><h1>Aus dem Leben eines Taugenichts</h1></div>${chapters('taugenichts.txt')}`
};
