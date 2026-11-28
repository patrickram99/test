from typing import Literal

from cryptography.hazmat.primitives import serialization
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Certificate, CSRRequest
from ..schemas import (
    CertificateOut,
    CSRApproveIn,
    CSRGenerateIn,
    CSROut,
    CSRRejectIn,
    CSRSubmitIn,
)
from ..services import authority, keystore, pki
from .common import certificate_out

router = APIRouter(tags=["Solicitudes (CSR)"])


def _csr_out(row: CSRRequest) -> CSROut:
    return CSROut(
        id=row.id,
        subject=row.subject,
        common_name=row.common_name,
        san=row.san,
        key_algorithm=row.key_algorithm,
        cert_type=row.cert_type,
        status=row.status,
        has_private_key=keystore.has_private_key(row.key_id),
        reject_reason=row.reject_reason,
        created_at=row.created_at,
        decided_at=row.decided_at,
        certificate_id=row.certificate.id if row.certificate else None,
        pem=row.pem,
    )


def _store(db: Session, csr, cert_type: str, key_id: str | None) -> CSRRequest:
    row = CSRRequest(
        pem=csr.public_bytes(serialization.Encoding.PEM).decode(),
        subject=csr.subject.rfc4514_string(),
        common_name=pki.common_name_of(csr.subject)[:255],
        san=pki.san_strings(csr),
        key_algorithm=pki.key_algorithm_name(csr.public_key()),
        cert_type=cert_type,
        key_id=key_id,
    )
    db.add(row)
    db.commit()
    return row


@router.post("/csr", response_model=CSROut, status_code=201)
def submit_csr(body: CSRSubmitIn, db: Session = Depends(get_db)):
    """Recibe un CSR en PEM generado por el usuario (requisito 2)."""
    try:
        csr = pki.load_csr(body.pem)
    except pki.PKIError as exc:
        raise HTTPException(422, str(exc)) from exc
    return _csr_out(_store(db, csr, body.cert_type, None))


@router.post("/csr/generate", response_model=CSROut, status_code=201)
def generate_csr(body: CSRGenerateIn, db: Session = Depends(get_db)):
    """Genera el par de claves y el CSR en la plataforma; la clave queda en el almacén."""
    try:
        subject = pki.build_name(
            body.common_name,
            body.organization,
            body.organizational_unit,
            body.country,
            body.state,
            body.locality,
        )
        san = pki.build_san(body.san_dns, body.san_ips, body.san_emails)
        key = pki.generate_private_key(body.key_algorithm)
        csr = pki.build_csr(key, subject, san)
    except pki.PKIError as exc:
        raise HTTPException(422, str(exc)) from exc
    key_id = keystore.new_key_id()
    keystore.save_private_key(key_id, key)
    return _csr_out(_store(db, csr, body.cert_type, key_id))


@router.get("/csr", response_model=list[CSROut])
def list_csr(
    status: Literal["pending", "approved", "rejected"] | None = None,
    db: Session = Depends(get_db),
):
    query = select(CSRRequest).order_by(CSRRequest.id.desc())
    if status:
        query = query.where(CSRRequest.status == status)
    return [_csr_out(row) for row in db.scalars(query)]


def _pending(db: Session, csr_id: int) -> CSRRequest:
    # Bloqueo de fila: dos aprobaciones simultáneas no emiten dos certificados.
    row = db.scalars(
        select(CSRRequest).where(CSRRequest.id == csr_id).with_for_update()
    ).first()
    if row is None:
        raise HTTPException(404, "Solicitud no encontrada")
    if row.status != "pending":
        raise HTTPException(409, "La solicitud ya fue resuelta")
    return row


@router.post("/csr/{csr_id}/approve", response_model=CertificateOut, status_code=201)
def approve_csr(csr_id: int, body: CSRApproveIn, db: Session = Depends(get_db)):
    """Emite el certificado de servidor o cliente firmado por la CA (requisitos 3 y 4)."""
    _, ca_cert = authority.require_ca(db)
    row = _pending(db, csr_id)
    cert_type = body.cert_type or row.cert_type
    try:
        cert = pki.issue_certificate(
            pki.load_csr(row.pem),
            ca_cert,
            authority.load_ca_key(),
            cert_type,
            body.validity_days,
            authority.crl_url(),
        )
    except pki.PKIError as exc:
        raise HTTPException(422, str(exc)) from exc

    issued = Certificate(
        serial=pki.serial_hex(cert.serial_number),
        subject=cert.subject.rfc4514_string(),
        issuer=cert.issuer.rfc4514_string(),
        common_name=row.common_name,
        cert_type=cert_type,
        san=pki.san_strings(cert),
        key_algorithm=row.key_algorithm,
        fingerprint_sha256=pki.fingerprint(cert),
        not_before=cert.not_valid_before_utc,
        not_after=cert.not_valid_after_utc,
        pem=pki.cert_pem(cert),
        key_id=row.key_id,
        csr_id=row.id,
    )
    row.status = "approved"
    row.cert_type = cert_type
    row.decided_at = pki.utcnow()
    db.add(issued)
    db.commit()
    return certificate_out(issued)


@router.post("/csr/{csr_id}/reject", response_model=CSROut)
def reject_csr(csr_id: int, body: CSRRejectIn, db: Session = Depends(get_db)):
    row = _pending(db, csr_id)
    row.status = "rejected"
    row.reject_reason = body.reason or None
    row.decided_at = pki.utcnow()
    db.commit()
    return _csr_out(row)
