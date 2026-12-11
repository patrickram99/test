"""Una prueba (o más) por cada requisito funcional del enunciado."""

import json
import os
import stat
import subprocess
from datetime import timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import Certificate
from app.services import keystore, pki

from .conftest import issue


def _check(result, key):
    return next(c for c in result["checks"] if c["key"] == key)


def _external_csr(cn="externo.lab", key=None):
    key = key or rsa.generate_private_key(public_exponent=65537, key_size=2048)
    csr = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(cn)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    return csr.public_bytes(serialization.Encoding.PEM).decode()


# --- Requisito 1: par de claves y certificado raíz ---------------------------


def test_ca_init_creates_self_signed_root(client):
    assert client.get("/api/ca").json() == {"initialized": False, "ca": None}
    created = client.post("/api/ca/init", json={"common_name": "CA Lab", "country": "pe"})
    assert created.status_code == 201
    assert client.get("/api/ca").json()["initialized"] is True

    cert = x509.load_pem_x509_certificate(client.get("/api/ca/certificate").content)
    assert cert.subject == cert.issuer
    cert.verify_directly_issued_by(cert)
    constraints = cert.extensions.get_extension_for_class(x509.BasicConstraints)
    assert constraints.critical and constraints.value.ca
    assert cert.subject.get_attributes_for_oid(NameOID.COUNTRY_NAME)[0].value == "PE"


def test_ca_cannot_be_initialized_twice(client, ca):
    assert client.post("/api/ca/init", json={"common_name": "Otra"}).status_code == 409


def test_ca_key_is_encrypted_with_restricted_permissions(client, ca):
    key_path = Path(os.environ["KEYS_DIR"]) / "ca.key.pem"
    if os.name == "nt":
        # Windows utiliza DACL, no los bits POSIX devueltos por stat.
        for path in (key_path, key_path.parent):
            acl = subprocess.run(["icacls", str(path)], capture_output=True, text=True, check=True).stdout
            assert "(I)" not in acl
            assert "(F)" in acl
    else:
        assert stat.S_IMODE(key_path.stat().st_mode) == 0o600
        assert stat.S_IMODE(key_path.parent.stat().st_mode) == 0o700
    assert b"ENCRYPTED PRIVATE KEY" in key_path.read_bytes()


def test_operations_require_initialized_ca(client):
    csr = client.post("/api/csr", json={"pem": _external_csr(), "cert_type": "server"}).json()
    assert client.post(f"/api/csr/{csr['id']}/approve", json={}).status_code == 409


# --- Requisito 2: recepción de CSR -------------------------------------------


def test_submit_external_csr(client, ca):
    response = client.post("/api/csr", json={"pem": _external_csr(), "cert_type": "server"})
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert body["common_name"] == "externo.lab"
    assert body["san"] == ["DNS:externo.lab"]
    assert body["has_private_key"] is False
    assert [c["id"] for c in client.get("/api/csr?status=pending").json()] == [body["id"]]


def test_reject_garbage_and_tampered_csr(client, ca):
    assert client.post("/api/csr", json={"pem": "no es un csr", "cert_type": "server"}).status_code == 422
    # Se cambia un byte del sujeto: la firma del CSR deja de verificar.
    tampered = x509.load_pem_x509_csr(_external_csr("aaaa.lab").encode()).public_bytes(
        serialization.Encoding.DER
    ).replace(b"aaaa.lab", b"bbbb.lab", 1)
    pem = x509.load_der_x509_csr(tampered).public_bytes(serialization.Encoding.PEM).decode()
    response = client.post("/api/csr", json={"pem": pem, "cert_type": "server"})
    assert response.status_code == 422
    assert "firma" in response.json()["detail"]


def test_reject_weak_rsa_key(client, ca):
    weak = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    response = client.post("/api/csr", json={"pem": _external_csr(key=weak), "cert_type": "server"})
    assert response.status_code == 422


def test_reject_csr_flow(client, ca):
    csr = client.post("/api/csr", json={"pem": _external_csr(), "cert_type": "server"}).json()
    rejected = client.post(f"/api/csr/{csr['id']}/reject", json={"reason": "Datos incorrectos"})
    assert rejected.json()["status"] == "rejected"
    assert client.post(f"/api/csr/{csr['id']}/approve", json={}).status_code == 409


# --- Requisitos 3 y 4: emisión y campos estándar -----------------------------


