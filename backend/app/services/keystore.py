"""Almacén de claves privadas: PEM PKCS#8 cifrado, archivos 0600 en un directorio 0700."""

import os
import re
import uuid
from pathlib import Path

from cryptography.hazmat.primitives import serialization

from ..config import get_settings

CA_KEY_ID = "ca"
_KEY_ID_RE = re.compile(r"^[a-z0-9]{1,64}$")


def new_key_id() -> str:
    return uuid.uuid4().hex


def _path(key_id: str) -> Path:
    if not _KEY_ID_RE.match(key_id):
        raise ValueError("Identificador de clave inválido")
    directory = get_settings().keys_dir
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    return directory / f"{key_id}.key.pem"


def save_private_key(key_id: str, key, *, overwrite: bool = False) -> None:
    passphrase = get_settings().ca_key_passphrase.encode()
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(passphrase),
    )
    path = _path(key_id)
    if overwrite and path.exists():
        path.unlink()
    # O_EXCL: nunca se pisa una clave existente; el modo 0600 se aplica al crear.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(pem)
    os.chmod(path, 0o600)


def load_private_key(key_id: str):
    passphrase = get_settings().ca_key_passphrase.encode()
    return serialization.load_pem_private_key(_path(key_id).read_bytes(), passphrase)


def has_private_key(key_id: str | None) -> bool:
    return bool(key_id) and _path(key_id).exists()
