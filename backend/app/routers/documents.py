"""Firma y verificación de documentos con firma separada (.sig) — requisitos 8, 9 y 10."""

import base64
import binascii
import hashlib
import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Certificate, DocumentSignature
from ..schemas import SignatureOut
from ..services import authority, keystore, pki
from .common import download, read_upload

router = APIRouter(tags=["Documentos"])

ENVELOPE_FORMAT = "CertAuthority-Signature"


def _signature_out(row: DocumentSignature) -> SignatureOut:
    return SignatureOut(
        id=row.id,
        filename=row.filename,
        sha256=row.sha256,
        algorithm=row.algorithm,
        certificate_id=row.certificate_id,
        signer=row.certificate.common_name,
        signed_at=row.signed_at,
    )


def _envelope(row: DocumentSignature) -> bytes:
    return json.dumps(
        {
            "format": ENVELOPE_FORMAT,
            "version": 1,
            "filename": row.filename,
            "sha256": row.sha256,
            "algorithm": row.algorithm,
            "signature": row.signature_b64,
            "signed_at": row.signed_at.isoformat(),
            "certificate": row.certificate.pem,
        },
        indent=2,
        ensure_ascii=False,
    ).encode()


@router.post("/documents/sign", response_model=SignatureOut, status_code=201)
async def sign_document(
    file: UploadFile = File(...),
    certificate_id: int = Form(...),
    db: Session = Depends(get_db),
):
    """Firma el SHA-256 del documento con la clave privada de un certificado de cliente."""
    cert = db.get(Certificate, certificate_id)
    if cert is None:
        raise HTTPException(404, "Certificado no encontrado")
    if cert.cert_type != "client":
        raise HTTPException(409, "Solo los certificados de cliente pueden firmar documentos")
    if not keystore.has_private_key(cert.key_id):
        raise HTTPException(
            409, "La plataforma no guarda la clave privada de este certificado (CSR externo)"
        )
    status = authority.status_of(cert)
    if status in ("revoked", "expired"):
        raise HTTPException(409, "El certificado está revocado o vencido y no puede firmar")
    if not authority.validate_certificate(db, pki.load_certificate(cert.pem.encode()))["valid"]:
        raise HTTPException(409, "El certificado o su cadena de confianza no son válidos; revise la CA y la CRL")

    data = await read_upload(file)
    digest = hashlib.sha256(data)
    algorithm, signature = pki.sign_digest(keystore.load_private_key(cert.key_id), digest.digest())
    row = DocumentSignature(
        filename=(file.filename or "documento")[:255],
        sha256=digest.hexdigest(),
        algorithm=algorithm,
        signature_b64=base64.b64encode(signature).decode(),
        certificate_id=cert.id,
        signed_at=pki.utcnow(),
    )
    db.add(row)
    db.commit()
    return _signature_out(row)


@router.get("/documents/signatures", response_model=list[SignatureOut])
def list_signatures(db: Session = Depends(get_db)):
    rows = db.scalars(select(DocumentSignature).order_by(DocumentSignature.id.desc()))
    return [_signature_out(row) for row in rows]


@router.get("/documents/signatures/{signature_id}/download")
def download_signature(signature_id: int, db: Session = Depends(get_db)):
    row = db.get(DocumentSignature, signature_id)
    if row is None:
        raise HTTPException(404, "Firma no encontrada")
    return download(_envelope(row), f"{row.filename}.sig", "application/json")


@router.post("/documents/verify")
async def verify_document(
    file: UploadFile = File(...),
    signature: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Verifica documento + .sig y distingue firma válida, documento alterado y firma inválida."""
    data = await read_upload(file)
    try:
        envelope = json.loads(await read_upload(signature))
        if not isinstance(envelope, dict) or envelope.get("format") != ENVELOPE_FORMAT or envelope.get("version") != 1:
            raise ValueError
        signed_hash = bytes.fromhex(envelope["sha256"])
        raw_signature = base64.b64decode(envelope["signature"], validate=True)
        cert = pki.load_certificate(envelope["certificate"].encode())
        if len(signed_hash) != 32:
            raise ValueError
        public_key = cert.public_key()
        actual_algorithm = "RSA-PSS-SHA256" if isinstance(public_key, pki.rsa.RSAPublicKey) else "ECDSA-SHA256"
        if envelope.get("algorithm") != actual_algorithm:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError, binascii.Error) as exc:
        raise HTTPException(422, "El archivo de firma (.sig) no tiene un formato válido") from exc

    document_hash = hashlib.sha256(data).digest()
    # La firma se comprueba contra el hash declarado en el .sig: si verifica, ese hash es el
    # que realmente se firmó, y compararlo con el del documento revela si este fue alterado.
    signature_ok = pki.verify_digest(cert.public_key(), raw_signature, signed_hash)
    integrity_ok = signature_ok and document_hash == signed_hash
    cert_result = authority.validate_certificate(db, cert)

    checks = [
        {
            "key": "signature",
            "label": "Firma digital",
            "ok": signature_ok,
            "detail": "La firma corresponde a la clave pública del certificado firmante"
            if signature_ok
            else "La firma no corresponde al certificado: el .sig fue manipulado o es de otra clave",
        },
        {
            "key": "integrity",
            "label": "Integridad del documento",
            "ok": integrity_ok if signature_ok else None,
            "detail": "El contenido es idéntico al que se firmó"
            if integrity_ok
            else (
                "El documento fue alterado después de su firma: su SHA-256 no coincide con el firmado"
                if signature_ok
                else "No se puede evaluar sin una firma auténtica"
            ),
        },
        {
            "key": "certificate",
            "label": "Certificado firmante",
            "ok": cert_result["valid"],
            "detail": "Emitido por la CA, vigente y no revocado"
            if cert_result["valid"]
            else "; ".join(c["detail"] for c in cert_result["checks"] if c["ok"] is False),
        },
    ]

    if not signature_ok:
        verdict = "invalid_signature"
    elif not integrity_ok:
        verdict = "altered"
    elif not cert_result["valid"]:
        verdict = "untrusted"
    else:
        verdict = "valid"

    return {
        "verdict": verdict,
        "valid": verdict == "valid",
        "altered": verdict == "altered",
        "checks": checks,
        "document_sha256": document_hash.hex(),
        "signed_sha256": signed_hash.hex(),
        "algorithm": actual_algorithm,
        "signed_at": envelope.get("signed_at"),
        "original_filename": envelope.get("filename"),
        "signer": cert_result["certificate"],
        "certificate_checks": cert_result["checks"],
    }
