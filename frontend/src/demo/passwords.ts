/** Password hashes, so that a password a visitor chooses is not stored as it is. */

const ITERATIONS = 20_000;

const hex = (bytes: Uint8Array): string =>
	[...bytes].map((byte) => byte.toString(16).padStart(2, '0')).join('');

async function derive(password: string, salt: string): Promise<string> {
	const encoder = new TextEncoder();
	const key = await crypto.subtle.importKey('raw', encoder.encode(password), 'PBKDF2', false, [
		'deriveBits'
	]);
	const bits = await crypto.subtle.deriveBits(
		{ name: 'PBKDF2', hash: 'SHA-256', salt: encoder.encode(salt), iterations: ITERATIONS },
		key,
		256
	);
	return hex(new Uint8Array(bits));
}

export async function hashPassword(password: string): Promise<string> {
	const salt = hex(crypto.getRandomValues(new Uint8Array(16)));
	return `${salt}:${await derive(password, salt)}`;
}

export async function verifyPassword(hash: string, password: string): Promise<boolean> {
	const [salt, expected] = hash.split(':');
	return (await derive(password, salt)) === expected;
}
