"""Operaciones criptográficas puras (sin base de datos): claves, X.509, CRL y firmas."""

import ipaddress
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa, utils
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

REVOCATION_REASONS = {
    "unspecified": x509.ReasonFlags.unspecified,
    "key_compromise": x509.ReasonFlags.key_compromise,
    "ca_compromise": x509.ReasonFlags.ca_compromise,
    "affiliation_changed": x509.ReasonFlags.affiliation_changed,
    "superseded": x509.ReasonFlags.superseded,
    "cessation_of_operation": x509.ReasonFlags.cessation_of_operation,
    "privilege_withdrawn": x509.ReasonFlags.privilege_withdrawn,
}


class PKIError(ValueError):
    """Entrada criptográfica inválida; el mensaje se muestra al usuario."""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --- Claves -----------------------------------------------------------------


def generate_private_key(algorithm: str):
    if algorithm == "rsa2048":
        return rsa.generate_private_key(public_exponent=65537, key_size=2048)
    if algorithm == "rsa4096":
        return rsa.generate_private_key(public_exponent=65537, key_size=4096)
    if algorithm == "ecp256":
        return ec.generate_private_key(ec.SECP256R1())
    raise PKIError(f"Algoritmo de clave no soportado: {algorithm}")


def key_algorithm_name(public_key) -> str:
    if isinstance(public_key, rsa.RSAPublicKey):
        return f"RSA-{public_key.key_size}"
    if isinstance(public_key, ec.EllipticCurvePublicKey):
        return f"ECDSA-{public_key.curve.name}"
    raise PKIError("Tipo de clave no soportado: solo RSA y ECDSA")


def _check_public_key(public_key) -> None:
    key_algorithm_name(public_key)
    if isinstance(public_key, rsa.RSAPublicKey) and public_key.key_size < 2048:
        raise PKIError("La clave RSA debe tener al menos 2048 bits")
    if isinstance(public_key, ec.EllipticCurvePublicKey) and public_key.key_size < 256:
        raise PKIError("La clave ECDSA debe tener al menos 256 bits")


# --- Nombres ----------------------------------------------------------------


def build_name(
    common_name: str,
    organization: str | None = None,
    organizational_unit: str | None = None,
    country: str | None = None,
    state: str | None = None,
    locality: str | None = None,
) -> x509.Name:
    parts = [
        (NameOID.COUNTRY_NAME, country.upper() if country else None),
        (NameOID.STATE_OR_PROVINCE_NAME, state),
        (NameOID.LOCALITY_NAME, locality),
        (NameOID.ORGANIZATION_NAME, organization),
        (NameOID.ORGANIZATIONAL_UNIT_NAME, organizational_unit),
        (NameOID.COMMON_NAME, common_name),
    ]
    try:
        return x509.Name([x509.NameAttribute(oid, value) for oid, value in parts if value])
    except ValueError as exc:
        raise PKIError(f"Sujeto inválido: {exc}") from exc


def build_san(dns: list[str], ips: list[str], emails: list[str]) -> list[x509.GeneralName]:
    names: list[x509.GeneralName] = []
    try:
        names += [x509.DNSName(value.strip()) for value in dns if value.strip()]
        names += [x509.IPAddress(ipaddress.ip_address(v.strip())) for v in ips if v.strip()]
        names += [x509.RFC822Name(value.strip()) for value in emails if value.strip()]
    except ValueError as exc:
        raise PKIError(f"Nombre alternativo inválido: {exc}") from exc
    return names


def common_name_of(name: x509.Name) -> str:
    attrs = name.get_attributes_for_oid(NameOID.COMMON_NAME)
    return str(attrs[0].value) if attrs else name.rfc4514_string()


def san_strings(obj: x509.Certificate | x509.CertificateSigningRequest) -> list[str]:
    try:
        san = obj.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    except x509.ExtensionNotFound:
        return []
    result = []
    for name in san:
        if isinstance(name, x509.DNSName):
            result.append(f"DNS:{name.value}")
        elif isinstance(name, x509.IPAddress):
            result.append(f"IP:{name.value}")
        elif isinstance(name, x509.RFC822Name):
            result.append(f"email:{name.value}")
        elif isinstance(name, x509.UniformResourceIdentifier):
            result.append(f"URI:{name.value}")
        else:
            result.append(str(name.value))
    return result


def serial_hex(serial: int) -> str:
    return format(serial, "x").upper()


# --- CA raíz ----------------------------------------------------------------


def build_root_certificate(key, subject: x509.Name, validity_years: int) -> x509.Certificate:
    now = utcnow() - timedelta(minutes=1)
    public_key = key.public_key()
    return (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(public_key)
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + timedelta(days=365 * validity_years))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=False,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(public_key), critical=False)
        .sign(key, hashes.SHA256())
    )


# --- CSR --------------------------------------------------------------------


def build_csr(key, subject: x509.Name, san: list[x509.GeneralName]):
    builder = x509.CertificateSigningRequestBuilder().subject_name(subject)
    if san:
        builder = builder.add_extension(x509.SubjectAlternativeName(san), critical=False)
    return builder.sign(key, hashes.SHA256())


def load_csr(pem: str) -> x509.CertificateSigningRequest:
    try:
        csr = x509.load_pem_x509_csr(pem.encode())
    except ValueError as exc:
        raise PKIError("El CSR no es un PEM válido (PKCS#10)") from exc
    if not csr.is_signature_valid:
        raise PKIError("La firma del CSR no es válida (prueba de posesión fallida)")
    _check_public_key(csr.public_key())
    if not csr.subject.rfc4514_string() and not san_strings(csr):
        raise PKIError("El CSR no tiene sujeto ni nombres alternativos")
    return csr


