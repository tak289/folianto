import { chapters } from '../lib.js';

// A pamphlet of the American Revolution with the title page of its time.
export default {
	path: 'history/paine-common-sense.pdf',
	title: 'Common Sense',
	author: 'Thomas Paine',
	language: 'en',
	fonts: ['im-fell-english/400', 'im-fell-english/400-italic'],
	css: `
		@page { size: 130mm 205mm; margin: 17mm 16mm; background: #efe4cb; @top-center { content: '( ' counter(page) ' )'; font: 10pt 'IM Fell English' } } @page :first { @top-center { content: none } }
		body { font: 11pt/1.38 'IM Fell English'; color: #2a1d10 } .cover { height: 168mm; text-align: center; display: flex; flex-direction: column; justify-content: space-between; border-block: .8mm double #2a1d10; padding: 6mm 0; break-after: page } .cover h1 { font: 400 42pt/1 'IM Fell English'; letter-spacing: .06em } .cover p { text-indent: 0; text-align: center } .cover .big { font-size: 25pt; letter-spacing: .25em }
		section + section { break-before: page } h2 { font: 400 15pt/1.3 'IM Fell English'; text-align: center; padding: 4mm 0; margin-bottom: 5mm; border-block: .3mm solid #2a1d10 } p { text-align: justify; text-indent: 5mm } h2 + p { text-indent: 0 } h2 + p::first-letter { font-size: 38pt; line-height: .8; float: left; padding-right: 1.5mm } .table { font: 7pt/1.4 monospace; margin: 3mm 0 }`,
	body: `<div class="cover"><h1>COMMON SENSE;</h1><p>ADDRESSED TO THE</p><p class="big">INHABITANTS</p><p>OF</p><p class="big">AMERICA,</p><p><em>On the following interesting</em></p><p>SUBJECTS.</p><p>I. Of the Origin and Design of Government.<br>II. Of Monarchy and Hereditary Succession.<br>III. Thoughts on the present State of American Affairs.<br>IV. Of the present Ability of America.</p><p>PHILADELPHIA<br>MDCCLXXVI</p></div>${chapters('common-sense.txt')}`
};
