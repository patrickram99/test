from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CertType = Literal["server", "client"]
KeyAlgorithm = Literal["rsa2048", "rsa4096", "ecp256"]
RevocationReason = Literal[
    "unspecified",
    "key_compromise",
    "ca_compromise",
    "affiliation_changed",
    "superseded",
    "cessation_of_operation",
    "privilege_withdrawn",
]


class SubjectIn(BaseModel):
    common_name: str = Field(min_length=1, max_length=64)
    organization: str | None = Field(default=None, max_length=64)
    organizational_unit: str | None = Field(default=None, max_length=64)
    country: str | None = Field(default=None, pattern=r"^[A-Za-z]{2}$")
    state: str | None = Field(default=None, max_length=128)
    locality: str | None = Field(default=None, max_length=128)


class CAInitIn(SubjectIn):
    validity_years: int = Field(default=10, ge=1, le=30)


class CAOut(BaseModel):
    subject: str
    serial: str
    not_before: datetime
    not_after: datetime
    days_remaining: int
    fingerprint_sha256: str
    key_algorithm: str
    created_at: datetime


class CAStatus(BaseModel):
    initialized: bool
    ca: CAOut | None = None


class CSRSubmitIn(BaseModel):
    pem: str = Field(min_length=1, max_length=20000)
    cert_type: CertType


class CSRGenerateIn(SubjectIn):
    cert_type: CertType
    key_algorithm: KeyAlgorithm = "rsa2048"
    san_dns: list[str] = Field(default_factory=list, max_length=50)
    san_ips: list[str] = Field(default_factory=list, max_length=50)
    san_emails: list[str] = Field(default_factory=list, max_length=50)


class CSROut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject: str
    common_name: str
    san: list[str]
    key_algorithm: str
    cert_type: CertType
    status: Literal["pending", "approved", "rejected"]
    has_private_key: bool
    reject_reason: str | None
    created_at: datetime
    decided_at: datetime | None
    certificate_id: int | None
    pem: str


class CSRApproveIn(BaseModel):
    validity_days: int = Field(default=365, ge=1, le=825)
    cert_type: CertType | None = None


class CSRRejectIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class CertificateOut(BaseModel):
    id: int
    serial: str
    subject: str
    issuer: str
    common_name: str
    cert_type: CertType
    san: list[str]
    key_algorithm: str
    fingerprint_sha256: str
    not_before: datetime
    not_after: datetime
    status: Literal["valid", "expiring", "expired", "revoked"]
    days_remaining: int
    has_private_key: bool
    revoked_at: datetime | None
    revocation_reason: str | None
    created_at: datetime
    pem: str


class RevokeIn(BaseModel):
    reason: RevocationReason = "unspecified"


class Pkcs12In(BaseModel):
    password: str = Field(min_length=4, max_length=128)


class CRLOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    crl_number: int
    this_update: datetime
    next_update: datetime
    revoked_count: int


class SignatureOut(BaseModel):
    id: int
    filename: str
    sha256: str
    algorithm: str
    certificate_id: int
    signer: str
    signed_at: datetime
