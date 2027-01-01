// A device manual in two languages with diagrams, tables and warnings. The device is made up.
const LANGUAGES = {
	en: {
		name: 'English', title: 'Operating instructions',
		safety: ['Safety', 'Read these instructions before you use the coffee machine and keep them.', ['Risk of electric shock: pull the plug before you clean the machine.', 'Risk of burns: the brewing unit and the steam are hot.', 'Children may use the machine only when supervised.']],
		parts: ['Overview', ['Water tank (1.8 litres)', 'Display and dial', 'Coffee outlet, adjustable in height', 'Drip tray', 'Bean container with lid']],
		brew: ['Making coffee', ['Fill the water tank with fresh, cold water.', 'Fill the bean container. Do not use ground or caramelised beans.', 'Press the power button. The machine heats up and rinses itself.', 'Place a cup under the outlet and choose the strength with the dial.', 'Press the dial to start brewing.']],
		descale: ['Descaling', 'Descale the machine when the display shows “CALC”, at the latest every three months. Use only the descaler DK-20, never vinegar. The programme takes about 25 minutes and must not be interrupted.'],
		faults: ['Troubleshooting', ['Display', 'Cause', 'Remedy'], [['E01', 'Water tank empty or not in place', 'Fill and insert the tank'], ['E04', 'Brewing unit blocked', 'Take out the unit and rinse it with warm water'], ['E11', 'Temperature sensor faulty', 'Contact customer service'], ['CALC', 'Limescale in the system', 'Start the descaling programme']]],
		data: ['Technical data', [['Model', 'Nordwind KM-4200'], ['Voltage', '220–240 V, 50/60 Hz'], ['Power', '1450 W'], ['Pump pressure', '15 bar'], ['Dimensions (W × H × D)', '262 × 385 × 430 mm'], ['Weight', '9.4 kg']]]
	},
	de: {
		name: 'Deutsch', title: 'Bedienungsanleitung',
		safety: ['Sicherheit', 'Lesen Sie diese Anleitung, bevor Sie den Kaffeevollautomaten benutzen, und bewahren Sie sie auf.', ['Stromschlaggefahr: Ziehen Sie vor dem Reinigen den Netzstecker.', 'Verbrennungsgefahr: Die Brüheinheit und der Dampf sind heiß.', 'Kinder dürfen das Gerät nur unter Aufsicht benutzen.']],
		parts: ['Übersicht', ['Wassertank (1,8 Liter)', 'Display und Drehregler', 'Kaffeeauslauf, höhenverstellbar', 'Abtropfschale', 'Bohnenbehälter mit Deckel']],
		brew: ['Kaffee zubereiten', ['Füllen Sie den Wassertank mit frischem, kaltem Wasser.', 'Füllen Sie den Bohnenbehälter. Verwenden Sie keine gemahlenen oder karamellisierten Bohnen.', 'Drücken Sie die Ein-Taste. Das Gerät heizt auf und spült sich selbst.', 'Stellen Sie eine Tasse unter den Auslauf und wählen Sie die Stärke mit dem Drehregler.', 'Drücken Sie den Drehregler, um den Brühvorgang zu starten.']],
		descale: ['Entkalken', 'Entkalken Sie das Gerät, wenn das Display „CALC“ anzeigt, spätestens alle drei Monate. Verwenden Sie nur den Entkalker DK-20, niemals Essig. Das Programm dauert etwa 25 Minuten und darf nicht unterbrochen werden.'],
		faults: ['Störungen beheben', ['Anzeige', 'Ursache', 'Abhilfe'], [['E01', 'Wassertank leer oder nicht eingesetzt', 'Tank füllen und einsetzen'], ['E04', 'Brüheinheit blockiert', 'Brüheinheit entnehmen und mit warmem Wasser abspülen'], ['E11', 'Temperaturfühler defekt', 'Kundendienst anrufen'], ['CALC', 'Kalk im System', 'Entkalkungsprogramm starten']]],
		data: ['Technische Daten', [['Modell', 'Nordwind KM-4200'], ['Spannung', '220–240 V, 50/60 Hz'], ['Leistung', '1450 W'], ['Pumpendruck', '15 bar'], ['Maße (B × H × T)', '262 × 385 × 430 mm'], ['Gewicht', '9,4 kg']]]
	}
};
const MACHINE = `<svg viewBox="0 0 200 210" fill="#fff" stroke="#111" stroke-width="2">
	<rect x="40" y="40" width="110" height="140" rx="8"/><rect x="150" y="55" width="22" height="115" rx="4" fill="#dff1f7"/><path d="M60 40l8-22h54l8 22z"/>
	<rect x="52" y="52" width="86" height="28" rx="3" fill="#e9eef0"/><circle cx="122" cy="66" r="9"/><rect x="82" y="92" width="26" height="22" rx="3"/>
	<path d="M84 135h22v16a8 8 0 0 1-8 8h-6a8 8 0 0 1-8-8z"/><path d="M36 180h120v12H36z" fill="#e9eef0"/>
	<g fill="#00838f" stroke="none">${[[184, 110], [26, 62], [68, 104], [24, 190], [140, 22]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="9"/>`).join('')}</g>
	<g fill="#fff" stroke="none" font-size="11" font-weight="700" text-anchor="middle">${[[184, 110], [26, 62], [68, 104], [24, 190], [140, 22]].map(([x, y], i) => `<text x="${x}" y="${y + 4}">${i + 1}</text>`).join('')}</g></svg>`;
const items = (tag, list) => `<${tag}>${list.map((text) => `<li>${text}</li>`).join('')}</${tag}>`;
const rows = (list) => list.map((cells) => `<tr>${cells.map((cell) => `<td>${cell}</td>`).join('')}</tr>`).join('');

export default {
	path: 'household/manuals/Nordwind_KM-4200_manual.pdf',
	// As in many real manuals, the title in the file says nothing; the file name does.
	title: 'Bedienungsanleitung',
	author: null,
	language: 'en',
	fonts: ['inter/400', 'inter/600', 'inter/800'],
	css: `
		@page { size: A5; margin: 14mm 12mm 16mm; @bottom-right { content: counter(page); font: 600 8pt Inter } @bottom-left { content: 'KM-4200'; font: 8pt Inter; color: #666 } }
		@page cover { margin: 0; @bottom-right { content: none } @bottom-left { content: none } }
		body { font: 9pt/1.5 Inter } .cover { page: cover; height: 210mm; padding: 14mm; background: #00838f; color: #fff; display: flex; flex-direction: column; justify-content: space-between }
		.cover h1 { font: 800 30pt/1.1 Inter } .cover svg { width: 88mm; margin: auto }
		section.language { break-before: page } .tab { background: #00838f; color: #fff; padding: 1mm 3mm; font-weight: 600; float: right }
		h1 { font: 800 17pt/1.3 Inter } h2 { font: 600 12pt Inter; color: #00838f; margin: 6mm 0 2mm; break-after: avoid }
		.warning { border: .6mm solid #e65100; border-left-width: 3mm; padding: 2mm 3mm; break-inside: avoid } .warning ul { margin: 1mm 0; padding-left: 4mm }
		.overview { display: grid; grid-template-columns: 1fr 1fr; align-items: center; break-inside: avoid } ol { padding-left: 5mm; margin: 0 } li { margin: 1mm 0 }
		table { width: 100%; border-collapse: collapse; break-inside: avoid } td, th { border-bottom: .2mm solid #bbb; padding: 1.3mm; text-align: left; vertical-align: top }`,
	body: `<div class="cover"><div><p>NORDWIND</p><h1>KM-4200</h1><p>Coffee machine · Kaffeevollautomat</p></div>${MACHINE}<p>Operating instructions<br>Bedienungsanleitung</p></div>
		${Object.entries(LANGUAGES).map(([code, t]) => `<section class="language" lang="${code}"><span class="tab">${code.toUpperCase()}</span><h1>${t.title}</h1>
			<h2>${t.safety[0]}</h2><p>${t.safety[1]}</p><div class="warning">⚠ ${items('ul', t.safety[2])}</div>
			<h2>${t.parts[0]}</h2><div class="overview">${MACHINE}${items('ol', t.parts[1])}</div>
			<h2>${t.brew[0]}</h2>${items('ol', t.brew[1])}<h2>${t.descale[0]}</h2><p>${t.descale[1]}</p>
			<h2>${t.faults[0]}</h2><table><tr>${t.faults[1].map((cell) => `<th>${cell}</th>`).join('')}</tr>${rows(t.faults[2])}</table>
			<h2>${t.data[0]}</h2><table>${rows(t.data[1])}</table></section>`).join('')}`
};