def test_issue_server_certificate_with_standard_fields(client, ca):
    issued = issue(
        client,
        "server",
        "web.lab",
        days=90,
        organization="Lab",
        san_dns=["web.lab", "www.web.lab"],
        san_ips=["10.0.0.5"],
    )
    cert = x509.load_pem_x509_certificate(issued["pem"].encode())
    root = x509.load_pem_x509_certificate(client.get("/api/ca/certificate").content)

    cert.verify_directly_issued_by(root)
    assert cert.issuer == root.subject
    assert "CN=web.lab" in issued["subject"] and "O=Lab" in issued["subject"]
    assert issued["san"] == ["DNS:web.lab", "DNS:www.web.lab", "IP:10.0.0.5"]
    lifetime = cert.not_valid_after_utc - cert.not_valid_before_utc
    assert lifetime == timedelta(days=90)
    eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert list(eku) == [ExtendedKeyUsageOID.SERVER_AUTH]
    assert cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca is False
    assert issued["status"] == "valid" and issued["has_private_key"] is True


def test_issue_client_certificate_ecdsa(client, ca):
    issued = issue(client, "client", "ana", key_algorithm="ecp256", san_emails=["ana@lab.pe"])
    cert = x509.load_pem_x509_certificate(issued["pem"].encode())
    eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert ExtendedKeyUsageOID.CLIENT_AUTH in eku
    assert issued["san"] == ["email:ana@lab.pe"]
    assert issued["key_algorithm"] == "ECDSA-secp256r1"


def test_server_certificate_without_san_gets_cn_as_san(client, ca):
    assert issue(client, "server", "solo-cn.lab")["san"] == ["DNS:solo-cn.lab"]


def test_csr_cannot_be_approved_twice(client, ca):
    csr = client.post("/api/csr", json={"pem": _external_csr(), "cert_type": "server"}).json()
    assert client.post(f"/api/csr/{csr['id']}/approve", json={}).status_code == 201
    assert client.post(f"/api/csr/{csr['id']}/approve", json={}).status_code == 409
    assert len(client.get("/api/certificates").json()) == 1


def test_invalid_san_is_rejected(client, ca):
    body = {"common_name": "x", "cert_type": "server", "san_ips": ["no-es-ip"]}
    assert client.post("/api/csr/generate", json=body).status_code == 422


# --- Requisito 5: listado con estado y vencimiento ---------------------------


def test_list_certificates_with_status(client, ca):
    issue(client, cn="largo", days=365)
    issue(client, cn="corto", days=10)
    revoked = issue(client, cn="revocado")
    client.post(f"/api/certificates/{revoked['id']}/revoke", json={})
    expired = issue(client, cn="vencido")
    with Session(get_engine()) as db:
        row = db.get(Certificate, expired["id"])
        row.not_after = pki.utcnow() - timedelta(days=1)
        db.commit()

    by_name = {c["common_name"]: c for c in client.get("/api/certificates").json()}
    assert {n: c["status"] for n, c in by_name.items()} == {
        "largo": "valid",
        "corto": "expiring",
        "revocado": "revoked",
        "vencido": "expired",
    }
    assert by_name["corto"]["days_remaining"] == 9
    assert by_name["largo"]["not_after"]
    only = client.get("/api/certificates?status=expiring").json()
    assert [c["common_name"] for c in only] == ["corto"]


# --- Requisito 6: revocación y CRL -------------------------------------------


def test_revoke_updates_crl(client, ca):
    root = x509.load_pem_x509_certificate(client.get("/api/ca/certificate").content)
    assert client.get("/api/crl").json()["crl_number"] == 1
    cert = issue(client)

    revoked = client.post(
        f"/api/certificates/{cert['id']}/revoke", json={"reason": "key_compromise"}
    ).json()
    assert revoked["status"] == "revoked" and revoked["revocation_reason"] == "key_compromise"

    info = client.get("/api/crl").json()
    assert info["crl_number"] == 2 and info["revoked_count"] == 1
    crl = x509.load_der_x509_crl(client.get("/api/crl/download?format=der").content)
    assert crl.is_signature_valid(root.public_key())
    entry = crl.get_revoked_certificate_by_serial_number(int(cert["serial"], 16))
    reason = entry.extensions.get_extension_for_class(x509.CRLReason).value.reason
    assert reason == x509.ReasonFlags.key_compromise
    assert b"BEGIN X509 CRL" in client.get("/api/crl/download").content

    assert client.post(f"/api/certificates/{cert['id']}/revoke", json={}).status_code == 409


# --- Requisito 7: validación -------------------------------------------------


def test_validate_good_certificate(client, ca):
    cert = issue(client)
    result = client.post("/api/validate", data={"pem": cert["pem"]}).json()
    assert result["valid"] is True
    assert all(c["ok"] for c in result["checks"])
    assert {c["key"] for c in result["checks"]} == {
        "issuer", "signature", "validity", "chain", "revocation",
    }
    assert result["certificate"]["registered_id"] == cert["id"]


