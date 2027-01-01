// Ancient Greek with all its accents.
const LINES = `Ἄνδρα μοι ἔννεπε, Μοῦσα, πολύτροπον, ὃς μάλα πολλὰ
πλάγχθη, ἐπεὶ Τροίης ἱερὸν πτολίεθρον ἔπερσεν·
πολλῶν δ᾽ ἀνθρώπων ἴδεν ἄστεα καὶ νόον ἔγνω,
πολλὰ δ᾽ ὅ γ᾽ ἐν πόντῳ πάθεν ἄλγεα ὃν κατὰ θυμόν,
ἀρνύμενος ἥν τε ψυχὴν καὶ νόστον ἑταίρων.
ἀλλ᾽ οὐδ᾽ ὣς ἑτάρους ἐρρύσατο, ἱέμενός περ·
αὐτῶν γὰρ σφετέρῃσιν ἀτασθαλίῃσιν ὄλοντο,
νήπιοι, οἳ κατὰ βοῦς Ὑπερίονος Ἠελίοιο
ἤσθιον· αὐτὰρ ὁ τοῖσιν ἀφείλετο νόστιμον ἦμαρ.
τῶν ἁμόθεν γε, θεά, θύγατερ Διός, εἰπὲ καὶ ἡμῖν.`.split('\n');
const key = Array.from({ length: 14 }, (_, i) => `<path d="M${i * 20} 18V2H${i * 20 + 16}V14H${i * 20 + 6}V8H${i * 20 + 11}" />`).join('');
const border = `<svg viewBox="-1 0 280 20" fill="none" stroke="#1f4e79" stroke-width="2">${key}</svg>`;

export default {
	path: 'literature/greek-odyssey-opening.pdf',
	title: 'Ὀδύσσεια – Α 1–10',
	author: 'Ὅμηρος',
	language: 'el',
	fonts: ['gfs-didot/400'],
	css: `
		@page { size: A4 landscape; margin: 0 } body { font: 19pt/1.75 'GFS Didot'; height: 210mm; padding: 14mm 30mm; color: #1f4e79; background: #fbfdff; display: flex; flex-direction: column; justify-content: space-between }
		h1 { font: 400 40pt 'GFS Didot'; letter-spacing: .3em; text-align: center } ol { margin: 0; padding-left: 16mm; color: #222 } li::marker { font-size: 11pt; color: #1f4e79 } svg { width: 100% }`,
	body: `${border}<h1>ΟΔΥΣΣΕΙΑ</h1><ol>${LINES.map((line) => `<li>${line}</li>`).join('')}</ol>${border}`
};
