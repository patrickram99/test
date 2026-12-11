# Cumplimiento de requisitos

Cada requisito funcional del enunciado, dónde se usa en la aplicación, qué endpoint lo implementa y qué prueba automática lo verifica. Las 37 pruebas están en `backend/tests/test_api.py` y `backend/tests/test_regressions.py`. La entrega del 11/12/2026 pasó la suite en Windows/SQLite y Linux/PostgreSQL.

| N.º | Requisito | Pantalla | Endpoint | Pruebas |
|---|---|---|---|---|
| 1 | Generar el par de claves y el certificado raíz | Autoridad (CA) | `POST /api/ca/init` | `test_ca_init_creates_self_signed_root`, `test_ca_key_is_encrypted_with_restricted_permissions` |
| 2 | Recibir solicitudes CSR | Solicitudes | `POST /api/csr`, `POST /api/csr/generate` | `test_submit_external_csr`, `test_reject_garbage_and_tampered_csr` |
| 3 | Emitir certificados de servidor y de cliente | Solicitudes → Revisar | `POST /api/csr/{id}/approve` | `test_issue_server_certificate_with_standard_fields`, `test_issue_client_certificate_ecdsa` |
| 4 | Campos estándar: sujeto, emisor, vigencia, SAN | Solicitudes, detalle del certificado | `POST /api/csr/{id}/approve` | `test_issue_server_certificate_with_standard_fields`, `test_server_certificate_without_san_gets_cn_as_san` |
| 5 | Listar certificados con estado y vencimiento | Certificados | `GET /api/certificates` | `test_list_certificates_with_status` |
| 6 | Revocar y mantener la CRL actualizada | Certificados → Ver → Revocar; Autoridad (CA) | `POST /api/certificates/{id}/revoke`, `GET /api/crl/download` | `test_revoke_updates_crl` |
| 7 | Validar firma, vigencia y cadena de confianza | Validar certificado | `POST /api/validate` | `test_validate_good_certificate`, `test_validate_revoked_certificate`, `test_validate_expired_certificate`, `test_validate_certificate_from_another_ca` |
| 8 | Firmar un documento con una clave privada | Firmar y verificar | `POST /api/documents/sign` | `test_sign_and_verify_document_rsa_and_ecdsa`, `test_signing_restrictions` |
| 9 | Verificar la firma y mostrar si es válida e íntegra | Firmar y verificar | `POST /api/documents/verify` | `test_sign_and_verify_document_rsa_and_ecdsa` |
| 10 | Detectar y reportar un documento alterado | Firmar y verificar | `POST /api/documents/verify` | `test_detects_altered_document`, `test_detects_tampered_signature_file` |
| 11 | Exportar certificados y la clave pública de la CA | Autoridad (CA), detalle del certificado | `GET /api/ca/certificate`, `GET /api/ca/public-key`, `GET /api/certificates/{id}/download`, `POST /api/certificates/{id}/pkcs12` | `test_export_formats`, `test_export_ca_certificate_and_public_key` |
| 12 | Alertar sobre certificados próximos a vencer | Panel | `GET /api/alerts` | `test_expiring_alerts` |

## Detalle por requisito

### 1. Certificado raíz

La CA usa una clave RSA de 4096 bits y un certificado autofirmado con SHA-256. El certificado lleva `BasicConstraints` (CA, crítica, `pathLen=0`) y `KeyUsage` limitado a firmar certificados y CRL. Solo se puede inicializar una vez; un segundo intento devuelve `409`.

### 2. Recepción de CSR

Hay dos vías:

- **CSR propio:** el usuario genera su clave y su CSR (por ejemplo con OpenSSL) y sube el PEM. La plataforma nunca ve la clave privada.
- **Generado en la plataforma:** la plataforma crea la clave (RSA 2048, RSA 4096 o ECDSA P-256) y el CSR, y guarda la clave cifrada. Es la vía necesaria para firmar documentos y exportar PKCS#12.

En ambos casos se comprueba la firma del CSR (prueba de posesión de la clave) y se rechazan claves RSA de menos de 2048 bits.

### 3 y 4. Emisión y campos estándar

Al aprobar una solicitud se elige el tipo y la vigencia (1 a 825 días). El certificado incluye:

