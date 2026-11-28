from typing import Literal

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import CertificateAuthority
from ..schemas import CAInitIn, CAOut, CAStatus
from ..services import authority, keystore, pki
from .common import download

router = APIRouter(tags=["Autoridad certificadora"])


def _ca_out(row: CertificateAuthority) -> CAOut:
    cert = pki.load_certificate(row.pem.encode())
    return CAOut(
        subject=row.subject,
        serial=row.serial,
        not_before=row.not_before,
        not_after=row.not_after,
        days_remaining=authority.days_remaining(row.not_after),
        fingerprint_sha256=pki.fingerprint(cert),
        key_algorithm=pki.key_algorithm_name(cert.public_key()),
        created_at=row.created_at,
    )


@router.get("/ca", response_model=CAStatus)
def ca_status(db: Session = Depends(get_db)):
    row = authority.get_ca_row(db)
    return CAStatus(initialized=row is not None, ca=_ca_out(row) if row else None)


@router.post("/ca/init", response_model=CAOut, status_code=201)
def init_ca(body: CAInitIn, db: Session = Depends(get_db)):
    """Genera el par de claves y el certificado raíz autofirmado (requisito 1)."""
    if authority.get_ca_row(db) is not None:
        raise HTTPException(409, "La autoridad certificadora ya fue inicializada")
    try:
        subject = pki.build_name(**body.model_dump(exclude={"validity_years"}))
    except pki.PKIError as exc:
        raise HTTPException(422, str(exc)) from exc

    key = rsa.generate_private_key(public_exponent=65537, key_size=get_settings().ca_key_size)
    cert = pki.build_root_certificate(key, subject, body.validity_years)
    row = CertificateAuthority(
        id=1,
        subject=cert.subject.rfc4514_string(),
        serial=pki.serial_hex(cert.serial_number),
        not_before=cert.not_valid_before_utc,
        not_after=cert.not_valid_after_utc,
        pem=pki.cert_pem(cert),
    )
    db.add(row)
    try:
        db.flush()  # la fila id=1 es única: una inicialización concurrente falla aquí
    except IntegrityError as exc:
        raise HTTPException(409, "La autoridad certificadora ya fue inicializada") from exc
    # Sin fila de CA en la base, una clave previa en disco es un resto huérfano.
    keystore.save_private_key(keystore.CA_KEY_ID, key, overwrite=True)
    authority.regenerate_crl(db, cert)
    db.commit()
    return _ca_out(row)


@router.get("/ca/certificate")
def ca_certificate(format: Literal["pem", "der"] = "pem", db: Session = Depends(get_db)):
    _, cert = authority.require_ca(db)
    if format == "der":
        return download(
            cert.public_bytes(serialization.Encoding.DER), "ca.cer", "application/pkix-cert"
        )
    return download(
        cert.public_bytes(serialization.Encoding.PEM), "ca.crt.pem", "application/x-pem-file"
    )


@router.get("/ca/public-key")
def ca_public_key(format: Literal["pem", "der"] = "pem", db: Session = Depends(get_db)):
    _, cert = authority.require_ca(db)
    encoding = serialization.Encoding.DER if format == "der" else serialization.Encoding.PEM
    data = cert.public_key().public_bytes(
        encoding, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    if format == "der":
        return download(data, "ca.pub.der", "application/octet-stream")
    return download(data, "ca.pub.pem", "application/x-pem-file")
