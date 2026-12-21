// Print the Vitest coverage summary (coverage/coverage-summary.json) as a Markdown table,
// e.g. for the GitHub Actions job summary.
import { readFileSync } from 'node:fs';

const summary = JSON.parse(readFileSync('coverage/coverage-summary.json', 'utf8'));
const metrics = ['statements', 'branches', 'functions', 'lines'];
const cell = (m) => `${m.pct}% (${m.covered}/${m.total})`;
const rows = Object.entries(summary).map(([file, data]) => {
	const name = file === 'total' ? '**Total**' : file.replace(`${process.cwd()}/`, '');
	return `| ${name} | ${metrics.map((m) => cell(data[m])).join(' | ')} |`;
});
console.log(
	[
		'### Frontend coverage',
		'',
		`| File | ${metrics.join(' | ')} |`,
		`|---|${metrics.map(() => '---').join('|')}|`,
		...rows
	].join('\n')
);
