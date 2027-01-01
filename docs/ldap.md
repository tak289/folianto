# Logging in with LDAP

Folianto can check user names and passwords against an LDAP directory, such as OpenLDAP, 389
Directory Server, FreeIPA, Samba or Active Directory. Users log in to the web interface with
their directory account, are created in Folianto on their first login, and get their Folianto
groups (and with them their libraries) from their LDAP groups.

Local accounts keep working next to LDAP. The administrator created by the setup wizard always
logs in with the password stored in Folianto, never against the directory, so you can still
log in when the directory is down or misconfigured.

## How a login works

1. Folianto connects to the server, using TLS when configured, and binds with the service
   account (`FOLIANTO_LDAP_BIND_DN`), or anonymously without one.
2. It searches `FOLIANTO_LDAP_USER_BASE` (whole subtree) for
   `(&<FOLIANTO_LDAP_USER_FILTER>(<FOLIANTO_LDAP_USERNAME_ATTRIBUTE>=<name>))`. Exactly one entry
   must match.
3. It checks the password by binding as that entry. An empty password, or one with a NUL
   character, is always refused.
4. It reads the user's groups: entries under `FOLIANTO_LDAP_GROUP_BASE` that match
   `FOLIANTO_LDAP_GROUP_FILTER` and list the user as a member.
5. If `FOLIANTO_LDAP_REQUIRED_GROUP` is set, the user must be in that group.
6. Folianto creates the user (if `FOLIANTO_LDAP_AUTO_PROVISION` is on) or updates them: display
   name, administrator flag (with `FOLIANTO_LDAP_ADMIN_GROUP`) and group memberships.

If the directory cannot be reached, LDAP users get the answer *503 the user directory is not
available*. Local users are not affected.

Which way a user logs in depends on the account's **source**, which the user list under
Administration → Users shows:

| Source | Password checked by | Created by |
|---|---|---|
| `local` | Folianto | the setup wizard or an administrator |
| `ldap` | the LDAP directory | the first LDAP login |
| `oauth` | the identity provider (only for agents) | the first OAuth token, see [Connecting agents](agents.md) |

Users who are not local (and user names unknown to Folianto) log in against the directory.
If a local account has the same name as a directory user, the local account wins and the
directory user cannot log in; rename or delete the local account first. LDAP users cannot
change their password in Folianto, and administrators cannot set one for them.

## Groups and library access

Library access goes through Folianto groups, as before. With `FOLIANTO_LDAP_SYNC_GROUPS=true`
(the default), every Folianto group **named like an LDAP group** (compared without regard to
case) is managed by the directory: an LDAP user is a member of the Folianto group exactly when
they are a member of the LDAP group. Memberships of Folianto groups that have no LDAP group of the
same name are left alone, so administrators can still add LDAP users to them by hand.

To give the LDAP group `manuals` access to a library:

1. Create a Folianto group `manuals` under Administration → Groups.
2. Give it the library under Administration → Libraries.

With `FOLIANTO_LDAP_CREATE_GROUPS=true`, Folianto creates a group for every LDAP group of a user
at login, so you only need to give the groups their libraries. It is off by default, because a
directory often has many groups that mean nothing to Folianto.

Three kinds of groups are recognised without further configuration:

| Object class | Member attribute | Value |
|---|---|---|
| `groupOfNames` | `member` | DN of the user |
| `groupOfUniqueNames` | `uniqueMember` | DN of the user |
| `posixGroup` (RFC 2307) | `memberUid` | user name |

Set `FOLIANTO_LDAP_GROUP_MEMBER_ATTRIBUTE` to use only one of these attributes, for example
`memberUid` when the directory has only posix groups. Nested groups are not resolved, except in
Active Directory with the member attribute `member:1.2.840.113556.1.4.1941:` (the "in chain"
matching rule), as in the example below.

## Changes in the directory

