# Security of an installation

What Folianto does to protect an installation, and what is left to you. To report a
vulnerability, see
[SECURITY.md](https://github.com/tak289/folianto/blob/main/SECURITY.md).

## First start

Whoever creates the first administrator controls the installation, so the setup wizard asks for
a code that only someone with access to the server knows. The server logs it at every start
until the setup is done, and `folianto setup-code` prints it:

```sh
docker compose exec app folianto setup-code     # Docker Compose
sudo folianto setup-code                        # packages
```

For automated installations, set the code yourself with `FOLIANTO_SETUP_CODE`.

The compose stack publishes Folianto only on the machine itself. Set `FOLIANTO_PUBLISH_ADDRESS`
in `deploy/.env` to reach it from other machines, and use HTTPS then: with plain HTTP, passwords
and sessions can be read on the way.

## HTTPS and the session cookie

The session cookie is limited to HTTPS when Folianto serves HTTPS itself, when
`FOLIANTO_PUBLIC_URL` starts with `https://`, or when a trusted reverse proxy says that the
login came in over HTTPS. Browsers then do not send the cookie over plain HTTP, so logging in at
an `http://` address of the same installation does not work. `FOLIANTO_COOKIE_SECURE=true` or
`false` overrides this.

## Logins

Wrong passwords are counted for 15 minutes:

- After 10 failures for a user name from one address, that address cannot try this name again
  until the oldest failure is 15 minutes old (`FOLIANTO_LOGIN_MAX_FAILURES`).
- After 100 failures from one address, whatever the names, that address cannot log in at all
  (`FOLIANTO_LOGIN_MAX_FAILURES_PER_ADDRESS`).

`0` switches a limit off. Nobody can lock a user out from another address. IPv6 clients are
counted per /64 network. The counters are forgotten when the server restarts. The answer to a
blocked login is `429 Too Many Requests` with a `Retry-After` header, and it says nothing about
whether the user exists. Refused logins take at least half a second for the same reason.

## Behind a reverse proxy

Folianto needs the address of the real client to count failed logins, and the original scheme
to know whether the client uses HTTPS. It believes the headers `X-Forwarded-For` and
`X-Forwarded-Proto` only from the proxies in `FOLIANTO_TRUSTED_PROXIES`, a JSON list of
addresses and networks. The default is the same machine (`["127.0.0.1", "::1"]`). In a container,
the proxy usually has another address, for example one of the Docker network:

```ini
FOLIANTO_TRUSTED_PROXIES=["172.18.0.0/16"]
```

Folianto logs a warning at a login through a proxy that is not in the list. All users behind
such a proxy share one address, so the limit per address is not applied to them.

Use `["*"]` only when nothing but the proxy can reach Folianto **and** the proxy replaces
`X-Forwarded-For` instead of adding to it; otherwise clients can make up their address.

## Damaged and malicious PDF files

Every PDF file is read by a separate, short-lived process, so a file that is broken or made to do
harm cannot stop the server or the worker:

- The process is stopped after `FOLIANTO_PDF_TIMEOUT_SECONDS` (300) when it reads the text, after
  `FOLIANTO_OCR_TIMEOUT_MINUTES` (60) for OCR, and after 20 seconds for a thumbnail or a table of
  contents.
- It may use `FOLIANTO_PDF_MEMORY_MB` (2048) of memory; `0` removes the limit.
- It does not get Folianto's settings, such as the database password.

A document that runs into a limit is marked as failed, with the reason. Raise the limits if that
happens to good documents.

## Ending access

- **Changing or resetting a password** ends all sessions of the user and, unless you untick it,
  revokes their access tokens. Scripts and agents then need a new token.
- **Disabling a user** ends their sessions and revokes their tokens. Enabling the user again
  does not bring them back. Users whom the LDAP synchronisation disables lose their sessions;
  their tokens do not work while they are disabled.
- **Removing a user from a group** takes effect with their next request.

## Accounts from elsewhere

An LDAP login never takes over a local account of the same name. An OAuth login is linked to an
account by the provider's fixed user id, and reaches local accounts and administrators only if
an administrator allowed it; see
[Connecting agents](agents.md#with-an-external-identity-provider-oauth-21).

## What browsers may do

Every response carries headers that limit what a browser does with it: a content security policy
(scripts only from Folianto itself), `X-Content-Type-Options: nosniff`, and no embedding in
pages of other sites (`frame-ancestors 'none'`, `X-Frame-Options: DENY`). A reverse proxy that
adds scripts to the pages, for example for statistics, is blocked by this.

Add `Strict-Transport-Security` in the reverse proxy if the host name is only ever used with
HTTPS.

## Checking downloads

Releases after 0.13.0 carry `SHA256SUMS` next to the packages, and a build provenance signed by
GitHub: proof that the files were built by Folianto's release workflow from the tagged source.
Check a package before you install it, with the [GitHub CLI](https://cli.github.com/) for the
provenance:

```sh
sha256sum --check --ignore-missing SHA256SUMS
gh attestation verify folianto_*.deb --repo tak289/folianto
```

The checksums alone only find damaged downloads: whoever can replace a package can replace them
too. Packages from the openSUSE Build Service are signed, and the package manager checks the
signature by itself.
