# CertAuthority

Autoridad certificadora de laboratorio y gestor de firmas digitales (Proyecto 8, nivel 2). Emite, revoca y valida certificados X.509, y firma y verifica documentos.

El enunciado original está en [`instrucciones.md`](instrucciones.md) y la documentación completa en [`docs/`](docs/README.md).

![Panel](docs/capturas/12-panel.png)

## Inicio rápido

Requiere Docker con Compose.

```bash
cp .env.example .env        # y cambia CA_KEY_PASSPHRASE
docker compose up -d --build
```

- Aplicación: <http://localhost:8080>
- Documentación interactiva de la API: <http://localhost:8000/docs>

El primer paso dentro de la aplicación es crear la CA raíz en **Autoridad (CA)**. El recorrido completo para una demostración está en [`docs/demo.md`](docs/demo.md).

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic |
| Criptografía | `cryptography` (OpenSSL por debajo) |
| Base de datos | PostgreSQL 16 |
| Frontend | React 19, Vite, TypeScript, Tailwind CSS, TanStack Query |
| Claves | PEM PKCS#8 cifrado, archivos `0600` en directorio `0700` |

## Pruebas

```bash
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

Hay 31 pruebas que cubren los 12 requisitos funcionales. Por defecto usan SQLite; para ejecutarlas contra PostgreSQL, define `TEST_DATABASE_URL`.

## Estructura

```
backend/    API, lógica PKI, migraciones y pruebas
frontend/   Aplicación web
docs/       Documentación
```
