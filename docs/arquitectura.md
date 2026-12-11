# Arquitectura

## Componentes

```
Navegador ──► web (nginx + React) ──/api──► api (FastAPI) ──► db (PostgreSQL)
                                              │
                                              └──► volumen de claves (PEM cifrados)
```

| Servicio | Función |
|---|---|
| `web` | Sirve la aplicación React y reenvía `/api` al backend |
| `api` | API REST y toda la lógica criptográfica |
| `db` | Registro de la CA, solicitudes, certificados, CRL y firmas |
| Volumen `keys` | Claves privadas cifradas; solo lo monta `api` |

Las claves privadas viven en archivos y no en la base de datos. Así, una copia o una fuga de la base no expone ninguna clave.

## Backend

```
backend/app/
├── main.py            Aplicación FastAPI y registro de rutas
├── config.py          Configuración por variables de entorno
├── database.py        Motor y sesiones de SQLAlchemy
├── models.py          Tablas
├── schemas.py         Modelos de entrada y salida de la API
├── services/
│   ├── pki.py         Criptografía pura: claves, X.509, CRL, firmas
│   ├── keystore.py    Almacén de claves privadas en disco
│   └── authority.py   Estado de la CA, CRL y validación (usa la base de datos)
└── routers/
    ├── ca.py          CA raíz y sus exportaciones
    ├── csr.py         Solicitudes y emisión
    ├── certificates.py  Listado, revocación, exportación, CRL, validación, alertas
    └── documents.py   Firma y verificación de documentos
```

`pki.py` no conoce la base de datos ni HTTP: recibe y devuelve objetos de `cryptography`. Esto permite probar la criptografía de forma aislada.

## Modelo de datos

| Tabla | Contenido | Campos principales |
|---|---|---|
| `certificate_authority` | La CA raíz (una sola fila, `id = 1`) | sujeto, serie, vigencia, PEM |
| `csr_requests` | Solicitudes recibidas | PEM, sujeto, SAN, tipo, estado, `key_id` |
| `certificates` | Certificados emitidos | serie, sujeto, emisor, SAN, vigencia, PEM, revocación, `key_id` |
| `revocation_lists` | Historial de CRL emitidas | número, PEM, fechas, cantidad de revocados |
| `document_signatures` | Firmas realizadas | archivo, SHA-256, algoritmo, firma, certificado |

`key_id` es el nombre del archivo de clave en el almacén. Es nulo cuando el CSR lo generó el usuario fuera de la plataforma.

El estado de un certificado (vigente, por vencer, vencido, revocado) no se guarda: se calcula en cada consulta a partir de las fechas y de la revocación, por lo que nunca queda desactualizado.

El esquema se crea con migraciones de Alembic (`backend/alembic/versions/`), que se aplican al arrancar el contenedor `api`.

La Memoria Técnica de `output/pdf/` incluye el DER físico y el diccionario de
todos los campos, generado desde los modelos. Solo existen dos relaciones FK:
`certificates.csr_id` (nullable y único) y `document_signatures.certificate_id`
(obligatorio). Las asociaciones con la raíz son criptográficas y lógicas; no
hay una FK adicional que no figure en el esquema.

## Frontend

```
frontend/src/
├── api.ts       Cliente de la API y tipos
├── ui.tsx       Componentes compartidos
├── App.tsx      Navegación y rutas
└── pages/       Panel, Autoridad, Solicitudes, Certificados, Validar, Documentos
```

## Decisiones de diseño

| Decisión | Motivo |
|---|---|
| Sin usuarios ni inicio de sesión | El enunciado no lo pide; la plataforma la opera una sola persona en un laboratorio |
| Solo CA raíz, sin intermedias | Es lo que pide el enunciado. La cadena es de dos niveles: certificado → raíz |
| Firma separada (`.sig`) | Sirve para cualquier tipo de archivo y no altera el documento original |
| Se firma el SHA-256 del documento | Permite distinguir "documento alterado" de "firma inválida" al verificar |
| La plataforma firma con claves que ella guarda | Evita pedir al usuario que suba su clave privada en cada firma |
| CRL regenerada en cada revocación | La lista publicada siempre está al día |
| Bloqueo de fila al aprobar y revocar | Dos peticiones simultáneas no emiten dos certificados para un mismo CSR |
