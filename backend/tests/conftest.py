import os
import shutil
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="certauthority-tests-"))
# Las pruebas usan SQLite salvo que se indique otra base con TEST_DATABASE_URL.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_TMP / 'test.db'}")
os.environ["KEYS_DIR"] = str(_TMP / "keys")
os.environ["CA_KEY_PASSPHRASE"] = "passphrase-de-pruebas"
os.environ["CA_KEY_SIZE"] = "2048"  # 4096 haría lentas las pruebas

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, get_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import keystore  # noqa: E402


@pytest.fixture
def client():
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    shutil.rmtree(_TMP / "keys", ignore_errors=True)
    keystore._protect_directory.cache_clear()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def ca(client):
    response = client.post(
        "/api/ca/init",
        json={"common_name": "CA de Laboratorio", "organization": "Lab", "country": "PE"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def issue(client, cert_type="client", cn="usuario", days=365, **extra):
    """Genera un CSR en la plataforma y lo aprueba. Devuelve el certificado emitido."""
    body = {"common_name": cn, "cert_type": cert_type, **extra}
    csr = client.post("/api/csr/generate", json=body)
    assert csr.status_code == 201, csr.text
    cert = client.post(f"/api/csr/{csr.json()['id']}/approve", json={"validity_days": days})
    assert cert.status_code == 201, cert.text
    return cert.json()
