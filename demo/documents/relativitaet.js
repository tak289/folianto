import { chapters } from '../lib.js';

// A scientific book on squared paper, with formulas and two parts.
export default {
	path: 'science/einstein-relativitaetstheorie-gemeinverstaendlich-1917.pdf',
	title: 'Über die spezielle und die allgemeine Relativitätstheorie (gemeinverständlich)',
	author: 'Albert Einstein',
	language: 'de',
	fonts: ['stix-two-text/400', 'stix-two-text/400-italic', 'stix-two-text/700', 'space-grotesk/700'],
	css: `
		@page { size: 155mm 230mm; margin: 22mm 21mm; @bottom-right { content: counter(page); font: 700 9pt 'Space Grotesk' } } @page :first { margin: 0; @bottom-right { content: none } }
		body { font: 10pt/1.5 'STIX Two Text' } .cover { height: 230mm; background: linear-gradient(#a7c7e799 .2mm, transparent .2mm) 0 0 / 5mm 5mm, linear-gradient(90deg, #a7c7e799 .2mm, transparent .2mm) 0 0 / 5mm 5mm, #f8fbff; padding: 20mm; display: flex; flex-direction: column; justify-content: space-between; break-after: page; color: #14213d } .cover h1 { font: 700 27pt/1.15 'Space Grotesk'; hyphens: none } .cover p { font: 700 13pt 'Space Grotesk'; text-indent: 0 } .part { font: 700 19pt/1.25 'Space Grotesk'; margin: 14mm 0 12mm; break-before: page; break-after: avoid; hyphens: none }
		h2 { font: 700 12pt/1.35 'Space Grotesk'; margin: 8mm 0 3mm; break-after: avoid; hyphens: none } p { text-align: justify; text-indent: 4mm } h2 + p { text-indent: 0 } .inset { text-align: center; text-indent: 0; margin: 3.5mm 0; font-size: 11pt } .table { font: 11pt 'STIX Two Text'; text-align: center; margin: 3.5mm 0 }`,
	body: `<div class="cover"><p>A. Einstein</p><svg viewBox="0 0 120 100" fill="none" stroke="#14213d" stroke-width="1.500"><path d="M12 92V8M12 92H114M6 14l6 -8l6 8M107 86l8 6l-8 6"/><path d="M12 92L44 14M12 92L106 60" stroke="#d62828"/><path d="M12 92L92 12" stroke-dasharray="4 3" stroke="#f77f00"/><text x="20" y="12" font-size="9" fill="#14213d" stroke="none">t</text><text x="106" y="84" font-size="9" fill="#14213d" stroke="none">x</text></svg><h1>Über die spezielle und die allgemeine Relativitäts&shy;theorie</h1><p>Gemeinverständlich · 1917</p></div>${chapters('relativitaet.txt').replace(/<p>## (.*?)<\/p>/g, '<div class="part">$1</div>')}`
};
