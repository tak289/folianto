"""Self-signed certificates, so that Folianto can serve HTTPS without any setup.

With ``FOLIANTO_TLS_SELF_SIGNED=true`` the server creates a key and a certificate for its host
names on first start, keeps them in the state directory and renews the certificate when it is
about to expire (also while the server runs) or, at start, when the host names have changed.
Browsers warn about self-signed certificates; the SHA-256 fingerprint is logged so that users can
compare it.
"""

import ipaddress
import logging
import os
import socket
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from folianto.config import Settings

log = logging.getLogger(__name__)

VALIDITY = timedelta(days=365)
RENEW_BEFORE = timedelta(days=30)


@dataclass(frozen=True)
class CertificatePair:
    cert: Path
    key: Path
    fingerprint: str  # SHA-256, colon-separated hex


def default_hostnames() -> list[str]:
    """This machine's names and the loopback addresses."""
    names = [socket.gethostname(), socket.getfqdn(), "localhost", "127.0.0.1", "::1"]
    return list(dict.fromkeys(name for name in names if name))


def certificate_dir(settings: Settings) -> Path:
    """Where the certificate is kept: ``FOLIANTO_TLS_DIR``, else ``tls`` in the data directory."""
    if settings.tls_dir is not None:
        return settings.tls_dir
    return settings.state_dir / "tls"


def _san_entry(name: str) -> x509.GeneralName:
    try:
        return x509.IPAddress(ipaddress.ip_address(name))
    except ValueError:
        return x509.DNSName(name)


def _fingerprint(cert: x509.Certificate) -> str:
    return cert.fingerprint(hashes.SHA256()).hex(":").upper()


def _usable(path: Path, hostnames: list[str], now: datetime) -> x509.Certificate | None:
    try:
        cert = x509.load_pem_x509_certificate(path.read_bytes())
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName)
    except (OSError, ValueError, x509.ExtensionNotFound):
        return None
    if list(san.value) != [_san_entry(name) for name in hostnames]:
        return None
    if cert.not_valid_after_utc - now < RENEW_BEFORE:
        return None
    return cert


def _create(directory: Path, hostnames: list[str], now: datetime) -> x509.Certificate:
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostnames[0])])
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + VALIDITY)
        .add_extension(x509.SubjectAlternativeName([_san_entry(n) for n in hostnames]), False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
        .sign(key, hashes.SHA256())
    )
    key_path = directory / "key.pem"
    key_path.unlink(missing_ok=True)
    fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as out:
        out.write(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
    (directory / "cert.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return cert


def ensure_certificate(
    directory: Path, hostnames: list[str], now: datetime | None = None
) -> CertificatePair:
    """Return a valid self-signed certificate for ``hostnames``, creating or renewing it."""
    now = now or datetime.now(UTC)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory.chmod(0o700)
    cert = _usable(directory / "cert.pem", hostnames, now)
    if cert is None:
        cert = _create(directory, hostnames, now)
        log.info("created a self-signed certificate for %s", ", ".join(hostnames))
    return CertificatePair(directory / "cert.pem", directory / "key.pem", _fingerprint(cert))


def self_signed(settings: Settings) -> CertificatePair:
    """The certificate for ``folianto serve`` with ``FOLIANTO_TLS_SELF_SIGNED``."""
    hostnames = settings.tls_hostnames or default_hostnames()
    pair = ensure_certificate(certificate_dir(settings), hostnames)
    log.info(
        "serving HTTPS with a self-signed certificate, SHA-256 fingerprint %s", pair.fingerprint
    )
    return pair


class CertificateUpdater:
    """Renews the self-signed certificate of a running server when it is about to expire, and
    loads new certificate files. New connections then get the new certificate; no restart."""

    def __init__(self, settings: Settings, cert: Path, key: Path) -> None:
        self.cert = cert
        self.key = key
        self._directory = certificate_dir(settings) if settings.tls_self_signed else None
        # Asked only once: the name of the machine can depend on a DNS server being reachable.
        self._hostnames = settings.tls_hostnames or default_hostnames()
        self._loaded = self._state()

    def _state(self) -> tuple[int, int]:
        return self.cert.stat().st_mtime_ns, self.key.stat().st_mtime_ns

    def update(self, context: ssl.SSLContext, now: datetime | None = None) -> bool:
        """Renew the certificate if it is time, and load it into ``context`` if it changed."""
        try:
            if self._directory is not None:
                ensure_certificate(self._directory, self._hostnames, now)
            state = self._state()
            if state == self._loaded:
                return False
            # Try the files first: a certificate without its key would break the running server.
            ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(self.cert, self.key)
            context.load_cert_chain(self.cert, self.key)
        except OSError as error:  # also ssl.SSLError; tried again at the next check
            log.error("cannot load the new certificate, still using the old one: %s", error)
            return False
        self._loaded = state
        cert = x509.load_pem_x509_certificate(self.cert.read_bytes())
        log.info("loaded a new certificate, SHA-256 fingerprint %s", _fingerprint(cert))
        return True
