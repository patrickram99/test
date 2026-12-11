import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { type VerifyResult, api, links } from "../api";
import {
  Button,
  Card,
  CheckList,
  DataList,
  Empty,
  ErrorBox,
  Field,
  FileInput,
  LinkButton,
  PageHeader,
  Select,
  TD,
  TH,
  Verdict,
  fmtDateTime,
} from "../ui";

const VERDICTS: Record<VerifyResult["verdict"], { title: string; text: string }> = {
  valid: { title: "Firma válida e íntegra", text: "El documento no ha cambiado desde que se firmó y el firmante es de confianza." },
  altered: { title: "Documento alterado", text: "La firma es auténtica, pero el contenido del documento cambió después de firmarse." },
  invalid_signature: { title: "Firma inválida", text: "La firma no corresponde al certificado indicado: el archivo .sig fue manipulado." },
  untrusted: { title: "Firmante no confiable", text: "El documento está íntegro, pero el certificado del firmante no es válido." },
};

function SignCard() {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [certId, setCertId] = useState("");
  const certs = useQuery({ queryKey: ["certificates"], queryFn: api.certificates });
  const signers = certs.data?.filter(
    (c) => c.cert_type === "client" && c.has_private_key && (c.status === "valid" || c.status === "expiring"),
  );
  const sign = useMutation({
    mutationFn: () => api.sign(file!, Number(certId)),
    onSuccess: () => queryClient.invalidateQueries(),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    sign.mutate();
  };

  return (
    <Card title="Firmar un documento">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Documento" hint="Cualquier tipo de archivo. Se firma su resumen SHA-256.">
          <FileInput onFile={setFile} />
        </Field>
        <Field label="Certificado firmante" hint="Certificados de cliente vigentes cuya clave privada guarda la plataforma">
          <Select required value={certId} onChange={(e) => setCertId(e.target.value)}>
            <option value="">Selecciona un certificado…</option>
            {signers?.map((c) => (
              <option key={c.id} value={c.id}>
                {c.common_name} ({c.key_algorithm})
              </option>
            ))}
          </Select>
        </Field>
        {signers?.length === 0 && (
          <p className="text-sm text-amber-700">
            No hay certificados de cliente disponibles. Genera uno en «Solicitudes» con la opción «Generar en la plataforma».
          </p>
        )}
        <ErrorBox error={sign.error} />
        <Button type="submit" disabled={!file || !certId || sign.isPending}>
          Firmar documento
        </Button>
      </form>
      {sign.data && (
        <div role="status" className="mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <p className="font-semibold">✓ Documento firmado con {sign.data.algorithm}</p>
          <p className="mt-1 break-all">SHA-256: {sign.data.sha256}</p>
          <div className="mt-3">
            <LinkButton href={links.signature(sign.data.id)}>Descargar firma (.sig)</LinkButton>
          </div>
        </div>
      )}
    </Card>
  );
}

function VerifyCard() {
  const [file, setFile] = useState<File | null>(null);
  const [signature, setSignature] = useState<File | null>(null);
  const verify = useMutation({ mutationFn: () => api.verify(file!, signature!) });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    verify.mutate();
  };
  const result = verify.data;

  return (
    <Card title="Verificar una firma">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Documento">
          <FileInput onFile={setFile} />
        </Field>
        <Field label="Archivo de firma (.sig)">
          <FileInput accept=".sig,.json" onFile={setSignature} />
        </Field>
        <ErrorBox error={verify.error} />
        <Button type="submit" disabled={!file || !signature || verify.isPending}>
          Verificar
        </Button>
      </form>
      {result && (
        <div className="mt-4">
          <Verdict ok={result.valid} title={VERDICTS[result.verdict].title}>
            {VERDICTS[result.verdict].text}
          </Verdict>
          <div className="mt-3">
            <CheckList checks={result.checks} />
          </div>
          <div className="mt-3 border-t border-slate-100 pt-3">
            <DataList
              items={[
                ["Firmante", result.signer.subject],
                ["Fecha declarada (sin sello de tiempo)", fmtDateTime(result.signed_at)],
                ["Algoritmo", result.algorithm ?? "—"],
                ["SHA-256 firmado", <code className="text-xs">{result.signed_sha256}</code>],
                [
                  "SHA-256 del documento",
                  <code className={`text-xs ${result.signed_sha256 === result.document_sha256 ? "" : "text-red-700"}`}>
                    {result.document_sha256}
                  </code>,
                ],
              ]}
            />
          </div>
        </div>
      )}
    </Card>
  );
}

export default function Documents() {
  const signatures = useQuery({ queryKey: ["signatures"], queryFn: api.signatures });

  return (
    <>
      <PageHeader title="Firmar y verificar documentos" subtitle="Firma digital separada (.sig) con detección de alteraciones" />
      <div className="grid items-start gap-6 lg:grid-cols-2">
        <SignCard />
        <VerifyCard />
      </div>

      <Card title="Firmas realizadas" className="mt-6">
        <ErrorBox error={signatures.error} />
        {signatures.data?.length === 0 ? (
          <Empty>Aún no se ha firmado ningún documento.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead>
                <tr>
                  <th className={TH}>Documento</th>
                  <th className={TH}>Firmante</th>
                  <th className={TH}>Algoritmo</th>
                  <th className={TH}>Fecha</th>
                  <th className={TH}></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {signatures.data?.map((s) => (
                  <tr key={s.id}>
                    <td className={`${TD} font-medium text-slate-900`}>{s.filename}</td>
                    <td className={TD}>{s.signer}</td>
                    <td className={TD}>{s.algorithm}</td>
                    <td className={TD}>{fmtDateTime(s.signed_at)}</td>
                    <td className={`${TD} text-right`}>
                      <LinkButton href={links.signature(s.id)}>.sig</LinkButton>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
