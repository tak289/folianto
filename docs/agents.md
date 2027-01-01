# Connecting AI agents (MCP)

Folianto serves the [Model Context Protocol](https://modelcontextprotocol.io) (revision
2026-07-28, Streamable HTTP without sessions). Agents search and read the indexed text and do
not have to parse PDFs themselves. Access is read-only: an agent sees exactly what its user may
read in the web interface.

| What | Where |
|---|---|
| MCP endpoint (HTTP) | `https://folianto.example.org/mcp` |
| MCP over stdio (same machine) | `folianto mcp --stdio` |
| Protected Resource Metadata (RFC 9728) | `/.well-known/oauth-protected-resource/mcp` (only with OAuth) |

## Tools, resources, prompt

| Name | Purpose |
|---|---|
| `list_libraries` | Readable libraries with their number of documents |
| `search_documents` | Search by words, by meaning or both (`mode`, if the server has semantic search; query, optional library and language, cursor paging); one hit per page with snippet, score, how it matched and resource URI |
| `get_document` | Metadata, page count, language, whether the text comes from OCR (`text_source`, `needs_ocr`) and the table of contents |
| `get_pages_text` | Text of a page range (at most 50 pages, capped at `max_chars`, with `next_page` and `next_char` to continue) |
| `find_in_document` | Matching pages of one document with snippets |
| `folianto://document/{id}` | Resource: document metadata (JSON) |
| `folianto://document/{id}/page/{n}` | Resource: text of one page |
| `answer_from_documents` | Prompt: answer a question from the documents with page citations |

All tools are marked read-only and have output schemas. Text taken from documents is marked as
untrusted content, so agents do not follow instructions hidden in a document. Every call is
logged by the logger `folianto.audit` (user, tool, shortened arguments). Requests are limited
per user (`FOLIANTO_MCP_RATE_LIMIT_PER_MINUTE`, default 120); browser requests from a foreign
`Origin` are refused (allow more with `FOLIANTO_MCP_ALLOWED_ORIGINS`).

## With a personal access token

Create a token under **Account → Access tokens for agents**. It is shown once. Tokens carry
the scope `documents:read`, can expire, and can be revoked at any time.

Claude Code:

```sh
claude mcp add --transport http folianto https://folianto.example.org/mcp \
  --header "Authorization: Bearer fol_…"
```

Clients configured with JSON (e.g. `.mcp.json`):

```json
{
  "mcpServers": {
    "folianto": {
      "type": "http",
      "url": "https://folianto.example.org/mcp",
      "headers": { "Authorization": "Bearer fol_…" }
    }
  }
}
```

On the Folianto host itself, stdio avoids the network:

```json
{
  "mcpServers": {
    "folianto": {
      "command": "folianto",
      "args": ["mcp", "--stdio"],
      "env": { "FOLIANTO_MCP_TOKEN": "fol_…", "FOLIANTO_DATABASE_URL": "postgresql+psycopg://…" }
    }
  }
}
```

The same tokens work for the REST API (`Authorization: Bearer fol_…`), for reading only.

## With an external identity provider (OAuth 2.1)

Hosted agents log users in through OAuth. Folianto never issues tokens itself: it is a
*resource server* that accepts access tokens of an external authorization server and maps them
to Folianto users.

1. An MCP client calls `/mcp` without a token and gets `401` with
   `WWW-Authenticate: Bearer resource_metadata="…/.well-known/oauth-protected-resource/mcp"`.
2. The metadata names the identity provider; the client sends the user there to log in.
3. The client calls `/mcp` with the access token. Folianto checks signature (JWKS), issuer,
   audience, expiry and scopes, and maps the claim `FOLIANTO_OAUTH_USERNAME_CLAIM` to a Folianto
   user name.

| Variable | Meaning |
|---|---|
| `FOLIANTO_PUBLIC_URL` | public base URL, e.g. `https://folianto.example.org` |
| `FOLIANTO_OAUTH_ISSUER` | issuer URL of the identity provider (switches OAuth on) |
| `FOLIANTO_OAUTH_AUDIENCE` | expected `aud` claim; required, because providers also issue tokens for other applications |
| `FOLIANTO_OAUTH_REQUIRED_SCOPES` | default `["documents:read"]`; `[]` for none |
| `FOLIANTO_OAUTH_USERNAME_CLAIM` | default `preferred_username`; e.g. `email` |
| `FOLIANTO_OAUTH_AUTO_PROVISION` | `true` creates unknown users (without groups); default `false` |
| `FOLIANTO_OAUTH_JWKS_URL` | only if discovery does not find it |
| `FOLIANTO_OAUTH_INTROSPECTION_URL`, `…_CLIENT_ID`, `…_CLIENT_SECRET` | for opaque tokens: RFC 7662 introspection instead of JWKS |

