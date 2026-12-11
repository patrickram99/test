"""Regresiones encontradas durante la revision final de los RF06, RF07 y RF11."""
import json
from datetime import timedelta

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import RevocationList
from app.services import authority, pki
from .conftest import issue


def stale_crl():
    now = pki.utcnow()
    with Session(get_engine()) as db:
        _, root = authority.require_ca(db)
        crl = (x509.CertificateRevocationListBuilder().issuer_name(root.subject)
               .last_update(now - timedelta(days=9)).next_update(now - timedelta(days=2))
               .add_extension(x509.CRLNumber(100), critical=False)
               .sign(authority.load_ca_key(), hashes.SHA256()))
        db.add(RevocationList(crl_number=100, pem=crl.public_bytes(serialization.Encoding.PEM).decode(),
                             this_update=crl.last_update_utc, next_update=crl.next_update_utc, revoked_count=0))
        db.commit()


def test_expired_crl_is_rejected_and_renewed_on_publication(client, ca):
    cert = issue(client)
    stale_crl()
    result = client.post('/api/validate', data={'pem': cert['pem']}).json()
    assert result['valid'] is False
    assert next(c for c in result['checks'] if c['key'] == 'revocation')['ok'] is False
    renewed = x509.load_pem_x509_crl(client.get('/api/crl/download').content)
    assert renewed.next_update_utc > pki.utcnow()
    assert renewed.extensions.get_extension_for_class(x509.CRLNumber).value.crl_number == 101
    assert client.post('/api/validate', data={'pem': cert['pem']}).json()['valid'] is True


def test_unicode_exports_and_signature_download(client, ca):
    cert = issue(client, cn='Prueba-\u6d4b\u8bd5')
    for fmt in ('pem', 'der', 'chain'):
        response = client.get(f"/api/certificates/{cert['id']}/download?format={fmt}")
        assert response.status_code == 200
        assert "filename*=UTF-8''" in response.headers['content-disposition']
    assert client.post(f"/api/certificates/{cert['id']}/pkcs12", json={'password': 'demo-pruebas'}).status_code == 200
    signed = client.post('/api/documents/sign', files={'file': ('\u6d4b\u8bd5.txt', b'documento')},
                         data={'certificate_id': str(cert['id'])})
    assert signed.status_code == 201
    assert client.get(f"/api/documents/signatures/{signed.json()['id']}/download").status_code == 200


def test_expired_root_rejects_issuance_cleanly(client, ca, monkeypatch):
    csr = client.post('/api/csr/generate', json={'common_name': 'QA', 'cert_type': 'client'}).json()
    future = pki.utcnow() + timedelta(days=365 * 11)
    monkeypatch.setattr(pki, 'utcnow', lambda: future)
    response = client.post(f"/api/csr/{csr['id']}/approve", json={})
    assert response.status_code == 422
    assert 'CA no est' in response.json()['detail']


def test_document_upload_limit(client, ca, monkeypatch):
    from app.config import get_settings
    cert = issue(client)
    monkeypatch.setattr(get_settings(), 'max_upload_mb', 1)
    response = client.post('/api/documents/sign', files={'file': ('grande.txt', b'x' * (1024 * 1024 + 1))},
                           data={'certificate_id': str(cert['id'])})
    assert response.status_code == 413


def test_signature_version_and_algorithm_are_checked(client, ca):
    cert = issue(client)
    content = b'documento original'
    signed = client.post('/api/documents/sign', files={'file': ('a.txt', content)},
                         data={'certificate_id': str(cert['id'])}).json()
    original = client.get(f"/api/documents/signatures/{signed['id']}/download").json()
    for change in ({'version': 999}, {'algorithm': 'algoritmo-inventado'}):
        envelope = {**original, **change}
        result = client.post('/api/documents/verify', files={'file': ('a.txt', content),
                             'signature': ('a.sig', json.dumps(envelope).encode())})
        assert result.status_code == 422


def test_stale_crl_prevents_document_signing(client, ca):
    cert = issue(client)
    stale_crl()
    response = client.post('/api/documents/sign', files={'file': ('a.txt', b'x')},
                           data={'certificate_id': str(cert['id'])})
    assert response.status_code == 409
