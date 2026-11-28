"""Esquema inicial

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "certificate_authority",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("subject", sa.String(500), nullable=False),
        sa.Column("serial", sa.String(64), nullable=False),
        sa.Column("not_before", TS, nullable=False),
        sa.Column("not_after", TS, nullable=False),
        sa.Column("pem", sa.Text, nullable=False),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_table(
        "csr_requests",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("pem", sa.Text, nullable=False),
        sa.Column("subject", sa.String(500), nullable=False),
        sa.Column("common_name", sa.String(255), nullable=False),
        sa.Column("san", sa.JSON, nullable=False),
        sa.Column("key_algorithm", sa.String(32), nullable=False),
        sa.Column("cert_type", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("key_id", sa.String(64), nullable=True),
        sa.Column("reject_reason", sa.String(500), nullable=True),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("decided_at", TS, nullable=True),
    )
    op.create_index("ix_csr_requests_status", "csr_requests", ["status"])
    op.create_table(
        "certificates",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("serial", sa.String(64), nullable=False),
        sa.Column("subject", sa.String(500), nullable=False),
        sa.Column("issuer", sa.String(500), nullable=False),
        sa.Column("common_name", sa.String(255), nullable=False),
        sa.Column("cert_type", sa.String(16), nullable=False),
        sa.Column("san", sa.JSON, nullable=False),
        sa.Column("key_algorithm", sa.String(32), nullable=False),
        sa.Column("fingerprint_sha256", sa.String(64), nullable=False),
        sa.Column("not_before", TS, nullable=False),
        sa.Column("not_after", TS, nullable=False),
        sa.Column("pem", sa.Text, nullable=False),
        sa.Column("key_id", sa.String(64), nullable=True),
        sa.Column("revoked_at", TS, nullable=True),
        sa.Column("revocation_reason", sa.String(32), nullable=True),
        sa.Column("csr_id", sa.Integer, sa.ForeignKey("csr_requests.id"), nullable=True, unique=True),
        sa.Column("created_at", TS, nullable=False),
    )
    op.create_index("ix_certificates_serial", "certificates", ["serial"], unique=True)
    op.create_index("ix_certificates_not_after", "certificates", ["not_after"])
    op.create_table(
        "revocation_lists",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("crl_number", sa.Integer, nullable=False, unique=True),
        sa.Column("pem", sa.Text, nullable=False),
        sa.Column("this_update", TS, nullable=False),
        sa.Column("next_update", TS, nullable=False),
        sa.Column("revoked_count", sa.Integer, nullable=False),
    )
    op.create_table(
        "document_signatures",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("algorithm", sa.String(32), nullable=False),
        sa.Column("signature_b64", sa.Text, nullable=False),
        sa.Column("certificate_id", sa.Integer, sa.ForeignKey("certificates.id"), nullable=False),
        sa.Column("signed_at", TS, nullable=False),
    )


def downgrade() -> None:
    for table in (
        "document_signatures",
        "revocation_lists",
        "certificates",
        "csr_requests",
        "certificate_authority",
    ):
        op.drop_table(table)
