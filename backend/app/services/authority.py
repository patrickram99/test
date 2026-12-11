"""Lógica de la CA que toca la base de datos: estado, CRL y validación de certificados."""

from datetime import datetime, timedelta

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Certificate, CertificateAuthority, RevocationList
from . import keystore, pki


def get_ca_row(db: Session) -> CertificateAuthority | None:
    return db.get(CertificateAuthority, 1)


def require_ca(db: Session) -> tuple[CertificateAuthority, x509.Certificate]:
    row = get_ca_row(db)
    if row is None:
        raise HTTPException(409, "La autoridad certificadora aún no está inicializada")
    return row, x509.load_pem_x509_certificate(row.pem.encode())


def load_ca_key():
    return keystore.load_private_key(keystore.CA_KEY_ID)


def crl_url() -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/api/crl/download?format=der"


# --- Estado -----------------------------------------------------------------


def status_of(cert: Certificate, now: datetime | None = None, alert_days: int | None = None) -> str:
    now = now or pki.utcnow()
    alert_days = get_settings().alert_days if alert_days is None else alert_days
    if cert.revoked_at is not None:
        return "revoked"
    if now > cert.not_after:
        return "expired"
    if cert.not_after - now <= timedelta(days=alert_days):
        return "expiring"
    return "valid"


def days_remaining(not_after: datetime, now: datetime | None = None) -> int:
    return (not_after - (now or pki.utcnow())).days


# --- CRL --------------------------------------------------------------------


def latest_crl(db: Session) -> RevocationList | None:
    return db.scalars(
        select(RevocationList).order_by(RevocationList.crl_number.desc()).limit(1)
    ).first()


def regenerate_crl(db: Session, ca_cert: x509.Certificate) -> RevocationList:
    """Emite una CRL nueva con todos los certificados revocados. No hace commit."""
    # Serializa el numero de CRL incluso al revocar certificados diferentes.
    db.scalars(select(CertificateAuthority).where(CertificateAuthority.id == 1).with_for_update()).one()
    if not ca_cert.not_valid_before_utc <= pki.utcnow() < ca_cert.not_valid_after_utc:
        raise HTTPException(409, "La CA no está vigente y no puede emitir una CRL")
    revoked = db.scalars(
        select(Certificate).where(Certificate.revoked_at.is_not(None)).order_by(Certificate.id)
    ).all()
    previous = latest_crl(db)
    number = (previous.crl_number + 1) if previous else 1
    crl = pki.build_crl(
        ca_cert,
        load_ca_key(),
        [(int(c.serial, 16), c.revoked_at, c.revocation_reason) for c in revoked],
        number,
        get_settings().crl_validity_days,
    )
    row = RevocationList(
        crl_number=number,
        pem=crl.public_bytes(pki.serialization.Encoding.PEM).decode(),
        this_update=crl.last_update_utc,
        next_update=crl.next_update_utc,
        revoked_count=len(revoked),
    )
    db.add(row)
    return row


def current_crl(db: Session) -> RevocationList | None:
    """Renueva al consultar/publicar una lista caducada; conserva su historial."""
    row = latest_crl(db)
    if row is not None and row.next_update <= pki.utcnow():
        _, root = require_ca(db)
        db.scalars(select(CertificateAuthority).where(CertificateAuthority.id == 1).with_for_update()).one()
        row = latest_crl(db)
        if row.next_update <= pki.utcnow():
            row = regenerate_crl(db, root)
            db.commit()
    return row


# --- Validación -------------------------------------------------------------


def _check(key: str, label: str, ok: bool | None, detail: str) -> dict:
    return {"key": key, "label": label, "ok": ok, "detail": detail}


