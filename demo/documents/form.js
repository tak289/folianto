// A form. finish.py adds the fields to the PDF, at the same places as the boxes drawn here:
// name, kind, label, and the box in millimetres from the top left corner of the page.
const FIELDS = [
	['name', 'text', 'Name', 25, 77, 160, 9],
	['street', 'text', 'Street and number', 25, 97, 160, 9],
	['postcode', 'text', 'Postcode', 25, 117, 45, 9],
	['town', 'text', 'Town', 75, 117, 110, 9],
	['manuals', 'check', 'Manuals and invoices', 25, 145, 6, 6],
	['literature', 'check', 'Literature', 25, 155, 6, 6],
	['science', 'check', 'Science', 25, 165, 6, 6],
	['remarks', 'area', 'Remarks', 25, 187, 160, 35]
];
const place = (x, y) => `left:${x}mm;top:${y}mm`;

export default {
	path: 'special/form-library-card.pdf',
	title: 'Application for a library card',
	author: 'Folianto demo',
	language: 'en',
	form: FIELDS,
	fonts: ['source-sans-3/400', 'source-sans-3/600', 'source-sans-3/700'],
	css: `
		@page { size: A4; margin: 0 }
		body { font: 11pt/1.4 'Source Sans 3'; height: 297mm; position: relative }
		.top { background: #1b5e20; color: #fff; padding: 12mm 25mm; height: 42mm }
		h1 { font: 700 24pt 'Source Sans 3' } .label, .box, .note { position: absolute } .label { font-weight: 600 }
		.box { border: .3mm solid #1b5e20; background: #f1f8e9 } .signature { border-top: .3mm solid #000; width: 75mm; padding-top: 1mm }`,
	body: `<div class="top"><h1>Application for a library card</h1><p>Please fill in the form in the viewer or print it.</p></div>
		<p class="note" style="${place(25, 52)}">A library card is free of charge and valid for one year.</p>
		<p class="label" style="${place(25, 136)}">I would like to read</p>
		${FIELDS.map(([, kind, label, x, y, w, h]) => `<div class="box" style="${place(x, y)};width:${w}mm;height:${h}mm"></div>
			<div class="label" style="${kind === 'check' ? `${place(x + 9, y)};font-weight:400` : place(x, y - 6)}">${label}</div>`).join('')}
		<p class="note signature" style="${place(25, 250)}">Place, date</p><p class="note signature" style="${place(110, 250)}">Signature</p>`
};
