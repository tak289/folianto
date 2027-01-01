// A one-page poster in wood type.
export default {
	path: 'history/gettysburg-address.pdf',
	title: 'The Gettysburg Address',
	author: 'Abraham Lincoln',
	language: 'en',
	fonts: ['bebas-neue/400', 'playfair-display/400', 'playfair-display/700-italic', 'playfair-display/900'],
	css: `
		@page { size: 297mm 420mm; margin: 0 }
		body { height: 420mm; padding: 18mm 22mm; background: #14213d; color: #fff; display: flex;
			flex-direction: column; justify-content: space-between; text-align: center }
		.kicker { font: 24pt 'Bebas Neue'; letter-spacing: .35em; color: #fca311 }
		h1 { font: 900 112pt/.9 'Playfair Display' } h1 small { display: block; font-size: 51pt }
		p { font: 17.5pt/1.5 'Playfair Display'; text-align: justify; margin-bottom: 4mm }
		.lead { font: 64pt/1 'Bebas Neue'; text-align: center; color: #fca311 }
		strong { font: 58pt/1.02 'Bebas Neue'; display: block; text-align: center; color: #fca311; margin-top: 5mm }
		footer { border-top: 1.5mm solid #fca311; padding-top: 4mm; font: italic 700 18pt 'Playfair Display' }`,
	body: `<div><div class="kicker">November 19, 1863</div><h1>Gettysburg<small>Address</small></h1></div>
		<div><p class="lead">Four score and seven years ago</p>
		<p>our fathers brought forth on this continent, a new nation, conceived in Liberty, and dedicated to the proposition that all men are created equal.</p>
		<p>Now we are engaged in a great civil war, testing whether that nation, or any nation so conceived and so dedicated, can long endure. We are met on a great battle-field of that war. We have come to dedicate a portion of that field, as a final resting place for those who here gave their lives that that nation might live. It is altogether fitting and proper that we should do this.</p>
		<p>But, in a larger sense, we can not dedicate—we can not consecrate—we can not hallow—this ground. The brave men, living and dead, who struggled here, have consecrated it, far above our poor power to add or detract. The world will little note, nor long remember what we say here, but it can never forget what they did here. It is for us the living, rather, to be dedicated here to the unfinished work which they who fought here have thus far so nobly advanced. It is rather for us to be here dedicated to the great task remaining before us—that from these honored dead we take increased devotion to that cause for which they gave the last full measure of devotion—that we here highly resolve that these dead shall not have died in vain—that this nation, under God, shall have a new birth of freedom—and that <strong>government of the people, by the people, for the people, shall not perish from the earth.</strong></p></div>
		<footer>Abraham Lincoln · Soldiers’ National Cemetery, Pennsylvania</footer>`
};
