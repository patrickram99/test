"""Genera el diccionario LaTeX desde los modelos reales de SQLAlchemy."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from app.database import Base
from app import models  # noqa: F401
from sqlalchemy.dialects import postgresql


def esc(value):
    value = str(value)
    for char, replacement in [('\\',r'\textbackslash{}'),('_',r'\_'),('&',r'\&'),('%',r'\%'),('#',r'\#')]:
        value = value.replace(char,replacement)
    return value


descriptions = {
    'id':'Identificador del registro; en la CA la aplicación fija el valor 1.',
    'subject':'Sujeto X.509 en notación RFC 4514.', 'issuer':'Emisor X.509 en notación RFC 4514.',
    'serial':'Número de serie representado en hexadecimal.', 'not_before':'Inicio de vigencia, almacenado en UTC.',
    'not_after':'Fin de vigencia, almacenado en UTC.', 'created_at':'Fecha de creación en UTC.',
    'pem':'Contenido público PEM: raíz, CSR, certificado o CRL según la tabla.',
    'common_name':'Nombre común utilizado para identificar al solicitante.',
    'san':'Lista JSON de nombres DNS, IP, correos u otros SAN admitidos.',
    'key_algorithm':'Descripción del algoritmo y tamaño o curva de la clave.',
    'cert_type':'Tipo funcional: server o client.', 'status':'Decisión del CSR: pending, approved o rejected.',
    'key_id':'Identificador del archivo de clave cifrada; no contiene la clave. NULL para CSR externos.',
    'reject_reason':'Motivo de rechazo del CSR.', 'decided_at':'Fecha de aprobación o rechazo en UTC.',
    'fingerprint_sha256':'Huella SHA-256 del certificado, en hexadecimal.',
    'revoked_at':'Fecha de revocación; NULL mientras no esté revocado.',
    'revocation_reason':'Código de motivo admitido por la API.',
    'csr_id':'Solicitud asociada; la unicidad impide dos certificados por CSR.',
    'crl_number':'Contador creciente de versiones de la lista de revocación.',
    'this_update':'Instante de emisión de la CRL en UTC.', 'next_update':'Límite de vigencia de la CRL en UTC.',
    'revoked_count':'Cantidad de series incluidas en la CRL.', 'filename':'Nombre del documento, limitado a 255 caracteres.',
    'sha256':'Resumen hexadecimal SHA-256 del documento original.',
    'algorithm':'Algoritmo de firma: RSA-PSS-SHA256 o ECDSA-SHA256.',
    'signature_b64':'Firma binaria codificada en Base64; no contiene el documento.',
    'certificate_id':'Certificado de cliente utilizado para firmar.', 'signed_at':'Fecha declarada por el servidor en UTC, sin sello de tiempo.'
}
output = [r'\section{Diccionario de datos}',
          'Generado desde los modelos de SQLAlchemy de esta entrega. Los tipos indicados corresponden a PostgreSQL. '
          'Los valores predeterminados descritos se aplican en la capa ORM; las migraciones no los declaran como DEFAULT de servidor. '
          'PK significa clave primaria; FK, clave foránea; UQ, unicidad; IDX, índice.']
for table in Base.metadata.sorted_tables:
    output.append(r'\subsection{\texttt{' + esc(table.name) + '}}')
    output.append(r'{\footnotesize\setlength{\tabcolsep}{3pt}\renewcommand{\arraystretch}{1.18}')
    output.append(r'\begin{longtable}{p{3.1cm}p{2.6cm}p{0.8cm}p{2.6cm}p{5.7cm}}\toprule Campo & Tipo & Nulo & Restricciones / valor inicial & Descripción\\\midrule\endhead')
    for col in table.columns:
        rules = []
        if col.primary_key: rules.append('PK')
        if col.unique: rules.append('UQ')
        if col.index: rules.append('IDX')
        for fk in col.foreign_keys: rules.append('FK: ' + fk.target_fullname)
        if col.default is not None:
            arg = col.default.arg
            rules.append('Inicial ORM: ' + (getattr(arg,'__name__','función') if callable(arg) else str(arg)))
        output.append(r'\texttt{' + esc(col.name) + '} & ' + esc(col.type.compile(dialect=postgresql.dialect())) +
                      ' & ' + ('Sí' if col.nullable else 'No') + ' & ' + esc('; '.join(rules) or 'Sin valor inicial') +
                      ' & ' + esc(descriptions.get(col.name,'Campo del modelo.')) + r'\\')
    output.append(r'\bottomrule\end{longtable}}')
output.append(r'\subsection{Tabla de infraestructura: alembic\_version} La herramienta Alembic mantiene '
              r'\texttt{version\_num VARCHAR(32) NOT NULL}, clave primaria. Identifica la migración vigente (\texttt{0001}); '
              'no es una entidad de negocio ni contiene certificados o claves.')
output.append(r'\subsection{Reglas adicionales} La API restringe tipos, longitudes y estados mediante Pydantic. '
              'La raíz única se obtiene por id=1 desde la aplicación; el esquema no agrega una FK desde certificados o CRL hacia esa fila. '
              'El estado de los certificados se calcula a partir de fechas y revocación: no existe una columna status en certificates. '
              'Las claves privadas y el contenido de los documentos no son columnas de estas tablas.')
target = ROOT / 'docs/entrega/latex/diccionario.tex'
target.parent.mkdir(parents=True,exist_ok=True)
target.write_text('\n'.join(output),encoding='utf-8')
print(f'Diccionario generado: {sum(len(t.columns) for t in Base.metadata.tables.values())} campos de negocio.')
