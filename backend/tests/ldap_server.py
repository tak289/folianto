"""A private OpenLDAP server (slapd) for the LDAP tests.

The server runs as the current user on free local ports, plain (``ldap://``, also for
StartTLS) and with TLS (``ldaps://``), with a test CA. Its directory is filled from
:data:`DIRECTORY`. Tests that need it are skipped when slapd is not installed (Debian/Ubuntu:
``apt install slapd``; Arch: ``openldap``; Fedora: ``openldap-servers``).
"""

import contextlib
import ipaddress
import shutil
import socket
import subprocess
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import bonsai
from argon2 import PasswordHasher
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

BASE = "dc=example,dc=org"
ROOT_DN = f"cn=admin,{BASE}"
ROOT_PASSWORD = "root-secret"
SERVICE_DN = f"cn=folianto,ou=services,{BASE}"
SERVICE_PASSWORD = "service-secret"
PEOPLE = f"ou=people,{BASE}"
GROUPS = f"ou=groups,{BASE}"

# Ubuntu confines /usr/sbin/slapd with AppArmor to its system folders.
APPARMOR_HINT = (
    "on Ubuntu, AppArmor confines slapd; run "
    "'sudo apparmor_parser -R /etc/apparmor.d/usr.sbin.slapd' to test"
)
SCHEMA_DIRS = (Path("/etc/ldap/schema"), Path("/etc/openldap/schema"))
MODULE_DIRS = (Path("/usr/lib/ldap"), Path("/usr/lib/openldap"), Path("/usr/lib64/openldap"))
SLAPD_PATHS = ("/usr/sbin/slapd", "/usr/lib/slapd", "/usr/libexec/slapd")


def hashed(password: str) -> str:
    """A userPassword/rootpw value for slapd's argon2 module, never the clear text."""
    return "{ARGON2}" + PasswordHasher(time_cost=1, memory_cost=8192).hash(password)


def _person(uid: str, name: str, password: str, number: int) -> str:
    return f"""dn: uid={uid},{PEOPLE}
objectClass: inetOrgPerson
objectClass: posixAccount
uid: {uid}
cn: {name}
sn: {name.split()[-1]}
uidNumber: {number}
gidNumber: {number}
homeDirectory: /home/{uid}
userPassword: {hashed(password)}
"""


# alice: in "folianto", "readers" (groupOfNames) and "folianto-admins" (groupOfUniqueNames)
# bob:   in "folianto" and "staff" (posixGroup with memberUid)
# carol: in no group
# admin: same name as the local administrator of the tests
DIRECTORY = f"""dn: {BASE}
objectClass: dcObject
objectClass: organization
o: Example
dc: example

dn: ou=services,{BASE}
objectClass: organizationalUnit
ou: services

dn: {SERVICE_DN}
objectClass: applicationProcess
objectClass: simpleSecurityObject
cn: folianto
userPassword: {hashed(SERVICE_PASSWORD)}

dn: {PEOPLE}
objectClass: organizationalUnit
ou: people

{_person("alice", "Alice Liddell", "wonderland", 2001)}
{_person("bob", "Bob Builder", "can-we-fix-it", 2002)}
{_person("carol", "Carol Danvers", "higher-further", 2003)}
{_person("admin", "Directory Admin", "directory-admin", 2004)}
dn: {GROUPS}
objectClass: organizationalUnit
ou: groups

dn: cn=folianto,{GROUPS}
objectClass: groupOfNames
cn: folianto
member: uid=alice,{PEOPLE}
member: uid=bob,{PEOPLE}

dn: cn=readers,{GROUPS}
objectClass: groupOfNames
cn: readers
member: uid=alice,{PEOPLE}
member: uid=nobody,{PEOPLE}

dn: cn=folianto-admins,{GROUPS}
objectClass: groupOfUniqueNames
cn: folianto-admins
uniqueMember: uid=alice,{PEOPLE}

dn: cn=staff,{GROUPS}
objectClass: posixGroup
cn: staff
gidNumber: 3000
memberUid: bob
"""


