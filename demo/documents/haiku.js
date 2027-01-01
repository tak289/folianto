// Japanese, set in vertical lines from right to left.
const HAIKU = [
	['古池や', '蛙飛びこむ', '水の音'], ['閑さや', '岩にしみ入る', '蝉の声'], ['夏草や', '兵どもが', '夢の跡'],
	['荒海や', '佐渡によこたふ', '天河'], ['五月雨を', 'あつめて早し', '最上川'], ['旅に病んで', '夢は枯野を', 'かけ廻る']
];
export default {
	path: 'special/japanese-basho-haiku.pdf',
	title: '芭蕉 六句',
	author: '松尾芭蕉',
	language: 'ja',
	fonts: ['zen-old-mincho/400', 'zen-old-mincho/700'],
	css: `
		@page { size: 210mm 148mm; margin: 0 }
		body { font: 19pt/1.5 'Zen Old Mincho'; writing-mode: vertical-rl }
		section { width: 210mm; height: 148mm; padding: 20mm 30mm; break-after: page; display: flex; flex-direction: column; justify-content: center; background: linear-gradient(200deg, #fdf7ec, #f3e3d3) }
		section:last-child { break-after: auto } h1 { font: 700 40pt 'Zen Old Mincho' } .sun { position: absolute; width: 34mm; height: 34mm; border-radius: 50%; background: #c8102e; opacity: .85 }
		p:nth-child(3n + 2) { padding-top: 14mm } p:nth-child(3n) { padding-top: 28mm; margin-left: 9mm }`,
	body: `<section><h1>芭蕉　六句</h1><p>松尾芭蕉</p></section>${[HAIKU.slice(0, 3), HAIKU.slice(3)].map((poems) => `<section>${poems.flat().map((line) => `<p>${line}</p>`).join('')}</section>`).join('')}`
};
