from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from .database import Base


class UTCDateTime(TypeDecorator):
    """Fechas siempre en UTC y con zona, también en motores que la descartan (SQLite)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Se requiere una fecha con zona horaria")
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CertificateAuthority(Base):
    __tablename__ = "certificate_authority"

    # Una sola CA raíz: la fila siempre tiene id = 1.
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    subject: Mapped[str] = mapped_column(String(500))
    serial: Mapped[str] = mapped_column(String(64))
    not_before: Mapped[datetime] = mapped_column(UTCDateTime)
    not_after: Mapped[datetime] = mapped_column(UTCDateTime)
    pem: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class CSRRequest(Base):
    __tablename__ = "csr_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pem: Mapped[str] = mapped_column(Text)
    subject: Mapped[str] = mapped_column(String(500))
    common_name: Mapped[str] = mapped_column(String(255))
    san: Mapped[list] = mapped_column(JSON, default=list)
    key_algorithm: Mapped[str] = mapped_column(String(32))
    cert_type: Mapped[str] = mapped_column(String(16))  # server | client
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    # Identificador de la clave privada en el almacén, si la generó la plataforma.
    key_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    certificate: Mapped["Certificate | None"] = relationship(back_populates="csr")


class Certificate(Base):
    __tablename__ = "certificates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    serial: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    subject: Mapped[str] = mapped_column(String(500))
    issuer: Mapped[str] = mapped_column(String(500))
    common_name: Mapped[str] = mapped_column(String(255))
    cert_type: Mapped[str] = mapped_column(String(16))
    san: Mapped[list] = mapped_column(JSON, default=list)
    key_algorithm: Mapped[str] = mapped_column(String(32))
    fingerprint_sha256: Mapped[str] = mapped_column(String(64))
    not_before: Mapped[datetime] = mapped_column(UTCDateTime)
    not_after: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    pem: Mapped[str] = mapped_column(Text)
    key_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    revocation_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    csr_id: Mapped[int | None] = mapped_column(
        ForeignKey("csr_requests.id"), nullable=True, unique=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    csr: Mapped[CSRRequest | None] = relationship(back_populates="certificate")


class RevocationList(Base):
    __tablename__ = "revocation_lists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    crl_number: Mapped[int] = mapped_column(Integer, unique=True)
    pem: Mapped[str] = mapped_column(Text)
    this_update: Mapped[datetime] = mapped_column(UTCDateTime)
    next_update: Mapped[datetime] = mapped_column(UTCDateTime)
    revoked_count: Mapped[int] = mapped_column(Integer)


class DocumentSignature(Base):
    __tablename__ = "document_signatures"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    algorithm: Mapped[str] = mapped_column(String(32))
    signature_b64: Mapped[str] = mapped_column(Text)
    certificate_id: Mapped[int] = mapped_column(ForeignKey("certificates.id"))
    signed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    certificate: Mapped[Certificate] = relationship()
