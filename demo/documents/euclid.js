// Geometry in colours, in the spirit of Oliver Byrne's edition of 1847. Texts and drawings are
// made for this demo.
const [RED, BLUE, YELLOW, BLACK] = ['#d42a20', '#0e638e', '#fac22b', '#1a1a1a'];
const svg = (viewBox, content) => `<svg viewBox="${viewBox}">${content}</svg>`;
const line = (x1, y1, x2, y2, colour) =>
	`<path d="M${x1} ${y1}L${x2} ${y2}" stroke="${colour}" stroke-width="3"/>`;
const shape = (points, colour) => `<polygon points="${points}" fill="${colour}"/>`;
const word = (content, colour) => `<b style="color:${colour}">${content}</b>`;

const PROPOSITIONS = [
	['I', 'On a given straight line to draw an equilateral triangle.',
		svg('0 0 220 150', `<circle cx="80" cy="75" r="60" fill="none" stroke="${BLUE}" stroke-width="3"/>
			<circle cx="140" cy="75" r="60" fill="none" stroke="${RED}" stroke-width="3"/>
			${line(80, 75, 140, 75, BLACK)}${line(80, 75, 110, 23, YELLOW)}${line(140, 75, 110, 23, RED)}`),
		`Let the ${word('black line', BLACK)} be given. Around its left end draw the ${word('blue circle', BLUE)}, and around its right end the ${word('red circle', RED)}, each with the given line as its radius. From the point where the circles cut each other draw the ${word('yellow', '#b98a00')} and the ${word('red line', RED)} to the ends of the given line.`,
		'The yellow line equals the black one, for both are radii of the blue circle. The red line equals the black one, for both are radii of the red circle. Things that are equal to the same thing are equal to each other. Therefore all three sides are equal, and the triangle is equilateral.'],
	['V', 'In an isosceles triangle the angles at the base are equal.',
		svg('0 0 220 150', `<path d="M60 130L78 130A18 18 0 0 0 67 113Z" fill="${RED}"/><path d="M160 130L142 130A18 18 0 0 1 153 113Z" fill="${YELLOW}"/>
			${line(60, 130, 110, 15, BLUE)}${line(160, 130, 110, 15, BLUE)}${line(60, 130, 160, 130, BLACK)}`),
		`Let the two ${word('blue lines', BLUE)} be equal. Then the ${word('red angle', RED)} is equal to the ${word('yellow angle', '#b98a00')}.`,
		'Turn the triangle over and lay it on its first position. The point stays where it is, and each blue side falls on the other, because they are equal. The base then falls on itself, and the red angle covers the yellow one. Therefore they are equal.'],
	['XXXII', 'The three angles of a triangle are together equal to two right angles.',
		svg('0 0 220 150', `<path d="M35 125L63 125A28 28 0 0 0 54 104Z" fill="${RED}"/><path d="M185 125L157 125A28 28 0 0 1 170 101Z" fill="${BLUE}"/>
			<path d="M140 22L120 42A28 28 0 0 0 151 48Z" fill="${YELLOW}"/><path d="M140 22L112 22A28 28 0 0 0 120 42Z" fill="${RED}"/>
			<path d="M140 22L168 22A28 28 0 0 1 151 48Z" fill="${BLUE}"/>
			${line(35, 125, 140, 22, BLACK)}${line(140, 22, 185, 125, BLACK)}${line(35, 125, 185, 125, BLACK)}${line(60, 22, 210, 22, YELLOW)}`),
		`Through the top of the triangle draw the ${word('yellow line', '#b98a00')} parallel to the base.`,
		'The two red angles are equal, and so are the two blue ones, because they lie between parallel lines. At the top the red, the yellow and the blue angle fill one side of a straight line. Therefore the three angles of the triangle are together equal to two right angles.'],
	['XLVII', 'In a right-angled triangle the square on the longest side is equal to the squares on the other two sides.',
		svg('0 0 300 300', `${shape('100,150 200,150 200,250 100,250', BLUE)}${shape('164,102 100,150 52,86 116,38', RED)}${shape('164,102 200,150 248,114 212,66', YELLOW)}
			${shape('100,150 200,150 164,102', BLACK)}<path d="M164 102L164 250" stroke="#fff" stroke-width="2" stroke-dasharray="5 4"/>`),
		`The ${word('blue square', BLUE)} is as large as the ${word('red', RED)} and the ${word('yellow square', '#b98a00')} together.`,
		'Drop a line from the right angle through the blue square. It divides the square into two rectangles. Each of them is equal to the square on the side above it: both are twice as large as a triangle with the same base between the same parallels, and the two triangles are equal. Therefore the whole blue square is equal to the red and the yellow square together.']
];

export default {
	path: 'science/euclid-in-colours.pdf',
	title: 'Four Propositions of Euclid in Colours',
	author: 'after Euclid and Oliver Byrne',
	language: 'en',
	fonts: ['eb-garamond/400', 'eb-garamond/400-italic', 'eb-garamond/700'],
	css: `
		@page { size: 190mm 235mm; margin: 16mm 18mm }
		body { font: 15pt/1.45 'EB Garamond' } article, .cover { break-after: page; height: 200mm } article:last-child { break-after: auto }
		.cover { display: grid; place-content: center; text-align: center; gap: 8mm } .cover h1 { font: 400 34pt/1.1 'EB Garamond' }
		.cover svg { width: 90mm; margin: auto }
		h2 { font: 400 13pt 'EB Garamond'; letter-spacing: .2em; text-align: center }
		h3 { font: italic 400 20pt/1.3 'EB Garamond'; margin: 5mm 0 } article svg { float: right; width: 78mm; margin: 0 0 5mm 7mm }
		p { margin-bottom: 4mm } .first::first-letter { font-size: 52pt; line-height: .8; float: left; padding-right: 2mm; color: ${RED} }
		.end { text-align: right; font-style: italic }`,
	body: `<div class="cover"><h1>Four Propositions<br>of Euclid</h1>
		<svg viewBox="0 0 90 90">${shape('0,90 45,0 90,90', YELLOW)}<circle cx="45" cy="60" r="28" fill="${RED}"/>${shape('25,90 65,90 65,50 25,50', BLUE)}</svg>
		<p>in which coloured diagrams are used<br>instead of letters</p></div>
		${PROPOSITIONS.map(([number, claim, figure, construction, proof]) => `<article><h2>BOOK I. PROP. ${number}</h2>
			<h3>${claim}</h3>${figure}<p class="first">${construction}</p><p>${proof}</p><p class="end">Q. E. D.</p></article>`).join('')}`
};