Users must exist in Folianto with the same name (or be provisioned automatically), and get read
access through their Folianto groups as usual. If the identity provider federates LDAP, user
names stay the same in both places.

The first token links the person at the provider (the claim `sub`) to the Folianto user of that
name. From then on only that person can use the account this way, even if user names change at
the provider. Tokens without a `sub` claim are refused; in Keycloak, the client needs the client
scope *basic* for it.

**Local accounts and administrators are not linked by themselves**, because at some providers
people choose their own user name. An administrator allows it for an account under
**Administration → Users → OAuth login**. Switching it off also removes the link, for example
when a person has a new account at the provider.

If the MCP client cannot register itself at the identity provider (dynamic client
registration), create an OAuth client there and enter its client ID in the MCP client.

Folianto loads the provider's keys when it needs them and keeps them. While the provider cannot
be reached, tokens signed with known keys are accepted for up to a day; otherwise the answer is
`503 Service Unavailable`.

### Authentik

1. **Applications → Providers → Create → OAuth2/OpenID Provider**, client type *public* (or
   confidential for clients that keep a secret), redirect URIs of your MCP clients.
2. **Customization → Property Mappings → Create → Scope Mapping** with scope name
   `documents:read`, and add it to the provider's scopes.
3. Create an application for the provider (slug e.g. `folianto`).
4. Configure Folianto:

   ```sh
   FOLIANTO_OAUTH_ISSUER=https://authentik.example.org/application/o/folianto/
   FOLIANTO_OAUTH_AUDIENCE=<client ID of the provider>
   ```

LDAP users come in through **Directory → Federation and Social login → LDAP Source**.

### Keycloak

1. In the realm, **Client scopes → Create**: name `documents:read`, type *Optional*, "Include in
   token scope" on. Add a mapper *Audience* that puts `folianto` into the access token.
2. **Clients → Create** an OpenID Connect client for your MCP clients and assign the client
   scope.
3. Configure Folianto:

   ```sh
   FOLIANTO_OAUTH_ISSUER=https://keycloak.example.org/realms/<realm>
   FOLIANTO_OAUTH_AUDIENCE=folianto
   ```

LDAP users come in through **User federation → LDAP**.

### Signing in with Google or Microsoft

Users can log in with their Google or Microsoft (Entra ID) accounts through the identity
provider, which acts as a broker:

- Authentik: **Directory → Federation and Social login → Create** a Google or Microsoft
  (Entra ID / OpenID) source, and add it to the login flow's identification stage.
- Keycloak: **Identity providers → Google** or **Microsoft** (or *OpenID Connect v1.0* for an
  Entra ID tenant).

Folianto still trusts only the broker's tokens. The broker logs the user in at Google or
Microsoft, then issues its own access token for Folianto with the right audience and the scope
`documents:read`. Map users by a claim that is the same in both places, usually
`FOLIANTO_OAUTH_USERNAME_CLAIM=email`, and create Folianto users with those names (or turn on
`FOLIANTO_OAUTH_AUTO_PROVISION`). Restrict who may log in at the broker, e.g. to your domain or
tenant.

Folianto does not accept Google or Microsoft tokens directly: their access tokens are issued for
Google's or Microsoft's own APIs (audience), cannot carry a `documents:read` scope for
Folianto, and Google's are not even JWTs. MCP clients also find the authorization server through
Folianto's resource metadata, which must name a server that issues tokens for Folianto.

## Behind a reverse proxy or tunnel

Hosted agents (e.g. web-based assistants) reach Folianto from the internet, so it needs HTTPS:

- Put Folianto behind a reverse proxy or a tunnel (e.g. Cloudflare Tunnel) and set
  `FOLIANTO_PUBLIC_URL` to the public `https://` URL.
- The proxy must pass the `Authorization` header to Folianto unchanged.
- An access gate in front of Folianto (such as Cloudflare Access) would block agents: exempt
  `/mcp` and `/.well-known/oauth-protected-resource*`, which Folianto protects itself.
