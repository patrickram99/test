import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { api, links } from "../api";
import { Button, Card, DataList, ErrorBox, Field, Input, LinkButton, PageHeader, fmtDateTime } from "../ui";

function InitForm() {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    common_name: "CA Raíz de Laboratorio",
    organization: "Laboratorio PKI",
    country: "PE",
    validity_years: 10,
  });
  const init = useMutation({
    mutationFn: () => api.initCA({ ...form, country: form.country || null, organization: form.organization || null }),
    onSuccess: () => queryClient.invalidateQueries(),
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    init.mutate();
  };

  return (
    <Card title="Crear la autoridad certificadora raíz" className="max-w-xl">
      <p className="mb-4 text-sm text-slate-600">
        Se generará un par de claves RSA y un certificado raíz autofirmado. La clave privada se guarda cifrada en el
        servidor y nunca se expone. Esta operación solo se realiza una vez.
      </p>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Nombre común (CN)">
          <Input required maxLength={64} value={form.common_name} onChange={(e) => setForm({ ...form, common_name: e.target.value })} />
        </Field>
        <Field label="Organización (O)">
          <Input maxLength={64} value={form.organization} onChange={(e) => setForm({ ...form, organization: e.target.value })} />
        </Field>
        <div className="grid grid-cols-2 gap-4">
          <Field label="País (C)" hint="Código de 2 letras">
            <Input maxLength={2} pattern="[A-Za-z]{2}" value={form.country} onChange={(e) => setForm({ ...form, country: e.target.value })} />
          </Field>
          <Field label="Vigencia (años)">
            <Input type="number" min={1} max={30} required value={form.validity_years} onChange={(e) => setForm({ ...form, validity_years: Number(e.target.value) })} />
          </Field>
        </div>
        <ErrorBox error={init.error} />
        <Button type="submit" disabled={init.isPending}>
          {init.isPending ? "Generando claves…" : "Crear CA raíz"}
        </Button>
      </form>
    </Card>
  );
}

export default function Authority() {
  const queryClient = useQueryClient();
  const status = useQuery({ queryKey: ["ca"], queryFn: api.ca });
  const crl = useQuery({ queryKey: ["crl"], queryFn: api.crl, enabled: !!status.data?.initialized });
  const regenerate = useMutation({
    mutationFn: api.regenerateCRL,
    onSuccess: () => queryClient.invalidateQueries(),
  });
  const ca = status.data?.ca;

  return (
    <>
      <PageHeader title="Autoridad certificadora" subtitle="Certificado raíz, clave pública y lista de revocación" />
      <ErrorBox error={status.error} />
      {status.data && !ca && <InitForm />}
      {ca && (
        <div className="space-y-6">
          <Card title="Certificado raíz">
            <DataList
              items={[
                ["Sujeto", ca.subject],
                ["Número de serie", <code>{ca.serial}</code>],
                ["Algoritmo", ca.key_algorithm],
                ["Válido desde", fmtDateTime(ca.not_before)],
                ["Válido hasta", `${fmtDateTime(ca.not_after)} (${ca.days_remaining} días)`],
                ["Huella SHA-256", <code className="text-xs">{ca.fingerprint_sha256}</code>],
              ]}
            />
            <div className="mt-5 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
              <LinkButton href={links.caCert("pem")}>Certificado (PEM)</LinkButton>
              <LinkButton href={links.caCert("der")}>Certificado (DER)</LinkButton>
              <LinkButton href={links.caKey("pem")}>Clave pública (PEM)</LinkButton>
              <LinkButton href={links.caKey("der")}>Clave pública (DER)</LinkButton>
            </div>
          </Card>

          <Card title="Lista de revocación (CRL)">
            {crl.data && (
              <DataList
                items={[
                  ["Número de CRL", crl.data.crl_number],
                  ["Certificados revocados", crl.data.revoked_count],
                  ["Emitida", fmtDateTime(crl.data.this_update)],
                  ["Próxima actualización", fmtDateTime(crl.data.next_update)],
                ]}
              />
            )}
            <p className="mt-3 text-sm text-slate-500">
              La CRL se vuelve a emitir automáticamente cada vez que se revoca un certificado.
            </p>
            <ErrorBox error={regenerate.error} />
            <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
              <LinkButton href={links.crl("pem")}>CRL (PEM)</LinkButton>
              <LinkButton href={links.crl("der")}>CRL (DER)</LinkButton>
              <Button variant="secondary" disabled={regenerate.isPending} onClick={() => regenerate.mutate()}>
                Emitir CRL ahora
              </Button>
            </div>
          </Card>
        </div>
      )}
    </>
  );
}
