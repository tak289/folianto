// An invoice. Company, customer and numbers are made up.
const ITEMS = [['Kaffeevollautomat Nordwind KM-4200', 1, 549], ['Entkalker DK-20, 500 ml', 3, 8.9], ['Kaffeebohnen „Hafenröstung“, 1 kg', 2, 17.5], ['Versand', 1, 5.9]];
const euro = (value) => `${value.toFixed(2).replace('.', ',')} €`;
const total = ITEMS.reduce((sum, [, count, price]) => sum + count * price, 0);
const net = total / 1.19;

export default {
	path: 'household/invoices/2026/2026-03-14_Rechnung_Beispielhandel.pdf',
	title: 'Rechnung RE-2026-0314',
	author: 'Beispielhandel GmbH',
	language: 'de',
	fonts: ['ibm-plex-sans/400', 'ibm-plex-sans/600', 'ibm-plex-sans/700'],
	css: `
		@page { size: A4; margin: 0 } body { font: 10pt/1.5 'IBM Plex Sans'; height: 297mm; padding: 20mm 20mm 14mm 25mm; display: flex; flex-direction: column }
		header { display: flex; justify-content: space-between; align-items: center } .logo { font: 700 20pt 'IBM Plex Sans'; color: #6a1b9a }
		.address { margin: 22mm 0 12mm; display: flex; justify-content: space-between } h1 { font: 700 18pt 'IBM Plex Sans'; margin-bottom: 4mm }
		table { width: 100%; border-collapse: collapse; margin: 6mm 0 } th { background: #6a1b9a; color: #fff; text-align: left } th, td { padding: 2.2mm } td { border-bottom: .2mm solid #ccc }
		.number { text-align: right } .sum td { border: 0; padding: 1mm 2.2mm } .total td { font: 700 12pt 'IBM Plex Sans'; border-top: .5mm solid #6a1b9a }
		footer { margin-top: auto; border-top: .2mm solid #999; padding-top: 3mm; font-size: 8pt; display: flex; justify-content: space-between; color: #555 }`,
	body: `<header><div class="logo">◆ Beispielhandel</div><div>Musterweg 7 · 12345 Musterstadt</div></header>
		<div class="address"><div>Erika Beispiel<br>Hauptstraße 1<br>54321 Beispielhausen</div><div>Rechnungsnummer: <b>RE-2026-0314</b><br>Kundennummer: 100042<br>Rechnungsdatum: 14.03.2026<br>Lieferdatum: 12.03.2026</div></div>
		<h1>Rechnung</h1><p>Vielen Dank für Ihre Bestellung. Wir berechnen Ihnen:</p>
		<table><tr><th>Pos.</th><th>Artikel</th><th class="number">Menge</th><th class="number">Einzelpreis</th><th class="number">Betrag</th></tr>
		${ITEMS.map(([name, count, price], i) => `<tr><td>${i + 1}</td><td>${name}</td><td class="number">${count}</td><td class="number">${euro(price)}</td><td class="number">${euro(count * price)}</td></tr>`).join('')}
		<tr class="sum"><td colspan="4" class="number">Nettobetrag</td><td class="number">${euro(net)}</td></tr><tr class="sum"><td colspan="4" class="number">Umsatzsteuer 19 %</td><td class="number">${euro(total - net)}</td></tr>
		<tr class="total"><td colspan="4" class="number">Gesamtbetrag</td><td class="number">${euro(total)}</td></tr></table>
		<p>Bitte überweisen Sie den Gesamtbetrag innerhalb von 14 Tagen. Sie haben zwei Jahre Gewährleistung; bewahren Sie diese Rechnung bitte als Nachweis auf.</p>
		<footer><div>Beispielhandel GmbH<br>Geschäftsführung: Max Mustermann</div><div>Frei erfundenes Muster<br>keine echte Rechnung</div><div>www.example.com<br>rechnung@example.com</div></footer>`
};