def test_validate_accepts_der_upload(client, ca):
    cert = issue(client)
    der = client.get(f"/api/certificates/{cert['id']}/download?format=der").content
    result = client.post("/api/validate", files={"file": ("c.cer", der)}).json()
    assert result["valid"] is True


def test_validate_revoked_certificate(client, ca):
    cert = issue(client)
    client.post(f"/api/certificates/{cert['id']}/revoke", json={})
    result = client.post("/api/validate", data={"pem": cert["pem"]}).json()
    assert result["valid"] is False
    assert _check(result, "revocation")["ok"] is False
    assert _check(result, "signature")["ok"] is True


def test_validate_expired_certificate(client, ca):
    root = x509.load_pem_x509_certificate(client.get("/api/ca/certificate").content)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = pki.utcnow()
    expired = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "viejo")]))
        .issuer_name(root.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=30))
        .not_valid_after(now - timedelta(days=1))
        .sign(keystore.load_private_key("ca"), hashes.SHA256())
    )
    result = client.post("/api/validate", data={"pem": pki.cert_pem(expired)}).json()
    assert result["valid"] is False
    assert _check(result, "validity")["ok"] is False
    assert _check(result, "signature")["ok"] is True


def test_validate_certificate_from_another_ca(client, ca):
    """Mismo nombre de emisor, pero firmado con otra clave: debe fallar la firma."""
    root = x509.load_pem_x509_certificate(client.get("/api/ca/certificate").content)
    rogue_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = pki.utcnow()
    forged = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "falso")]))
        .issuer_name(root.subject)
        .public_key(rogue_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=30))
        .sign(rogue_key, hashes.SHA256())
    )
    result = client.post("/api/validate", data={"pem": pki.cert_pem(forged)}).json()
    assert result["valid"] is False
    assert _check(result, "issuer")["ok"] is True
    assert _check(result, "signature")["ok"] is False
    assert _check(result, "chain")["ok"] is False
    assert _check(result, "revocation")["ok"] is None


def test_validate_rejects_non_certificate(client, ca):
    assert client.post("/api/validate", data={"pem": "hola"}).status_code == 422
    assert client.post("/api/validate").status_code == 422


# --- Requisitos 8, 9 y 10: firma, verificación y detección de alteraciones ---

DOCUMENT = b"Contrato de laboratorio: pagar 100 soles."


def _sign(client, cert, content=DOCUMENT):
    response = client.post(
        "/api/documents/sign",
        files={"file": ("contrato.txt", content)},
        data={"certificate_id": str(cert["id"])},
    )
    assert response.status_code == 201, response.text
    sig = client.get(f"/api/documents/signatures/{response.json()['id']}/download")
    return response.json(), sig.content


