# Instalación

## Con Docker (recomendado)

Requiere Docker con Compose.

```bash
cp .env.example .env
# Edita .env y cambia CA_KEY_PASSPHRASE
docker compose up -d --build
```

| Servicio | URL |
|---|---|
| Aplicación | <http://localhost:8080> |
| API (Swagger) | <http://localhost:8000/docs> |

Las migraciones de la base de datos se aplican solas al arrancar. Los datos persisten en dos volúmenes: `pgdata` (base de datos) y `keys` (claves privadas).

Para detener la plataforma:

```bash
docker compose down        # conserva los datos
docker compose down -v     # borra la base de datos y TODAS las claves, incluida la de la CA
```

## En modo desarrollo

Requiere Python 3.12 o superior, Node.js 22 y un PostgreSQL 16 accesible.

### Base de datos

```sql
CREATE USER certauthority PASSWORD 'certauthority';
CREATE DATABASE certauthority OWNER certauthority;
```

### Backend

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env                 # ajusta DATABASE_URL y CA_KEY_PASSPHRASE
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev                          # http://localhost:5173
```

El servidor de desarrollo reenvía `/api` a `http://localhost:8000`. Para apuntar a otra dirección, define `VITE_API_TARGET`.

## Variables de configuración

| Variable | Valor por defecto | Descripción |
|---|---|---|
| `CA_KEY_PASSPHRASE` | (obligatoria) | Passphrase con la que se cifran las claves privadas en disco |
| `DATABASE_URL` | `postgresql+psycopg://certauthority:certauthority@localhost:5432/certauthority` | Conexión a PostgreSQL |
| `KEYS_DIR` | `./keys` | Directorio de claves privadas |
| `CA_KEY_SIZE` | `4096` | Bits de la clave RSA de la CA |
| `ALERT_DAYS` | `30` | Días de anticipación para el estado "por vencer" |
| `CRL_VALIDITY_DAYS` | `7` | Días hasta la próxima actualización declarada en la CRL |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | URL pública; se graba en los certificados como punto de distribución de la CRL |
| `CORS_ORIGINS` | `http://localhost:5173` | Orígenes permitidos, separados por coma |
| `MAX_UPLOAD_MB` | `20` | Tamaño máximo de los archivos subidos |

`PUBLIC_BASE_URL` queda grabada en cada certificado emitido. Si la plataforma va a ser accesible desde otros equipos, configúrala antes de emitir.

## Pruebas

```bash
cd backend
.venv/bin/python -m pytest
```

Por defecto las pruebas usan una base SQLite temporal y un directorio de claves temporal, sin tocar los datos reales. Para ejecutarlas contra PostgreSQL:

```bash
TEST_DATABASE_URL=postgresql+psycopg://certauthority:certauthority@localhost:5432/certauthority_test \
  .venv/bin/python -m pytest
```

La base indicada en `TEST_DATABASE_URL` se vacía en cada prueba: usa una dedicada.

## Empezar de cero

La CA solo se inicializa una vez. Para crear una nueva hay que borrar la base de datos y el directorio de claves (`docker compose down -v` en Docker). Los certificados emitidos por la CA anterior dejan de ser válidos.
