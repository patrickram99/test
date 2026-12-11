# Seguridad

## Almacenamiento de claves

El enunciado pide "archivos protegidos con permisos restringidos". La plataforma aplica dos capas:

| Capa | Implementación |
|---|---|
| Permisos | Directorio de claves `0700`, cada archivo `0600`, propiedad de un usuario sin privilegios |
| Cifrado | Cada clave se guarda en PEM PKCS#8 cifrado con la passphrase `CA_KEY_PASSPHRASE` |

En Windows se utiliza una DACL en lugar de bits POSIX: `icacls` retira la
herencia y permite al SID del operador y a SYSTEM acceder al almacén. Las
pruebas comprueban el mecanismo correspondiente a cada sistema operativo.

Otras medidas:

- Los archivos se crean con `O_EXCL`, de modo que una clave nunca se sobrescribe por accidente.
- Las claves no se guardan en la base de datos ni se devuelven por la API. La única salida es el PKCS#12, que exige una contraseña elegida por el usuario.
- La clave privada de la CA no se puede exportar por ninguna vía.
- `.gitignore` excluye `.env`, `keys/` y los archivos `.key`, `.key.pem` y `.p12`.

La passphrase se entrega por variable de entorno. Si se pierde o se cambia, las claves ya guardadas quedan ilegibles.

## Algoritmos

| Uso | Algoritmo |
|---|---|
| Clave de la CA | RSA 4096 |
| Firma de certificados y CRL | RSA PKCS#1 v1.5 con SHA-256 |
| Claves de certificados emitidos | RSA 2048, RSA 4096 o ECDSA P-256 |
| Firma de documentos | RSA-PSS con SHA-256, o ECDSA con SHA-256 |
| Números de serie | Aleatorios de 159 bits |

## Validaciones de entrada

- Se verifica la firma de cada CSR antes de aceptarlo.
- Se rechazan claves RSA de menos de 2048 bits y tipos de clave distintos de RSA y ECDSA.
- Se rechazan claves ECDSA de menos de 256 bits.
- La vigencia de un certificado emitido nunca supera la de la CA.
- La emisión con CA vencida devuelve un error controlado. No se firma un documento si su cadena o CRL no son válidas.
- Una CRL vencida no permite un veredicto válido. Su publicación la renueva automáticamente; también puede renovarse manualmente.
- Los archivos subidos tienen un tamaño máximo (20 MB por defecto).
- Los nombres de archivo de las descargas se sanean antes de enviarse en las cabeceras.
- Se utiliza un nombre ASCII de respaldo y `filename*=UTF-8` para descargas Unicode.

El `.sig` versión 1 autentica el resumen del documento. El nombre y la fecha
declarada no están firmados; no son metadatos autenticados. La versión y el
algoritmo se validan y la interfaz identifica la fecha como carente de sello
de tiempo. El algoritmo mostrado se deriva de la clave, no de texto arbitrario.

## Limitaciones conocidas

Esta es una CA de laboratorio. No debe usarse para emitir certificados de producción.

| Limitación | Consecuencia |
|---|---|
| Sin autenticación ni roles | Cualquiera con acceso de red a la plataforma puede emitir, revocar y firmar. Debe ejecutarse solo en una red de confianza |
| La plataforma firma con claves que ella custodia | No hay no repudio real: quien opera la plataforma puede firmar en nombre de cualquier certificado de cliente generado en ella |
| Sin sello de tiempo confiable | La fecha del `.sig` la declara el servidor. Una firma hecha antes de revocar el certificado se reporta igualmente como "firmante no confiable" |
| Clave de la CA en disco, no en HSM | Quien obtenga el archivo y la passphrase controla la CA |
| Sin HTTPS propio | El despliegue de laboratorio sirve por HTTP; para exponerlo se necesita un proxy con TLS |
| Solo CRL, sin OCSP | El estado de revocación se consulta descargando la lista completa |
| El `.sig` es un formato propio | No es compatible con CMS/PKCS#7 ni con PAdES; solo esta plataforma lo verifica |
