from typing import Literal

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import Certificate, CSRRequest, DocumentSignature
from ..schemas import CertificateOut, CRLOut, Pkcs12In, RevokeIn
from ..services import authority, keystore, pki
from .common import certificate_out, download, read_upload

router = APIRouter(tags=["Certificados"])

Status = Literal["valid", "expiring", "expired", "revoked"]


def _get(db: Session, cert_id: int, *, lock: bool = False) -> Certificate:
    query = select(Certificate).where(Certificate.id == cert_id)
    if lock:
        query = query.with_for_update()
    cert = db.scalars(query).first()
    if cert is None:
        raise HTTPException(404, "Certificado no encontrado")
    return cert


@router.get("/certificates", response_model=list[CertificateOut])
def list_certificates(status: Status | None = None, db: Session = Depends(get_db)):
    """Lista los certificados emitidos con su estado y vencimiento (requisito 5)."""
    rows = [certificate_out(c) for c in db.scalars(select(Certificate).order_by(Certificate.id.desc()))]
    return [r for r in rows if status is None or r.status == status]


@router.get("/certificates/{cert_id}", response_model=CertificateOut)
def get_certificate(cert_id: int, db: Session = Depends(get_db)):
    return certificate_out(_get(db, cert_id))


@router.post("/certificates/{cert_id}/revoke", response_model=CertificateOut)
def revoke_certificate(cert_id: int, body: RevokeIn, db: Session = Depends(get_db)):
    """Revoca el certificado y publica una CRL nueva en la misma transacción (requisito 6)."""
    _, ca_cert = authority.require_ca(db)
    cert = _get(db, cert_id, lock=True)
    if cert.revoked_at is not None:
        raise HTTPException(409, "El certificado ya está revocado")
    cert.revoked_at = pki.utcnow()
    cert.revocation_reason = body.reason
    db.flush()
    authority.regenerate_crl(db, ca_cert)
    db.commit()
    return certificate_out(cert)


# --- Exportación (requisito 11) ----------------------------------------------


@router.get("/certificates/{cert_id}/download")
def download_certificate(
    cert_id: int,
    format: Literal["pem", "der", "chain"] = "pem",
    db: Session = Depends(get_db),
):
    cert = _get(db, cert_id)
    name = cert.common_name
    if format == "der":
        der = pki.load_certificate(cert.pem.encode()).public_bytes(serialization.Encoding.DER)
        return download(der, f"{name}.cer", "application/pkix-cert")
    if format == "chain":
        ca_row, _ = authority.require_ca(db)
        return download(
            (cert.pem + ca_row.pem).encode(), f"{name}.chain.pem", "application/x-pem-file"
        )
    return download(cert.pem.encode(), f"{name}.crt.pem", "application/x-pem-file")


@router.post("/certificates/{cert_id}/pkcs12")
def export_pkcs12(cert_id: int, body: Pkcs12In, db: Session = Depends(get_db)):
    """Empaqueta certificado, clave privada y CA en un .p12 protegido con contraseña."""
    cert = _get(db, cert_id)
    if not keystore.has_private_key(cert.key_id):
        raise HTTPException(
            409, "La plataforma no guarda la clave privada de este certificado (CSR externo)"
        )
    _, ca_cert = authority.require_ca(db)
    data = pkcs12.serialize_key_and_certificates(
        cert.common_name.encode(),
        keystore.load_private_key(cert.key_id),
        pki.load_certificate(cert.pem.encode()),
        [ca_cert],
        serialization.BestAvailableEncryption(body.password.encode()),
    )
    return download(data, f"{cert.common_name}.p12", "application/x-pkcs12")


# --- CRL (requisito 6) --------------------------------------------------------


@router.get("/crl", response_model=CRLOut | None)
def crl_info(db: Session = Depends(get_db)):
    return authority.current_crl(db)


@router.post("/crl/regenerate", response_model=CRLOut, status_code=201)
def crl_regenerate(db: Session = Depends(get_db)):
    _, ca_cert = authority.require_ca(db)
    row = authority.regenerate_crl(db, ca_cert)
    db.commit()
    return row


@router.get("/crl/download")
def crl_download(format: Literal["pem", "der"] = "pem", db: Session = Depends(get_db)):
    row = authority.current_crl(db)
    if row is None:
        raise HTTPException(404, "Aún no se ha emitido ninguna CRL")
    if format == "der":
        der = x509.load_pem_x509_crl(row.pem.encode()).public_bytes(serialization.Encoding.DER)
        return download(der, "ca.crl", "application/pkix-crl")
    return download(row.pem.encode(), "ca.crl.pem", "application/x-pem-file")


# --- Validación (requisito 7) -------------------------------------------------


@router.post("/validate")
async def validate(
    file: UploadFile | None = File(default=None),
    pem: str | None = Form(default=None),
    db: Session = Depends(get_db),
):
    """Valida un certificado (archivo PEM/DER o texto PEM): firma, vigencia, cadena y CRL."""
    if file is not None:
        data = await read_upload(file)
    elif pem:
        data = pem.encode()
    else:
        raise HTTPException(422, "Envía un archivo de certificado o su contenido PEM")
    try:
        cert = pki.load_certificate(data)
    except pki.PKIError as exc:
        raise HTTPException(422, str(exc)) from exc
    return authority.validate_certificate(db, cert)


# --- Alertas y resumen (requisito 12) -----------------------------------------


@router.get("/alerts")
def alerts(days: int | None = Query(default=None, ge=1, le=3650), db: Session = Depends(get_db)):
    """Certificados vigentes que vencen dentro del umbral, del más urgente al menos."""
    days = days or get_settings().alert_days
    now = pki.utcnow()
    expiring = [
        certificate_out(c)
        for c in db.scalars(
            select(Certificate)
            .where(Certificate.revoked_at.is_(None), Certificate.not_after >= now)
            .order_by(Certificate.not_after)
        )
        if authority.status_of(c, now, days) == "expiring"
    ]
    ca_row = authority.get_ca_row(db)
    ca_days = authority.days_remaining(ca_row.not_after, now) if ca_row else None
    return {
        "threshold_days": days,
        "expiring": expiring,
        "ca_expiring": ca_days is not None and ca_days <= days,
        "ca_days_remaining": ca_days,
    }


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    counts = {"valid": 0, "expiring": 0, "expired": 0, "revoked": 0}
    now = pki.utcnow()
    for cert in db.scalars(select(Certificate)):
        counts[authority.status_of(cert, now)] += 1
    crl = authority.latest_crl(db)
    return {
        "ca_initialized": authority.get_ca_row(db) is not None,
        "certificates": {**counts, "total": sum(counts.values())},
        "pending_csr": db.scalar(
            select(func.count()).select_from(CSRRequest).where(CSRRequest.status == "pending")
        ),
        "signatures": db.scalar(select(func.count()).select_from(DocumentSignature)),
        "crl_number": crl.crl_number if crl else None,
        "alert_days": get_settings().alert_days,
    }