The background worker re-checks all active LDAP users every
`FOLIANTO_LDAP_SYNC_INTERVAL_MINUTES` (default 15; `0` switches it off):

- Name, administrator flag and group memberships are updated.
- A user who is no longer found in the directory, or no longer in the required group, is
  **disabled** and their sessions end. Their personal access tokens stop working too.
  An administrator can enable the account again under Administration → Users, for example
  after a mistake in the directory; it is not enabled again by itself.
- If several users, and more than half of all LDAP users, seem to have lost access at once,
  **nobody is disabled** and the worker logs an error: a mistake in the directory or in the
  settings is more likely. If it is right, raise `FOLIANTO_LDAP_SYNC_MAX_DISABLED_PERCENT` for a
  while. Logging in needs the directory in any case.
- If the directory is not available, nothing changes and the worker tries again next time.

Without the worker's re-check, changes reach Folianto at the user's next login.

## Settings

All settings go into `/etc/folianto/folianto.env` (or the environment). LDAP is off while
`FOLIANTO_LDAP_URL` is unset.

| Setting | Default | Meaning |
|---|---|---|
| `FOLIANTO_LDAP_URL` | – | `ldaps://host[:port]` or `ldap://host[:port]`; switches LDAP on |
| `FOLIANTO_LDAP_START_TLS` | `false` | upgrade an `ldap://` connection with StartTLS |
| `FOLIANTO_LDAP_CA_CERT` | system CA bundle | PEM file with the CA certificates of the server |
| `FOLIANTO_LDAP_TLS_VERIFY` | `true` | check the server certificate; only switch off for tests |
| `FOLIANTO_LDAP_TIMEOUT_SECONDS` | `10` | timeout for connecting and for each search |
| `FOLIANTO_LDAP_BIND_DN` | – | service account for searches; anonymous without it |
| `FOLIANTO_LDAP_BIND_PASSWORD` | – | its password |
| `FOLIANTO_LDAP_USER_BASE` | – (required) | where users are searched, e.g. `ou=people,dc=example,dc=org` |
| `FOLIANTO_LDAP_USER_FILTER` | `(objectClass=inetOrgPerson)` | which entries are users |
| `FOLIANTO_LDAP_USERNAME_ATTRIBUTE` | `uid` | the login name; `sAMAccountName` for Active Directory |
| `FOLIANTO_LDAP_DISPLAY_NAME_ATTRIBUTE` | `cn` | shown as the user's name |
| `FOLIANTO_LDAP_GROUP_BASE` | – | where groups are searched; without it no groups are read |
| `FOLIANTO_LDAP_GROUP_FILTER` | `groupOfNames`, `groupOfUniqueNames` or `posixGroup` | which entries are groups |
| `FOLIANTO_LDAP_GROUP_NAME_ATTRIBUTE` | `cn` | the group name that Folianto compares |
| `FOLIANTO_LDAP_GROUP_MEMBER_ATTRIBUTE` | – (all three) | `member`, `uniqueMember` or `memberUid` |
| `FOLIANTO_LDAP_REQUIRED_GROUP` | – | only members of this LDAP group may log in |
| `FOLIANTO_LDAP_ADMIN_GROUP` | – | members are Folianto administrators, others are not |
| `FOLIANTO_LDAP_AUTO_PROVISION` | `true` | create users on their first login |
| `FOLIANTO_LDAP_SYNC_GROUPS` | `true` | manage memberships of groups named like LDAP groups |
| `FOLIANTO_LDAP_CREATE_GROUPS` | `false` | create missing Folianto groups for a user's LDAP groups |
| `FOLIANTO_LDAP_SYNC_INTERVAL_MINUTES` | `15` | how often the worker re-checks LDAP users; `0`: never |
| `FOLIANTO_LDAP_SYNC_MAX_DISABLED_PERCENT` | `50` | the re-check disables nobody if a larger share of the LDAP users seems to have lost access (from three users on); `100`: no limit |

