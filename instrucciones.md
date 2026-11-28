# Proyecto 8: "Autoridad Certificadora y Gestor de Firmas Digitales"

**Nivel:** 2

**Categorías:** PKI, Certificados X.509, Firmas Digitales

## Objetivo

Desarrollar una plataforma que opere como una autoridad certificadora de laboratorio, capaz de emitir, firmar, revocar y validar certificados digitales, y de firmar y verificar documentos, para trabajar de forma operativa los conceptos de PKI y firma digital de la Semana 16.

## Título del Software

CertAuthority

## Tecnologías sugeridas

- Lenguaje: Python
- Criptografía y certificados: cryptography (OpenSSL por debajo)
- Framework: FastAPI o Flask
- Base de datos: PostgreSQL
- Frontend: React o Vue.js
- Almacenamiento seguro de claves: archivos protegidos con permisos restringidos

## Requisitos Funcionales

1. Generar el par de claves y el certificado raíz de la autoridad certificadora de laboratorio.
2. Recibir solicitudes de firma de certificado (CSR) de los usuarios.
3. Emitir certificados de servidor y de cliente firmados por la autoridad.
4. Incluir en los certificados los campos estándar (sujeto, emisor, vigencia y nombres alternativos).
5. Listar todos los certificados emitidos con su estado y fecha de vencimiento.
6. Revocar certificados y mantener una lista de revocación actualizada.
7. Validar un certificado comprobando su firma, su vigencia y su cadena de confianza.
8. Firmar digitalmente un documento cargado por el usuario usando una clave privada.
9. Verificar la firma digital de un documento y mostrar si es válida e íntegra.
10. Detectar y reportar si un documento fue alterado después de su firma.
11. Exportar certificados y la clave pública de la autoridad en los formatos estándar.
12. Alertar sobre certificados próximos a vencer.
