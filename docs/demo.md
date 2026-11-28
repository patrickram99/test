# Guion de demostración

Recorrido de unos diez minutos que pasa por los 12 requisitos. Parte de una instalación limpia en <http://localhost:8080>.

## 1. Crear la CA raíz (requisito 1)

1. Abre **Autoridad (CA)**.
2. Deja los valores propuestos y pulsa **Crear CA raíz**. Tarda unos segundos porque genera una clave RSA de 4096 bits.
3. Muestra el sujeto, la vigencia, la huella y la CRL n.º 1, aún sin revocados.

![CA](capturas/02-ca.png)

## 2. Solicitar certificados (requisito 2)

En **Solicitudes (CSR)**, pestaña **Generar en la plataforma**:

1. Cliente: CN `Ana Torres`, tipo **Cliente**, correo `ana@lab.pe`.
2. Servidor: CN `web.lab`, tipo **Servidor**, DNS `web.lab, www.web.lab`.

En la pestaña **Subir un CSR propio**, sube un CSR creado con OpenSSL:

```bash
openssl req -new -newkey rsa:2048 -nodes -keyout ext.key \
  -subj "/CN=externo.lab" -addext "subjectAltName=DNS:externo.lab" -out ext.csr
```

![Solicitudes](capturas/03-solicitudes.png)

## 3. Emitir (requisitos 3 y 4)

Pulsa **Revisar** en cada solicitud y luego **Emitir certificado**. Para `web.lab` cambia la vigencia a **10 días**, así aparecerá después en las alertas.

## 4. Listar (requisito 5)

En **Certificados** se ven los tres, con `web.lab` marcado **Por vencer**. Abre uno con **Ver** para mostrar sujeto, emisor, vigencia y nombres alternativos.

![Certificados](capturas/05-certificados.png)

## 5. Exportar (requisito 11)

En el detalle de `Ana Torres` descarga el PEM y un `.p12` con contraseña. En **Autoridad (CA)** descarga el certificado raíz. Comprueba con OpenSSL que la cadena es correcta:

```bash
openssl verify -CAfile ca.crt.pem "Ana Torres.crt.pem"
```

![Detalle](capturas/06-detalle.png)

## 6. Firmar y verificar (requisitos 8, 9 y 10)

En **Firmar y verificar**:

1. Firma un archivo cualquiera con el certificado `Ana Torres` y descarga el `.sig`.
2. Verifica el mismo archivo con su `.sig`: **Firma válida e íntegra**.
3. Cambia un carácter del archivo y verifica de nuevo: **Documento alterado**, con los dos hashes distintos.

![Documento alterado](capturas/08-documento-alterado.png)

## 7. Validar y revocar (requisitos 6 y 7)

1. En **Validar certificado** sube el PEM de `Ana Torres`: las cinco comprobaciones pasan.
2. En **Certificados**, abre `Ana Torres`, elige el motivo **Clave comprometida** y revoca.
3. Vuelve a validar el mismo PEM: falla la comprobación de revocación.
4. En **Autoridad (CA)** la CRL pasó al n.º 2 con un revocado. Descárgala y compruébalo con OpenSSL:

```bash
openssl verify -crl_check -CAfile ca.crt.pem -CRLfile ca.crl.pem "Ana Torres.crt.pem"
# error 23: certificate revoked
```

5. Verifica otra vez el documento firmado: ahora dice **Firmante no confiable**.

![Validación de un revocado](capturas/10-validar-revocado.png)

## 8. Alertas (requisito 12)

En **Panel** aparece `web.lab` entre las alertas de vencimiento. Cambia el umbral a 7 días y desaparece.

![Panel](capturas/12-panel.png)
