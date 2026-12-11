from urllib.parse import quote

from fastapi import HTTPException, Response, UploadFile

from ..config import get_settings
from ..models import Certificate
from ..schemas import CertificateOut
from ..services import authority, keystore


async def read_upload(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"El archivo supera el máximo de {get_settings().max_upload_mb} MB")
    return data


def download(content: bytes, filename: str, media_type: str) -> Response:
    safe = "".join(c if c.isascii() and (c.isalnum() or c in "._-") else "_" for c in filename) or "archivo"
    return Response(
        content,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename=\"{safe}\"; filename*=UTF-8''{quote(filename, safe='')}"
        },
    )


def certificate_out(cert: Certificate) -> CertificateOut:
    return CertificateOut(
        id=cert.id,
        serial=cert.serial,
        subject=cert.subject,
        issuer=cert.issuer,
        common_name=cert.common_name,
        cert_type=cert.cert_type,
        san=cert.san,
        key_algorithm=cert.key_algorithm,
        fingerprint_sha256=cert.fingerprint_sha256,
        not_before=cert.not_before,
        not_after=cert.not_after,
        status=authority.status_of(cert),
        days_remaining=authority.days_remaining(cert.not_after),
        has_private_key=keystore.has_private_key(cert.key_id),
        revoked_at=cert.revoked_at,
        revocation_reason=cert.revocation_reason,
        created_at=cert.created_at,
        pem=cert.pem,
    )