def _verify(client, content, sig):
    response = client.post(
        "/api/documents/verify",
        files={"file": ("contrato.txt", content), "signature": ("contrato.txt.sig", sig)},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_sign_and_verify_document_rsa_and_ecdsa(client, ca):
    for algorithm, expected in (("rsa2048", "RSA-PSS-SHA256"), ("ecp256", "ECDSA-SHA256")):
        cert = issue(client, cn=f"firmante-{algorithm}", key_algorithm=algorithm)
        record, sig = _sign(client, cert)
        assert record["algorithm"] == expected
        result = _verify(client, DOCUMENT, sig)
        assert result["verdict"] == "valid" and result["valid"] is True
        assert all(c["ok"] for c in result["checks"])
        assert result["signer"]["registered_id"] == cert["id"]
    assert len(client.get("/api/documents/signatures").json()) == 2


def test_detects_altered_document(client, ca):
    _, sig = _sign(client, issue(client))
    result = _verify(client, DOCUMENT.replace(b"100", b"900"), sig)
    assert result["verdict"] == "altered" and result["altered"] is True
    assert result["valid"] is False
    assert _check(result, "signature")["ok"] is True
    assert _check(result, "integrity")["ok"] is False
    assert result["document_sha256"] != result["signed_sha256"]


def test_detects_tampered_signature_file(client, ca):
    cert = issue(client)
    _, sig = _sign(client, cert)
    altered_doc = DOCUMENT.replace(b"100", b"900")

    # Ataque: recalcular el hash en el .sig para que coincida con el documento alterado.
    import hashlib

    envelope = json.loads(sig)
    envelope["sha256"] = hashlib.sha256(altered_doc).hexdigest()
    result = _verify(client, altered_doc, json.dumps(envelope).encode())
    assert result["verdict"] == "invalid_signature"

    # Ataque: sustituir el certificado firmante por el de otra persona.
    other = issue(client, cn="otro")
    envelope = json.loads(sig)
    envelope["certificate"] = other["pem"]
    result = _verify(client, DOCUMENT, json.dumps(envelope).encode())
    assert result["verdict"] == "invalid_signature"


def test_signature_from_revoked_certificate_is_untrusted(client, ca):
    cert = issue(client)
    _, sig = _sign(client, cert)
    client.post(f"/api/certificates/{cert['id']}/revoke", json={})
    result = _verify(client, DOCUMENT, sig)
    assert result["verdict"] == "untrusted" and result["valid"] is False
    assert _check(result, "integrity")["ok"] is True


def test_verify_rejects_malformed_signature_file(client, ca):
    response = client.post(
        "/api/documents/verify",
        files={"file": ("a.txt", b"x"), "signature": ("a.sig", b"basura")},
    )
    assert response.status_code == 422


def test_signing_restrictions(client, ca):
    def sign(cert_id):
        return client.post(
            "/api/documents/sign",
            files={"file": ("a.txt", b"x")},
            data={"certificate_id": str(cert_id)},
        ).status_code

    assert sign(issue(client, "server", "srv.lab")["id"]) == 409  # no es de cliente
    csr = client.post("/api/csr", json={"pem": _external_csr(), "cert_type": "client"}).json()
    external = client.post(f"/api/csr/{csr['id']}/approve", json={}).json()
    assert sign(external["id"]) == 409  # la plataforma no tiene su clave
    revoked = issue(client)
    client.post(f"/api/certificates/{revoked['id']}/revoke", json={})
    assert sign(revoked["id"]) == 409
    assert sign(9999) == 404


# --- Requisito 11: exportación -----------------------------------------------


def test_export_formats(client, ca):
    cert = issue(client, cn="exportable")
    base = f"/api/certificates/{cert['id']}"

    pem = client.get(f"{base}/download").content
    der = client.get(f"{base}/download?format=der").content
    assert x509.load_pem_x509_certificate(pem) == x509.load_der_x509_certificate(der)
    chain = x509.load_pem_x509_certificates(client.get(f"{base}/download?format=chain").content)
    assert len(chain) == 2 and chain[1].subject == chain[1].issuer

    p12 = client.post(f"{base}/pkcs12", json={"password": "secreto"})
    assert p12.status_code == 200
    key, loaded, extra = pkcs12.load_key_and_certificates(p12.content, b"secreto")
    assert loaded == x509.load_pem_x509_certificate(pem)
    assert key.public_key().public_numbers() == loaded.public_key().public_numbers()
    assert len(extra) == 1


def test_export_ca_certificate_and_public_key(client, ca):
    root = x509.load_der_x509_certificate(client.get("/api/ca/certificate?format=der").content)
    pem_key = serialization.load_pem_public_key(client.get("/api/ca/public-key").content)
    der_key = serialization.load_der_public_key(
        client.get("/api/ca/public-key?format=der").content
    )
    assert pem_key.public_numbers() == root.public_key().public_numbers()
    assert der_key.public_numbers() == root.public_key().public_numbers()
    assert "attachment" in client.get("/api/ca/certificate").headers["content-disposition"]


def test_pkcs12_unavailable_for_external_csr(client, ca):
    csr = client.post("/api/csr", json={"pem": _external_csr(), "cert_type": "server"}).json()
    cert = client.post(f"/api/csr/{csr['id']}/approve", json={}).json()
    response = client.post(f"/api/certificates/{cert['id']}/pkcs12", json={"password": "secreto"})
    assert response.status_code == 409


# --- Requisito 12: alertas de vencimiento ------------------------------------


def test_expiring_alerts(client, ca):
    issue(client, cn="lejano", days=365)
    issue(client, cn="en-20", days=20)
    issue(client, cn="en-5", days=5)
    revoked = issue(client, cn="revocado", days=5)
    client.post(f"/api/certificates/{revoked['id']}/revoke", json={})

    alerts = client.get("/api/alerts").json()
    assert alerts["threshold_days"] == 30
    assert [c["common_name"] for c in alerts["expiring"]] == ["en-5", "en-20"]
    assert alerts["ca_expiring"] is False

    assert [c["common_name"] for c in client.get("/api/alerts?days=7").json()["expiring"]] == ["en-5"]
    assert len(client.get("/api/alerts?days=400").json()["expiring"]) == 3

    stats = client.get("/api/stats").json()
    assert stats["certificates"] == {
        "valid": 1, "expiring": 2, "expired": 0, "revoked": 1, "total": 4,
    }
