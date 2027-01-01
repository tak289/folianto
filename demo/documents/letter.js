// A typed letter that exists only as a scan: a picture without text, to be recognised by OCR.
export default {
	path: 'special/scanned-letter-1962.pdf',
	title: null,
	author: null,
	language: 'en',
	scan: { width: 827, height: 1169 },
	fonts: ['courier-prime/400', 'courier-prime/700'],
	css: `
		html { background: #e9e4d6; overflow: hidden }
		body { width: 827px; height: 1169px; padding: 90px 95px; font: 17px/1.65 'Courier Prime'; color: #26241f; transform: rotate(.6deg); filter: contrast(.9) blur(.25px) }
		body::after { content: ''; position: absolute; inset: 0; background: linear-gradient(90deg, rgb(0 0 0 / 18%), transparent 4%, transparent 97%, rgb(0 0 0 / 10%)) }
		.head { text-align: center; font-weight: 700; letter-spacing: .15em; border-bottom: 2px solid; padding-bottom: 12px; margin-bottom: 40px } .right { text-align: right } p { margin: 0 0 20px }
		.stamp { position: absolute; right: 90px; top: 210px; border: 3px solid #8c2f2f; color: #8c2f2f; padding: 6px 12px; transform: rotate(-9deg); opacity: .75; font-weight: 700 }
		.hole { position: absolute; left: 26px; width: 26px; height: 26px; border-radius: 50%; background: #77736a }`,
	body: `<div class="hole" style="top:420px"></div><div class="hole" style="top:720px"></div><div class="stamp">RECEIVED 7 MAY 1962</div>
		<div class="head">HARBOUR LIGHTHOUSE SOCIETY</div><p>To the Secretary<br>Maritime Museum<br>Northport</p><p class="right">Northport, 4 May 1962</p>
		<p>Dear Madam,</p>
		<p>Thank you for your letter of 27 April. The society is pleased to lend the museum the old lighthouse lamp for your summer exhibition.</p>
		<p>The lamp was made in 1871 and was in use until the electric light was installed in 1924. It weighs about forty kilograms. Please send two strong men and a covered van.</p>
		<p>The keeper's logbooks can also be borrowed. They describe the great storm of November 1893, when the lamp burned for three days without a pause.</p>
		<p>We ask you to insure the lamp for the time of the exhibition and to return it before the end of September.</p>
		<p>Yours faithfully,</p><p><br>A. Fairweather<br>Chairman</p>`
};
