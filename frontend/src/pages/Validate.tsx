import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { api } from "../api";
import { Button, Card, CheckList, DataList, ErrorBox, Field, FileInput, PageHeader, Verdict, fmtDateTime } from "../ui";

export default function Validate() {
  const [file, setFile] = useState<File | null>(null);
  const [pem, setPem] = useState("");
  const validate = useMutation({ mutationFn: () => api.validate(file ? { file } : { pem }) });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    validate.mutate();
  };
  const result = validate.data;

  return (
    <>
      <PageHeader title="Validar certificado" subtitle="Comprueba la firma, la vigencia, la cadena de confianza y la revocación" />
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title="Certificado a validar">
          <form onSubmit={submit} className="space-y-4">
            <Field label="Archivo" hint="PEM o DER (.pem, .crt, .cer)">
              <FileInput accept=".pem,.crt,.cer,.der" onFile={setFile} />
            </Field>
            <Field label="…o pega el contenido PEM">
              <textarea
                rows={8}
                value={pem}
                disabled={!!file}
                onChange={(e) => setPem(e.target.value)}
                placeholder="-----BEGIN CERTIFICATE-----"
                className="block w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200 disabled:bg-slate-100"
              />
            </Field>
            <ErrorBox error={validate.error} />
            <Button type="submit" disabled={(!file && !pem.trim()) || validate.isPending}>
              Validar
            </Button>
          </form>
        </Card>

        {result && (
          <Card title="Resultado">
            <Verdict ok={result.valid} title={result.valid ? "Certificado válido" : "Certificado NO válido"} />
            <div className="mt-3">
              <CheckList checks={result.checks} />
            </div>
            <div className="mt-4 border-t border-slate-100 pt-4">
              <DataList
                items={[
                  ["Sujeto", result.certificate.subject],
                  ["Emisor", result.certificate.issuer],
                  ["Número de serie", <code className="text-xs">{result.certificate.serial}</code>],
                  ["Válido desde", fmtDateTime(result.certificate.not_before)],
                  ["Válido hasta", fmtDateTime(result.certificate.not_after)],
                  ["Nombres alternativos", result.certificate.san.join(", ") || "ninguno"],
                  [
                    "Registro",
                    result.certificate.registered_id
                      ? `Emitido por esta plataforma (n.º ${result.certificate.registered_id})`
                      : "No figura en el registro de esta plataforma",
                  ],
                ]}
              />
            </div>
          </Card>
        )}
      </div>
    </>
  );
}