def validate_certificate(db: Session, cert: x509.Certificate) -> dict:
    """Comprueba firma, vigencia, cadena de confianza y revocación contra la CA raíz."""
    _, ca_cert = require_ca(db)
    now = pki.utcnow()
    checks = []

    issuer_ok = cert.issuer == ca_cert.subject
    checks.append(
        _check(
            "issuer",
            "Emisor",
            issuer_ok,
            "El emisor coincide con la CA de laboratorio"
            if issuer_ok
            else f"Emitido por otra entidad: {cert.issuer.rfc4514_string()}",
        )
    )

    try:
        ca_cert.public_key().verify(
            cert.signature,
            cert.tbs_certificate_bytes,
            pki.padding.PKCS1v15(),
            cert.signature_hash_algorithm,
        )
        signature_ok = True
    except (InvalidSignature, ValueError, TypeError):
        signature_ok = False
    checks.append(
        _check(
            "signature",
            "Firma",
            signature_ok,
            "La firma fue generada con la clave privada de la CA"
            if signature_ok
            else "La firma no corresponde a la clave pública de la CA",
        )
    )

    not_before, not_after = cert.not_valid_before_utc, cert.not_valid_after_utc
    if now < not_before:
        validity_ok, detail = False, f"Aún no es válido: empieza el {not_before:%Y-%m-%d %H:%M} UTC"
    elif now > not_after:
        validity_ok, detail = False, f"Venció el {not_after:%Y-%m-%d %H:%M} UTC"
    else:
        validity_ok = True
        detail = f"Vigente hasta el {not_after:%Y-%m-%d %H:%M} UTC ({(not_after - now).days} días)"
    checks.append(_check("validity", "Vigencia", validity_ok, detail))

    # Cadena: certificado -> CA raíz. La raíz debe ser una CA autofirmada y vigente.
    chain_problems = []
    try:
        ca_cert.verify_directly_issued_by(ca_cert)
    except (InvalidSignature, ValueError, TypeError):
        chain_problems.append("la raíz no está correctamente autofirmada")
    try:
        constraints = ca_cert.extensions.get_extension_for_class(x509.BasicConstraints).value
        if not constraints.ca:
            chain_problems.append("la raíz no está marcada como CA")
    except x509.ExtensionNotFound:
        chain_problems.append("la raíz no declara restricciones básicas")
    if not ca_cert.not_valid_before_utc <= now <= ca_cert.not_valid_after_utc:
        chain_problems.append("el certificado raíz no está vigente")
    if not (issuer_ok and signature_ok):
        chain_problems.append("el certificado no encadena con la raíz")
    try:
        if cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca:
            chain_problems.append("el certificado se declara CA, pero la raíz no admite subordinadas")
    except x509.ExtensionNotFound:
        pass
    checks.append(
        _check(
            "chain",
            "Cadena de confianza",
            not chain_problems,
            "Certificado → " + pki.common_name_of(ca_cert.subject) + " (raíz de confianza)"
            if not chain_problems
            else "; ".join(chain_problems).capitalize(),
        )
    )

    if issuer_ok and signature_ok:
        crl_row = latest_crl(db)
        crl = x509.load_pem_x509_crl(crl_row.pem.encode()) if crl_row else None
        if crl is None or not crl.is_signature_valid(ca_cert.public_key()):
            checks.append(
                _check("revocation", "Revocación", False, "No hay una CRL válida para consultar")
            )
        elif not crl.last_update_utc <= now < crl.next_update_utc:
            checks.append(_check("revocation", "Revocación", False,
                                 "La CRL no está vigente. Actualícela en Autoridad (CA) y vuelva a validar"))
        else:
            entry = crl.get_revoked_certificate_by_serial_number(cert.serial_number)
            if entry is not None:
                detail = f"Revocado el {entry.revocation_date_utc:%Y-%m-%d %H:%M} UTC"
                try:
                    reason = entry.extensions.get_extension_for_class(x509.CRLReason).value.reason
                    detail += f" (motivo: {reason.value})"
                except x509.ExtensionNotFound:
                    pass
                checks.append(_check("revocation", "Revocación", False, detail))
            else:
                detail = f"No figura en la CRL n.º {crl_row.crl_number}"
                checks.append(_check("revocation", "Revocación", True, detail))
    else:
        checks.append(
            _check("revocation", "Revocación", None, "No aplica: el certificado no es de esta CA")
        )

    registered = db.scalars(
        select(Certificate).where(Certificate.serial == pki.serial_hex(cert.serial_number))
    ).first()

    return {
        "valid": all(c["ok"] is not False for c in checks),
        "checks": checks,
        "certificate": {
            "subject": cert.subject.rfc4514_string(),
            "issuer": cert.issuer.rfc4514_string(),
            "serial": pki.serial_hex(cert.serial_number),
            "not_before": not_before,
            "not_after": not_after,
            "san": pki.san_strings(cert),
            "fingerprint_sha256": pki.fingerprint(cert),
            "registered_id": registered.id if registered else None,
        },
    }
