from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = (
        "postgresql+psycopg://certauthority:certauthority@localhost:5432/certauthority"
    )
    # Directorio de claves privadas (0700) con archivos PEM cifrados (0600).
    keys_dir: Path = Path("./keys")
    # Passphrase con la que se cifran todas las claves privadas en disco.
    ca_key_passphrase: str
    ca_key_size: int = 4096
    # Umbral por defecto para "próximo a vencer".
    alert_days: int = 30
    crl_validity_days: int = 7
    # URL pública de la API; se incluye en los certificados como punto de distribución de la CRL.
    public_base_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:5173"
    max_upload_mb: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()
