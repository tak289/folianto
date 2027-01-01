import assert from 'node:assert/strict';
import { test } from 'node:test';
import { blocks, escape, fontLinks, inline, page, paragraphs, prose, readText, sections, stanzas } from './lib.js';

test('escape and inline', () => {
	assert.equal(escape('a < b & c > d'), 'a &lt; b &amp; c &gt; d');
	assert.equal(inline('a _very_ <b>'), 'a <em>very</em> &lt;b&gt;');
});

test('blocks, paragraphs and stanzas', () => {
	assert.deepEqual(blocks('\na\nb  \n\n \nc\n'), ['a\nb', 'c']);
	assert.equal(paragraphs('a\n b\n\nc'), '<p>a b</p>\n<p>c</p>');
	assert.equal(stanzas('a\nb'), '<p class="stanza">a<br>b</p>');
});

test('sections', () => {
	assert.deepEqual(sections('x\nI.\na\nII.\nb', /^[IVX]+\.$/), [
		{ heading: null, text: 'x' },
		{ heading: 'I.', text: 'a' },
		{ heading: 'II.', text: 'b' }
	]);
	assert.deepEqual(sections('\nI.\na', /^I\.$/), [{ heading: 'I.', text: 'a' }]);
});

test('page with fonts', () => {
	const html = page({ title: 'A & B', language: 'de', fonts: ['inter/400'], css: 'p{}', body: 'x' });
	assert.match(html, /<html lang="de">[^]*<title>A &amp; B<\/title>[^]*inter\/400\.css/);
	assert.match(fontLinks(['inter/700']), /^<link rel="stylesheet" href="file:.*700\.css">$/);
});

test('readText reads from texts/', () => {
	assert.throws(() => readText('missing.txt'), /ENOENT/);
});

test('prose sets indented blocks, tables and side notes apart', () => {
	assert.equal(prose('One[2]\ntwo'), '<p>One<sup>2</sup> two</p>');
	assert.equal(prose('Song:\n\n    a\n    b'), '<p>Song:</p>\n<p class="inset">a<br>b</p>');
	assert.equal(prose('ships     100\nguns      20'), '<pre class="table">ships     100\nguns      20</pre>');
	assert.equal(prose('[Sidenote: Open\nwindows.]'), '<aside>Open\nwindows.</aside>');
});
