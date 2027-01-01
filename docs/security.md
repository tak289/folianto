# Security of an installation

What Folianto does to protect an installation, and what is left to you. To report a
vulnerability, see
[SECURITY.md](https://github.com/tak289/folianto/blob/main/SECURITY.md).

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
