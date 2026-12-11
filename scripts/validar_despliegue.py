"""Comprobaciones HTTP del laboratorio de demostracion de la entrega.

No borra ni inicializa datos. Requiere los casos del manual en la instancia.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.serialization import pkcs12

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument('--base-url', default='http://127.0.0.1:8080')
args = parser.parse_args()
results = []


def check(name, actual, expected=True):
    ok = actual == expected
    results.append({'comprobacion': name, 'correcto': ok, 'obtenido': actual, 'esperado': expected})
    assert ok, results[-1]


try:
    with httpx.Client(base_url=args.base_url, timeout=30) as c:
        check('Interfaz web', c.get('/').status_code, 200)
        check('Ruta SPA de certificados', c.get('/certificados').status_code, 200)
        check('Proxy a la API', c.get('/api/health').json()['status'], 'ok')
        root = x509.load_pem_x509_certificate(c.get('/api/ca/certificate').content)
        root.verify_directly_issued_by(root)
        check('Raiz RSA 4096', root.public_key().key_size, 4096)
        public = serialization.load_pem_public_key(c.get('/api/ca/public-key').content)
        check('Clave publica exportada', public.public_numbers() == root.public_key().public_numbers())
        certs = c.get('/api/certificates').json()
        signer = next(x for x in certs if x['common_name'] == 'Firmante de demostracion')
        server = next(x for x in certs if x['common_name'] == 'web.laboratorio.test')
        check('SAN de servidor', 'DNS:web.laboratorio.test' in server['san'] and 'IP:127.0.0.1' in server['san'])
        check('Estado revocado', signer['status'], 'revoked')
        check('Alerta proxima a vencer', any(x['key_algorithm'].startswith('ECDSA') for x in c.get('/api/alerts').json()['expiring']))
        crl = x509.load_der_x509_crl(c.get('/api/crl/download?format=der').content)
        check('Firma de CRL', crl.is_signature_valid(root.public_key()))
        check('Serie revocada en CRL', crl.get_revoked_certificate_by_serial_number(int(signer['serial'],16)) is not None)
        check('CRL vigente', crl.next_update_utc > datetime.now(timezone.utc))
        der = c.get(f"/api/certificates/{server['id']}/download?format=der").content
        check('Exportacion DER', x509.load_der_x509_certificate(der) == x509.load_pem_x509_certificate(server['pem'].encode()))
        chain = c.get(f"/api/certificates/{server['id']}/download?format=chain").content
        check('Cadena exportada', len(x509.load_pem_x509_certificates(chain)), 2)
        validation = c.post('/api/validate', data={'pem': signer['pem']}).json()
        check('Validacion rechaza revocado', validation['valid'], False)
        client = next(x for x in certs if x['cert_type']=='client' and x['status'] in ('valid','expiring'))
        response = c.post(f"/api/certificates/{client['id']}/pkcs12", json={'password':'solo-verificacion-temporal'})
        check('Exportacion PKCS12', response.status_code, 200)
        key, cert, roots = pkcs12.load_key_and_certificates(response.content,b'solo-verificacion-temporal')
        check('Contenido PKCS12', key.public_key().public_numbers()==cert.public_key().public_numbers() and len(roots)==1)
        demo = ROOT/'docs/entrega/demo'
        verified = c.post('/api/documents/verify', files={
            'file': ('contrato.txt',(demo/'contrato-original.txt').read_bytes()),
            'signature':('contrato.sig',(demo/'contrato-original.txt.sig').read_bytes())}).json()
        check('Firma tras revocacion', verified['verdict'], 'untrusted')
finally:
    target = ROOT/'docs/entrega/evidencias/despliegue-http.json'
    target.write_text(json.dumps(results,indent=2,ensure_ascii=False),encoding='utf-8')
    print(f'{sum(x["correcto"] for x in results)}/{len(results)} comprobaciones HTTP correctas')
