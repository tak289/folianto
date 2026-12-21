import ipaddress
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography import x509

from folianto import tls
from folianto.config import Settings

NOW = datetime(2027, 1, 1, tzinfo=UTC)


def load(path: Path) -> x509.Certificate:
    return x509.load_pem_x509_certificate(path.read_bytes())


def names(cert: x509.Certificate) -> list[str]:
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    return [str(n) for n in san.get_values_for_type(x509.DNSName)] + [
        str(n) for n in san.get_values_for_type(x509.IPAddress)
    ]


def test_creates_a_self_signed_certificate(tmp_path: Path) -> None:
    pair = tls.ensure_certificate(tmp_path / "tls", ["localhost", "127.0.0.1"], now=NOW)
    cert = load(pair.cert)
    assert cert.issuer == cert.subject
    assert names(cert) == ["localhost", "127.0.0.1"]
    assert cert.not_valid_before_utc <= NOW < cert.not_valid_after_utc
    assert cert.not_valid_after_utc - NOW >= timedelta(days=364)
    assert stat.S_IMODE(pair.key.stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "tls").stat().st_mode) == 0o700
    assert len(pair.fingerprint) == 95  # SHA-256, colon-separated


def test_reuses_a_valid_certificate(tmp_path: Path) -> None:
    first = tls.ensure_certificate(tmp_path, ["localhost"], now=NOW)
    again = tls.ensure_certificate(tmp_path, ["localhost"], now=NOW + timedelta(days=100))
    assert again.fingerprint == first.fingerprint


@pytest.mark.parametrize(
    ("hostnames", "later"),
    [
        (["localhost"], timedelta(days=340)),  # expires within 30 days
        (["localhost", "folianto.example.org"], timedelta(days=1)),  # new host name
    ],
)
def test_renews_when_expiring_or_names_change(
    tmp_path: Path, hostnames: list[str], later: timedelta
) -> None:
    first = tls.ensure_certificate(tmp_path, ["localhost"], now=NOW)
    renewed = tls.ensure_certificate(tmp_path, hostnames, now=NOW + later)
    assert renewed.fingerprint != first.fingerprint
    assert names(load(renewed.cert)) == hostnames


def test_renews_an_unreadable_certificate(tmp_path: Path) -> None:
    (tmp_path / "cert.pem").write_text("garbage")
    (tmp_path / "key.pem").write_text("garbage")
    pair = tls.ensure_certificate(tmp_path, ["localhost"], now=NOW)
    assert names(load(pair.cert)) == ["localhost"]


def test_default_hostnames(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("socket.gethostname", lambda: "localhost")
    monkeypatch.setattr("socket.getfqdn", lambda: "localhost.localdomain")
    assert tls.default_hostnames() == ["localhost", "localhost.localdomain", "127.0.0.1", "::1"]
    monkeypatch.setattr("socket.getfqdn", lambda: "localhost")
    assert tls.default_hostnames() == ["localhost", "127.0.0.1", "::1"]


def test_ip_addresses_are_ip_entries(tmp_path: Path) -> None:
    pair = tls.ensure_certificate(tmp_path, ["::1", "10.0.0.5"], now=NOW)
    san = load(pair.cert).extensions.get_extension_for_class(x509.SubjectAlternativeName)
    assert san.value.get_values_for_type(x509.IPAddress) == [
        ipaddress.ip_address("::1"),
        ipaddress.ip_address("10.0.0.5"),
    ]


def test_state_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path))
    assert tls.certificate_dir(Settings(tls_self_signed=True)) == tmp_path / "tls"
    monkeypatch.delenv("STATE_DIRECTORY")
    monkeypatch.setenv("HOME", str(tmp_path))
    assert tls.certificate_dir(Settings()) == tmp_path / ".local/state/folianto/tls"
    assert tls.certificate_dir(Settings(tls_dir=tmp_path / "x")) == tmp_path / "x"


def test_self_signed_excludes_configured_files() -> None:
    with pytest.raises(ValueError, match="either"):
        Settings(tls_self_signed=True, tls_cert=Path("c"), tls_key=Path("k"))
