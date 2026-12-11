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

## Windows: ejecución local sin PostgreSQL ni Docker

Este modo usa SQLite para la demostración. Requiere Python 3.12 o superior y
Node.js 22.12 o superior (o Node.js 24). Abre PowerShell en la raíz del clon.

Instala las dependencias una sola vez:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Push-Location frontend
npm.cmd ci
Pop-Location
```

Inicia la aplicación:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Iniciar-CertAuthority.ps1
```

- Aplicación: <http://localhost:5173>
- API y Swagger: <http://localhost:8000/docs>

El script crea `backend/.env` solo si no existe, con una contraseña aleatoria
para cifrar las claves; aplica las migraciones y arranca ambos servicios en
segundo plano, escuchando únicamente en esta computadora. Los puertos 5173 y
8000 deben estar libres. Si ya tienes un `backend/.env`, se conserva su configuración.

Para detenerlos:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Detener-CertAuthority.ps1
```

Los datos persisten en `backend/laboratorio.db`, las claves cifradas en
`backend/keys/` y los registros de ejecución en `.local/`. Ninguno se sube a Git.
Conserva el archivo `.env` junto con tus datos: perder su contraseña impide leer
las claves privadas guardadas. Cada compañero crea su propia CA y sus propios
certificados; clonar el código no copia los datos de otro laboratorio.

El lockfile del frontend fija las dependencias y sus hashes. Sus descargas
apuntan al espejo público `registry.npmmirror.com`, utilizado durante la
instalación local por cortes de conexión con el registro oficial. No es
necesario cambiar la configuración global de npm.

Para comprobar la compilación:

```powershell
Push-Location frontend
npm.cmd run build
Pop-Location
```

La entrega final se verificó con 37 pruebas en Windows/SQLite y las mismas 37
en Linux/PostgreSQL. Se corrigieron CRL vencidas, emisión con CA vencida y
descargas Unicode. Las claves utilizan DACL restringida en Windows y permisos
0700/0600 en Linux. El modo local sigue siendo una alternativa al despliegue Docker.

## Documentación de la entrega final

- [Manual de Usuario (PDF)](output/pdf/Manual_Usuario_CertAuthority.pdf): instalación, operación completa y 18 capturas reales.
- [Memoria Técnica Descriptiva (PDF)](output/pdf/Memoria_Tecnica_CertAuthority.pdf): arquitectura, diagramas, DER, diccionario de datos, implementación y pruebas.
- Fuentes editables LaTeX: `docs/entrega/latex/`.
- Evidencias de pruebas: `docs/entrega/evidencias/`.
- Esquema PostgreSQL sin datos: `docs/entrega/esquema-postgresql.sql`.

Para compilar de nuevo los PDF, instala Tectonic y ejecuta:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\Compilar-Documentos.ps1
```

Si cambias el modelo, regenera primero el diccionario con
`.\.venv\Scripts\python.exe scripts/generar_diccionario.py`.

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

Hay 37 pruebas que cubren los 12 requisitos funcionales y las regresiones de la revisión. Por defecto usan SQLite; para ejecutarlas contra PostgreSQL, define `TEST_DATABASE_URL` apuntando únicamente a una base exclusiva de pruebas, cuyas tablas se borran y recrean.

## Estructura

```
backend/    API, lógica PKI, migraciones y pruebas
frontend/   Aplicación web
docs/       Documentación
```
