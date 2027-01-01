import createVerovioModule from 'verovio/wasm';
import { VerovioToolkit } from 'verovio/esm';

// Sheet music: the Prelude in C major, engraved by Verovio. Its bars, except for the last three,
// break up one chord of five notes, twice, in the same pattern.
const CHORDS = `
	c4 e4 g4 c5 e5 | c4 d4 a4 d5 f5 | b3 d4 g4 d5 f5 | c4 e4 g4 c5 e5 | c4 e4 a4 e5 a5
	c4 d4 f#4 a4 d5 | b3 d4 g4 d5 g5 | b3 c4 e4 g4 c5 | a3 c4 e4 g4 c5 | d3 a3 d4 f#4 c5
	g3 b3 d4 g4 b4 | g3 bb3 e4 g4 c#5 | f3 a3 d4 a4 d5 | f3 ab3 d4 f4 b4 | e3 g3 c4 g4 c5
	e3 f3 a3 c4 f4 | d3 f3 a3 c4 f4 | g2 d3 g3 b3 f4 | c3 e3 g3 c4 e4 | c3 g3 bb3 c4 e4
	f2 f3 a3 c4 e4 | f#2 c3 a3 c4 eb4 | ab2 f3 b3 c4 d4 | g2 f3 g3 b3 d4 | g2 e3 g3 c4 e4
	g2 d3 g3 c4 f4 | g2 d3 g3 b3 f4 | g2 eb3 a3 c4 f#4 | g2 e3 g3 c4 g4 | g2 d3 g3 c4 f4
	g2 d3 g3 b3 f4 | c2 c3 g3 bb3 e4`
	.trim()
	.split(/\s*[|\n]\s*/)
	.map((chord) => chord.split(' '));
const RUNS = [
	['c2', 'c3', 'f3 a3 c4 f4 c4 a3 c4 a3 f3 a3 f3 d3 f3 d3'],
	['c2', 'b2', 'g4 b4 d5 f5 d5 b4 d5 b4 g4 b4 d4 f4 e4 d4']
];

function note(name, duration, dots = '') {
	const [, pitch, accidental, octave] = /^([a-g])([#b]?)(\d)$/.exec(name);
	const sign = accidental && `accid="${accidental === '#' ? 's' : 'f'}"`;
	return `<note pname="${pitch}" oct="${octave}" dur="${duration}" ${dots} ${sign}/>`;
}
const beam = (notes) => `<beam>${notes.map((name) => note(name, 16)).join('')}</beam>`;
const layers = (...contents) => contents.map((c, i) => `<layer n="${i + 1}">${c}</layer>`).join('');
const REST = '<rest dur="16"/>';
const clef = (name) => (Number(name.at(-1)) < 4 ? '<clef shape="F" line="4"/>' : '<clef shape="G" line="2"/>');

const measures = [];
let current = clef('c4');
function measure(upper, lower, end = '') {
	const needed = clef(upper.match(/pname="(\w)" oct="(\d)"/).slice(1).join(''));
	const change = needed === current ? '' : needed;
	current = needed;
	measures.push(`<measure n="${measures.length + 1}" ${end}>
		<staff n="1"><layer n="1">${change}${upper}</layer></staff><staff n="2">${lower}</staff></measure>`);
}
for (const [bass, second, ...top] of CHORDS) {
	const half = `<rest dur="8"/>${beam([...top, ...top])}`;
	const held = `${REST}${note(second, 8, 'dots="1"')}${note(second, 4)}`;
	measure(half + half, layers(held.repeat(2), note(bass, 2).repeat(2)));
}
for (const [bass, second, run] of RUNS) {
	const notes = run.split(' ');
	measure(
		`<rest dur="8"/>${beam(notes.slice(0, 6))}${beam(notes.slice(6))}`,
		layers(`${REST}${note(second, 8, 'dots="1"')}${note(second, 2, 'dots="1"')}`, note(bass, 1))
	);
}
measure(
	`<chord dur="1">${['e4', 'g4', 'c5'].map((name) => note(name, 1)).join('')}</chord>`,
	layers(`<chord dur="1">${['c2', 'c3'].map((name) => note(name, 1)).join('')}</chord>`),
	'right="end"'
);

const mei = `<mei xmlns="http://www.music-encoding.org/ns/mei" meiversion="5.0"><music><body><mdiv><score>
	<scoreDef meter.sym="common" key.sig="0"><staffGrp symbol="brace" bar.thru="true">
	<staffDef n="1" lines="5" clef.shape="G" clef.line="2"/><staffDef n="2" lines="5" clef.shape="F" clef.line="4"/>
	</staffGrp></scoreDef><section>${measures.join('')}</section></score></mdiv></body></music></mei>`;

const toolkit = new VerovioToolkit(await createVerovioModule());
toolkit.setOptions({ pageWidth: 1800, pageHeight: 2350, scale: 40, header: 'none', footer: 'none', adjustPageHeight: false, svgViewBox: true });
toolkit.loadData(mei);
const pages = Array.from({ length: toolkit.getPageCount() }, (_, i) => toolkit.renderToSVG(i + 1));

export default {
	path: 'household/bach-prelude-c-major.pdf',
	title: 'Prelude in C major, BWV 846',
	author: 'Johann Sebastian Bach',
	language: 'en',
	fonts: ['eb-garamond/400', 'eb-garamond/400-italic'],
	css: `
		@page { size: A4; margin: 12mm 14mm; @bottom-center { content: counter(page); font: 10pt 'EB Garamond' } }
		header { text-align: center; font: 12pt 'EB Garamond'; position: relative; margin-bottom: 4mm }
		h1 { font: 400 26pt 'EB Garamond' } .composer { text-align: right; font-style: italic }
		.score + .score { break-before: page } svg { width: 100%; height: auto; display: block }`,
	body: `<header><h1>Prelude in C major</h1><p>from The Well-Tempered Clavier, Book I, BWV 846</p>
		<p class="composer">Johann Sebastian Bach (1685–1750)</p></header>
		${pages.map((svg) => `<div class="score">${svg}</div>`).join('')}`
};
