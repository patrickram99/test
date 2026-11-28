# Referencia de la API

Todas las rutas cuelgan de `/api`. La documentación interactiva (Swagger) está en `http://localhost:8000/docs`.

Los errores devuelven `{"detail": "mensaje"}` con estos códigos:

| Código | Significado |
|---|---|
| `404` | El recurso no existe |
| `409` | La operación no es posible en el estado actual (CA no inicializada, solicitud ya resuelta, certificado ya revocado) |
| `413` | El archivo supera el tamaño máximo |
| `422` | Datos de entrada inválidos (CSR mal formado, firma de CSR inválida, SAN incorrecto) |

## Autoridad certificadora

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/ca` | Estado de la CA y datos del certificado raíz |
| `POST` | `/ca/init` | Crea la clave y el certificado raíz. Cuerpo: `common_name`, `organization`, `country`, `validity_years` |
| `GET` | `/ca/certificate?format=pem\|der` | Descarga el certificado raíz |
| `GET` | `/ca/public-key?format=pem\|der` | Descarga la clave pública de la CA |

## Solicitudes (CSR)

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/csr` | Recibe un CSR externo. Cuerpo: `pem`, `cert_type` (`server` o `client`) |
| `POST` | `/csr/generate` | Genera clave y CSR. Cuerpo: `common_name`, `cert_type`, `key_algorithm` (`rsa2048`, `rsa4096`, `ecp256`), `san_dns`, `san_ips`, `san_emails`, y opcionalmente `organization`, `country` |
| `GET` | `/csr?status=pending\|approved\|rejected` | Lista las solicitudes |
| `POST` | `/csr/{id}/approve` | Emite el certificado. Cuerpo: `validity_days` (1–825), `cert_type` opcional |
| `POST` | `/csr/{id}/reject` | Rechaza la solicitud. Cuerpo: `reason` |

## Certificados

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/certificates?status=valid\|expiring\|expired\|revoked` | Lista con estado y vencimiento |
| `GET` | `/certificates/{id}` | Detalle |
| `POST` | `/certificates/{id}/revoke` | Revoca y emite una CRL nueva. Cuerpo: `reason` |
| `GET` | `/certificates/{id}/download?format=pem\|der\|chain` | Descarga el certificado |
| `POST` | `/certificates/{id}/pkcs12` | Descarga un `.p12` con la clave privada. Cuerpo: `password` |

Motivos de revocación admitidos: `unspecified`, `key_compromise`, `ca_compromise`, `affiliation_changed`, `superseded`, `cessation_of_operation`, `privilege_withdrawn`.

## Lista de revocación

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/crl` | Datos de la CRL vigente |
| `GET` | `/crl/download?format=pem\|der` | Descarga la CRL |
| `POST` | `/crl/regenerate` | Emite una CRL nueva |

## Validación

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/validate` | Formulario `multipart` con `file` (PEM o DER) o `pem` (texto) |

Respuesta:

```json
{
  "valid": false,
  "checks": [
    {"key": "issuer", "label": "Emisor", "ok": true, "detail": "…"},
    {"key": "signature", "label": "Firma", "ok": true, "detail": "…"},
    {"key": "validity", "label": "Vigencia", "ok": true, "detail": "…"},
    {"key": "chain", "label": "Cadena de confianza", "ok": true, "detail": "…"},
    {"key": "revocation", "label": "Revocación", "ok": false, "detail": "Revocado el …"}
  ],
  "certificate": {"subject": "…", "issuer": "…", "serial": "…", "registered_id": 1}
}
```

`ok` vale `null` cuando la comprobación no aplica (por ejemplo, la revocación de un certificado de otra CA).

## Documentos

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/documents/sign` | Formulario `multipart` con `file` y `certificate_id` |
| `GET` | `/documents/signatures` | Historial de firmas |
| `GET` | `/documents/signatures/{id}/download` | Descarga el archivo `.sig` |
| `POST` | `/documents/verify` | Formulario `multipart` con `file` (documento) y `signature` (`.sig`) |

La respuesta de `/documents/verify` incluye `verdict`, que vale `valid`, `altered`, `invalid_signature` o `untrusted`, además de las comprobaciones y los dos hashes (el firmado y el del documento recibido).

Formato del archivo `.sig`:

```json
{
  "format": "CertAuthority-Signature",
  "version": 1,
  "filename": "contrato.pdf",
  "sha256": "…",
  "algorithm": "RSA-PSS-SHA256",
  "signature": "…base64…",
  "signed_at": "2026-11-28T14:44:00+00:00",
  "certificate": "-----BEGIN CERTIFICATE-----…"
}
```

## Alertas y resumen

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/alerts?days=30` | Certificados vigentes que vencen dentro de `days` días |
| `GET` | `/stats` | Conteos por estado, solicitudes pendientes y número de CRL |
| `GET` | `/health` | Comprobación de vida |