@dataclass(frozen=True)
class Slapd:
    url: str  # ldap://, also for StartTLS
    ldaps_url: str
    ca_cert: Path

    def _admin(self) -> bonsai.LDAPClient:
        client = bonsai.LDAPClient(self.url)
        client.set_credentials("SIMPLE", user=ROOT_DN, password=ROOT_PASSWORD)
        return client

    async def add_value(self, dn: str, attribute: str, value: str) -> None:
        async with self._admin().connect(is_async=True) as connection:
            entry = (await connection.search(dn, bonsai.LDAPSearchScope.BASE))[0]
            entry[attribute].append(value)
            await entry.modify()

    async def remove_value(self, dn: str, attribute: str, value: str) -> None:
        async with self._admin().connect(is_async=True) as connection:
            entry = (await connection.search(dn, bonsai.LDAPSearchScope.BASE))[0]
            entry[attribute].remove(value)
            await entry.modify()

    async def add_person(self, uid: str, name: str, password: str) -> str:
        dn = f"uid={uid},{PEOPLE}"
        entry = bonsai.LDAPEntry(dn)
        entry["objectClass"] = ["inetOrgPerson"]
        entry["uid"], entry["cn"], entry["sn"] = uid, name, name
        entry["userPassword"] = hashed(password)
        async with self._admin().connect(is_async=True) as connection:
            await connection.add(entry)
        return dn

    async def delete(self, dn: str) -> None:
        async with self._admin().connect(is_async=True) as connection:
            await connection.delete(dn)


def find_slapd() -> str | None:
    found = shutil.which("slapd")
    return found or next((p for p in SLAPD_PATHS if Path(p).is_file()), None)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def make_certificates(directory: Path) -> Path:
    """Write a test CA and a server certificate for localhost; return the CA file."""
    now = datetime.now(UTC)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Folianto test CA")])
    ca = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(ca_key, hashes.SHA256())
    )
    key = ec.generate_private_key(ec.SECP256R1())
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]))
        .issuer_name(ca_name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.DNSName("localhost"), x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    pem = serialization.Encoding.PEM
    (directory / "ca.pem").write_bytes(ca.public_bytes(pem))
    (directory / "server.pem").write_bytes(cert.public_bytes(pem))
    (directory / "server.key").write_bytes(
        key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return directory / "ca.pem"


def _config(directory: Path) -> Path:
    schema = next((d for d in SCHEMA_DIRS if (d / "core.schema").is_file()), None)
    if schema is None:
        raise RuntimeError("OpenLDAP schema files not found")
    modules = next((d for d in MODULE_DIRS if any(d.glob("argon2.*"))), None)
    if modules is None:
        raise RuntimeError("the slapd module argon2 was not found")
    backend = "moduleload back_mdb\n" if any(modules.glob("back_mdb.*")) else ""
    module_lines = f"modulepath {modules}\n{backend}moduleload argon2\n"
    (directory / "db").mkdir()
    config = directory / "slapd.conf"
    config.write_text(
        "".join(
            f"include {schema}/{name}.schema\n"
            for name in ("core", "cosine", "inetorgperson", "nis")
        )
        + module_lines
        + f"""pidfile {directory}/slapd.pid
TLSCACertificateFile {directory}/ca.pem
TLSCertificateFile {directory}/server.pem
TLSCertificateKeyFile {directory}/server.key
database mdb
maxsize 10485760
suffix "{BASE}"
rootdn "{ROOT_DN}"
rootpw {hashed(ROOT_PASSWORD)}
directory {directory}/db
access to attrs=userPassword by anonymous auth by * none
access to * by * read
"""
    )
    return config


def _wait_for(port: int, process: subprocess.Popen[bytes], seconds: float = 10) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if process.poll() is not None:
            stderr = process.stderr.read().decode() if process.stderr else ""
            raise RuntimeError(f"slapd exited with {process.returncode}:\n{stderr}")
        with contextlib.suppress(OSError), socket.create_connection(("127.0.0.1", port), 0.2):
            return
        time.sleep(0.05)
    raise RuntimeError("slapd did not start")


@contextlib.contextmanager
def running_slapd(slapd: str) -> Iterator[Slapd]:
    with tempfile.TemporaryDirectory(prefix="folianto-slapd-") as name:
        directory = Path(name)
        ca_cert = make_certificates(directory)
        config = _config(directory)
        (directory / "directory.ldif").write_text(DIRECTORY)
        load = subprocess.run(  # noqa: S603
            [slapd, "-T", "add", "-f", str(config), "-l", str(directory / "directory.ldif")],
            check=False,
            capture_output=True,
            text=True,
        )
        if load.returncode != 0:
            raise RuntimeError(f"slapadd failed ({APPARMOR_HINT}):\n{load.stderr}")
        port, tls_port = _free_port(), _free_port()
        urls = f"ldap://127.0.0.1:{port}/ ldaps://127.0.0.1:{tls_port}/"
        process = subprocess.Popen(  # noqa: S603
            [slapd, "-d", "0", "-f", str(config), "-h", urls],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        try:
            _wait_for(port, process)
            _wait_for(tls_port, process)
            yield Slapd(f"ldap://127.0.0.1:{port}", f"ldaps://127.0.0.1:{tls_port}", ca_cert)
        finally:
            process.terminate()
            process.wait(10)