| Campo | Servidor | Cliente |
|---|---|---|
| Sujeto | El del CSR | El del CSR |
| Emisor | Sujeto de la CA | Sujeto de la CA |
| Vigencia | La elegida, nunca posterior a la de la CA | Igual |
| Nombres alternativos (SAN) | Los del CSR; si no hay, el CN | Los del CSR |
| `KeyUsage` | Firma digital, cifrado de clave (RSA) | Firma digital, no repudio |
| `ExtendedKeyUsage` | `serverAuth` | `clientAuth`, `emailProtection` |
| Otros | `BasicConstraints` (no CA), identificadores de clave, punto de distribución de la CRL | Igual |

### 5. Listado y estados

| Estado | Condición |
|---|---|
| Vigente | Dentro de su periodo y a más de 30 días de vencer |
| Por vencer | Vence dentro del umbral de alerta (30 días por defecto) |
| Vencido | Pasó su fecha de vencimiento |
| Revocado | Fue revocado, sin importar las fechas |

### 6. Revocación y CRL

Revocar un certificado y emitir la nueva CRL ocurren en la misma transacción, de modo que la CRL publicada siempre refleja todas las revocaciones. La CRL es X.509 v2, lleva número de CRL incremental y el motivo de cada revocación, y se descarga en PEM o DER. La revocación no se puede deshacer.

La publicación de una CRL caducada la renueva mientras la CA esté vigente. La
validación rechaza información de revocación caducada. La fila de CA serializa
la numeración de CRL en PostgreSQL. El caso
`test_expired_crl_is_rejected_and_renewed_on_publication` comprueba ambas fases.

### 7. Validación

Se sube un certificado (PEM o DER) y la plataforma devuelve un veredicto con cinco comprobaciones independientes:

1. **Emisor:** coincide con el sujeto de la CA.
2. **Firma:** verifica con la clave pública de la CA.
3. **Vigencia:** la fecha actual está dentro del periodo.
4. **Cadena de confianza:** el certificado encadena con la raíz, y la raíz es una CA autofirmada y vigente.
5. **Revocación:** el número de serie no figura en la CRL vigente.

### 8, 9 y 10. Firma y verificación de documentos

La firma es **separada**: el documento no se modifica y se genera un archivo `.sig` aparte. El `.sig` es un JSON con el hash SHA-256 firmado, la firma, el algoritmo, la fecha y el certificado del firmante.

Al verificar se sube el documento junto con su `.sig`, y hay cuatro veredictos posibles:

| Veredicto | Significado |
|---|---|
| Firma válida e íntegra | El documento es idéntico al firmado y el certificado firmante es válido |
| Documento alterado | La firma es auténtica, pero el contenido cambió después de firmarse |
| Firma inválida | La firma no corresponde al certificado: el `.sig` fue manipulado |
| Firmante no confiable | El documento está íntegro, pero el certificado está revocado, vencido o no es de esta CA |

Solo pueden firmar los certificados de cliente vigentes cuya clave privada guarda la plataforma.

También se comprueba la confianza de su cadena y CRL antes de firmar. La fecha
declarada no tiene sello de tiempo; el formato `.sig` no autentica el nombre ni
la fecha del sobre. La versión y el algoritmo declarado deben ser compatibles.

## Regresiones de la entrega final

- `test_expired_root_rejects_issuance_cleanly`: CA vencida produce HTTP 422.
- `test_unicode_exports_and_signature_download`: PEM, DER, cadena, PKCS#12 y firma con nombres Unicode.
- `test_expired_crl_is_rejected_and_renewed_on_publication`: rechazo de CRL vencida y renovación.
- `test_stale_crl_prevents_document_signing`: no se firma con confianza de revocación caducada.
- `test_document_upload_limit`: rechazo HTTP 413 por tamaño excesivo.
- `test_signature_version_and_algorithm_are_checked`: no se aceptan versiones o algoritmos inventados.

### 11. Exportación

| Qué | Formatos |
|---|---|
| Certificado de la CA | PEM, DER |
| Clave pública de la CA | PEM, DER (`SubjectPublicKeyInfo`) |
| Certificado emitido | PEM, DER, cadena completa (PEM) |
| Certificado + clave privada + CA | PKCS#12 (`.p12`) protegido con contraseña |
| CRL | PEM, DER |

### 12. Alertas

El panel muestra los certificados vigentes que vencen dentro del umbral, ordenados del más urgente al menos urgente. El umbral se puede cambiar en pantalla (7, 15, 30, 60 o 90 días). También avisa si el propio certificado raíz está por vencer.