The configuration file holds the service account's password: keep it readable only by root (the
packages install it with mode `0600`; systemd reads it before dropping privileges). Folianto checks the settings at
start and refuses to start with contradicting ones, for example StartTLS with an `ldaps://` URL.
Restart the server and the worker after a change.

!!! warning "Use TLS"
    Passwords travel to the LDAP server with every login. Use `ldaps://` or StartTLS unless the
    server runs on the same machine. The LDAP library brings its own TLS implementation; Folianto
    gives it the system's CA bundle, or `FOLIANTO_LDAP_CA_CERT` for a private CA.

## Examples

### OpenLDAP with groupOfNames and posix groups

```ini
FOLIANTO_LDAP_URL=ldaps://ldap.example.org
FOLIANTO_LDAP_BIND_DN=cn=folianto,ou=services,dc=example,dc=org
FOLIANTO_LDAP_BIND_PASSWORD=change-me
FOLIANTO_LDAP_USER_BASE=ou=people,dc=example,dc=org
FOLIANTO_LDAP_GROUP_BASE=ou=groups,dc=example,dc=org
FOLIANTO_LDAP_REQUIRED_GROUP=folianto
FOLIANTO_LDAP_ADMIN_GROUP=folianto-admins
```

### Only posix groups (memberUid), with StartTLS and a private CA

```ini
FOLIANTO_LDAP_URL=ldap://ldap.example.org
FOLIANTO_LDAP_START_TLS=true
FOLIANTO_LDAP_CA_CERT=/etc/folianto/ldap-ca.pem
FOLIANTO_LDAP_USER_BASE=ou=people,dc=example,dc=org
FOLIANTO_LDAP_USER_FILTER=(objectClass=posixAccount)
FOLIANTO_LDAP_GROUP_BASE=ou=groups,dc=example,dc=org
FOLIANTO_LDAP_GROUP_FILTER=(objectClass=posixGroup)
FOLIANTO_LDAP_GROUP_MEMBER_ATTRIBUTE=memberUid
FOLIANTO_LDAP_REQUIRED_GROUP=folianto
```

### Active Directory

```ini
FOLIANTO_LDAP_URL=ldaps://dc1.example.org
FOLIANTO_LDAP_BIND_DN=CN=svc-folianto,OU=Service Accounts,DC=example,DC=org
FOLIANTO_LDAP_BIND_PASSWORD=change-me
FOLIANTO_LDAP_USER_BASE=OU=Staff,DC=example,DC=org
FOLIANTO_LDAP_USER_FILTER=(&(objectCategory=person)(objectClass=user)(!(userAccountControl:1.2.840.113556.1.4.803:=2)))
FOLIANTO_LDAP_USERNAME_ATTRIBUTE=sAMAccountName
FOLIANTO_LDAP_DISPLAY_NAME_ATTRIBUTE=displayName
FOLIANTO_LDAP_GROUP_BASE=OU=Groups,DC=example,DC=org
FOLIANTO_LDAP_GROUP_FILTER=(objectClass=group)
FOLIANTO_LDAP_GROUP_MEMBER_ATTRIBUTE=member:1.2.840.113556.1.4.1941:
FOLIANTO_LDAP_REQUIRED_GROUP=Folianto Users
```

The user filter leaves out disabled accounts, and the member attribute with the "in chain"
matching rule also finds groups that the user belongs to through other groups.

## Checking the configuration

Log in with a directory account and watch the server log. Folianto logs why a login was refused
(`LDAP user not found`, `LDAP password wrong`, `LDAP user not in the required group`,
`a local account has this LDAP username`) and when the server cannot be reached. The same search can be tried with the OpenLDAP tools:

```sh
ldapsearch -H ldaps://ldap.example.org -D "cn=folianto,ou=services,dc=example,dc=org" -W \
  -b ou=groups,dc=example,dc=org "(|(member=uid=alice,ou=people,dc=example,dc=org)(memberUid=alice))" cn
```