# --- Emisión ----------------------------------------------------------------


def issue_certificate(
    csr: x509.CertificateSigningRequest,
    ca_cert: x509.Certificate,
    ca_key,
    cert_type: str,
    validity_days: int,
    crl_url: str,
) -> x509.Certificate:
    if cert_type not in ("server", "client"):
        raise PKIError("El tipo de certificado debe ser 'server' o 'client'")
    public_key = csr.public_key()
    is_rsa = isinstance(public_key, rsa.RSAPublicKey)
    current_time = utcnow()
    if not ca_cert.not_valid_before_utc <= current_time < ca_cert.not_valid_after_utc:
        raise PKIError("La CA no está vigente y no puede emitir certificados")
    now = max(current_time - timedelta(minutes=1), ca_cert.not_valid_before_utc)
    # Un certificado nunca puede sobrevivir a su emisor.
    not_after = min(now + timedelta(days=validity_days), ca_cert.not_valid_after_utc)

    builder = (
        x509.CertificateBuilder()
        .subject_name(csr.subject)
        .issuer_name(ca_cert.subject)
        .public_key(public_key)
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(not_after)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=cert_type == "client",
                key_encipherment=cert_type == "server" and is_rsa,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage(
                [ExtendedKeyUsageOID.SERVER_AUTH]
                if cert_type == "server"
                else [ExtendedKeyUsageOID.CLIENT_AUTH, ExtendedKeyUsageOID.EMAIL_PROTECTION]
            ),
            critical=False,
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(public_key), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_cert.public_key()),
            critical=False,
        )
        .add_extension(
            x509.CRLDistributionPoints(
                [
                    x509.DistributionPoint(
                        full_name=[x509.UniformResourceIdentifier(crl_url)],
                        relative_name=None,
                        reasons=None,
                        crl_issuer=None,
                    )
                ]
            ),
            critical=False,
        )
    )

    try:
        san = list(csr.extensions.get_extension_for_class(x509.SubjectAlternativeName).value)
    except x509.ExtensionNotFound:
        san = []
    if not san and cert_type == "server":
        # Los clientes TLS modernos ignoran el CN: sin SAN el certificado no serviría.
        cn = csr.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
        if cn:
            value = str(cn[0].value)
            try:
                san = [x509.IPAddress(ipaddress.ip_address(value))]
            except ValueError:
                san = [x509.DNSName(value)]
    if san:
        builder = builder.add_extension(x509.SubjectAlternativeName(san), critical=False)

    return builder.sign(ca_key, hashes.SHA256())


# --- CRL --------------------------------------------------------------------


def build_crl(
    ca_cert: x509.Certificate,
    ca_key,
    revoked: list[tuple[int, datetime, str | None]],
    crl_number: int,
    validity_days: int,
) -> x509.CertificateRevocationList:
    now = utcnow()
    builder = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(ca_cert.subject)
        .last_update(now)
        .next_update(now + timedelta(days=validity_days))
        .add_extension(x509.CRLNumber(crl_number), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_cert.public_key()),
            critical=False,
        )
    )
    for serial, revoked_at, reason in revoked:
        entry = (
            x509.RevokedCertificateBuilder()
            .serial_number(serial)
            .revocation_date(revoked_at)
            .add_extension(
                x509.CRLReason(REVOCATION_REASONS.get(reason or "", x509.ReasonFlags.unspecified)),
                critical=False,
            )
            .build()
        )
        builder = builder.add_revoked_certificate(entry)
    return builder.sign(ca_key, hashes.SHA256())


# --- Carga y serialización --------------------------------------------------


def load_certificate(data: bytes) -> x509.Certificate:
    """Acepta PEM o DER."""
    try:
        if b"-----BEGIN" in data:
            return x509.load_pem_x509_certificate(data)
        return x509.load_der_x509_certificate(data)
    except ValueError as exc:
        raise PKIError("El archivo no es un certificado X.509 válido (PEM o DER)") from exc


def cert_pem(cert: x509.Certificate) -> str:
    return cert.public_bytes(serialization.Encoding.PEM).decode()


def fingerprint(cert: x509.Certificate) -> str:
    return cert.fingerprint(hashes.SHA256()).hex().upper()


# --- Firma de documentos ----------------------------------------------------

_PREHASHED = utils.Prehashed(hashes.SHA256())


def _pss() -> padding.PSS:
    return padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH)


def sign_digest(private_key, digest: bytes) -> tuple[str, bytes]:
    """Firma un resumen SHA-256 ya calculado. Devuelve (algoritmo, firma)."""
    if isinstance(private_key, rsa.RSAPrivateKey):
        return "RSA-PSS-SHA256", private_key.sign(digest, _pss(), _PREHASHED)
    if isinstance(private_key, ec.EllipticCurvePrivateKey):
        return "ECDSA-SHA256", private_key.sign(digest, ec.ECDSA(_PREHASHED))
    raise PKIError("Tipo de clave no soportado para firmar")


def verify_digest(public_key, signature: bytes, digest: bytes) -> bool:
    try:
        if isinstance(public_key, rsa.RSAPublicKey):
            public_key.verify(signature, digest, _pss(), _PREHASHED)
        elif isinstance(public_key, ec.EllipticCurvePublicKey):
            public_key.verify(signature, digest, ec.ECDSA(_PREHASHED))
        else:
            return False
    except (InvalidSignature, ValueError):
        return False
    return True
