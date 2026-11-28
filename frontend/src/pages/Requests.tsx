import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { type CSR, type CertType, api } from "../api";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorBox,
  Field,
  FileInput,
  Input,
  Modal,
  PageHeader,
  Select,
  TD,
  TH,
  TYPE_LABEL,
  fmtDateTime,
} from "../ui";

const splitList = (text: string) =>
  text
    .split(/[\s,;]+/)
    .map((v) => v.trim())
    .filter(Boolean);

function TypeSelect({ value, onChange }: { value: CertType; onChange: (v: CertType) => void }) {
  return (
    <Select value={value} onChange={(e) => onChange(e.target.value as CertType)}>
      <option value="server">Servidor (TLS)</option>
      <option value="client">Cliente (autenticación y firma)</option>
    </Select>
  );
}

function GenerateForm({ onDone }: { onDone: () => void }) {
  const [form, setForm] = useState({
    common_name: "",
    organization: "",
    country: "PE",
    cert_type: "server" as CertType,
    key_algorithm: "rsa2048",
    dns: "",
    ips: "",
    emails: "",
  });
  const set = (patch: Partial<typeof form>) => setForm({ ...form, ...patch });
  const generate = useMutation({
    mutationFn: () =>
      api.generateCSR({
        common_name: form.common_name,
        organization: form.organization || null,
        country: form.country || null,
        cert_type: form.cert_type,
        key_algorithm: form.key_algorithm,
        san_dns: splitList(form.dns),
        san_ips: splitList(form.ips),
        san_emails: splitList(form.emails),
      }),
    onSuccess: onDone,
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    generate.mutate();
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <p className="text-sm text-slate-600">
        La plataforma genera el par de claves y el CSR. La clave privada queda cifrada en el servidor, lo que permite
        exportar un PKCS#12 y firmar documentos con el certificado.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nombre común (CN)" hint="Dominio del servidor o nombre de la persona">
          <Input required maxLength={64} value={form.common_name} onChange={(e) => set({ common_name: e.target.value })} />
        </Field>
        <Field label="Tipo de certificado">
          <TypeSelect value={form.cert_type} onChange={(cert_type) => set({ cert_type })} />
        </Field>
        <Field label="Organización (O)">
          <Input maxLength={64} value={form.organization} onChange={(e) => set({ organization: e.target.value })} />
        </Field>
        <div className="grid grid-cols-2 gap-4">
          <Field label="País (C)">
            <Input maxLength={2} pattern="[A-Za-z]{2}" value={form.country} onChange={(e) => set({ country: e.target.value })} />
          </Field>
          <Field label="Clave">
            <Select value={form.key_algorithm} onChange={(e) => set({ key_algorithm: e.target.value })}>
              <option value="rsa2048">RSA 2048</option>
              <option value="rsa4096">RSA 4096</option>
              <option value="ecp256">ECDSA P-256</option>
            </Select>
          </Field>
        </div>
      </div>
      <fieldset className="rounded-lg border border-slate-200 p-4">
        <legend className="px-1 text-sm font-medium text-slate-700">Nombres alternativos (SAN)</legend>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="DNS" hint="Separados por coma">
            <Input placeholder="web.lab, www.web.lab" value={form.dns} onChange={(e) => set({ dns: e.target.value })} />
          </Field>
          <Field label="Direcciones IP">
            <Input placeholder="10.0.0.5" value={form.ips} onChange={(e) => set({ ips: e.target.value })} />
          </Field>
          <Field label="Correos">
            <Input placeholder="ana@lab.pe" value={form.emails} onChange={(e) => set({ emails: e.target.value })} />
          </Field>
        </div>
      </fieldset>
      <ErrorBox error={generate.error} />
      <Button type="submit" disabled={generate.isPending}>
        {generate.isPending ? "Generando…" : "Generar clave y CSR"}
      </Button>
    </form>
  );
}

function UploadForm({ onDone }: { onDone: () => void }) {
  const [pem, setPem] = useState("");
  const [certType, setCertType] = useState<CertType>("server");
  const submitCsr = useMutation({ mutationFn: () => api.submitCSR(pem, certType), onSuccess: onDone });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    submitCsr.mutate();
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <p className="text-sm text-slate-600">
        Sube un CSR (PKCS#10 en PEM) generado por ti, por ejemplo con <code>openssl req -new</code>. Tu clave privada
        nunca sale de tu equipo.
      </p>
      <Field label="Archivo CSR">
        <FileInput accept=".csr,.pem,.req,.txt" onFile={async (file) => setPem(file ? await file.text() : "")} />
      </Field>
      <Field label="…o pega el contenido PEM">
        <textarea
          required
          rows={7}
          value={pem}
          onChange={(e) => setPem(e.target.value)}
          placeholder="-----BEGIN CERTIFICATE REQUEST-----"
          className="block w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-xs shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
        />
      </Field>
      <div className="max-w-xs">
        <Field label="Tipo de certificado">
          <TypeSelect value={certType} onChange={setCertType} />
        </Field>
      </div>
      <ErrorBox error={submitCsr.error} />
      <Button type="submit" disabled={submitCsr.isPending}>
        Enviar solicitud
      </Button>
    </form>
  );
}

function ApproveModal({ csr, onClose }: { csr: CSR; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [days, setDays] = useState(365);
  const [certType, setCertType] = useState<CertType>(csr.cert_type);
  const [reason, setReason] = useState("");
  const done = () => {
    queryClient.invalidateQueries();
    onClose();
  };
  const approve = useMutation({ mutationFn: () => api.approveCSR(csr.id, days, certType), onSuccess: done });
  const reject = useMutation({ mutationFn: () => api.rejectCSR(csr.id, reason), onSuccess: done });
  const busy = approve.isPending || reject.isPending;

  return (
    <Modal title={`Solicitud n.º ${csr.id}: ${csr.common_name}`} onClose={onClose}>
      <dl className="mb-5 space-y-1 text-sm">
        <div>
          <dt className="inline font-medium text-slate-500">Sujeto: </dt>
          <dd className="inline break-all">{csr.subject}</dd>
        </div>
        <div>
          <dt className="inline font-medium text-slate-500">Nombres alternativos: </dt>
          <dd className="inline break-all">{csr.san.join(", ") || "ninguno"}</dd>
        </div>
        <div>
          <dt className="inline font-medium text-slate-500">Clave: </dt>
          <dd className="inline">
            {csr.key_algorithm} · {csr.has_private_key ? "generada en la plataforma" : "en poder del solicitante"}
          </dd>
        </div>
      </dl>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Tipo de certificado">
          <TypeSelect value={certType} onChange={setCertType} />
        </Field>
        <Field label="Vigencia (días)" hint="Máximo 825">
          <Input type="number" min={1} max={825} value={days} onChange={(e) => setDays(Number(e.target.value))} />
        </Field>
      </div>
      <div className="mt-4">
        <Field label="Motivo del rechazo (solo si se rechaza)">
          <Input maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
        </Field>
      </div>
      <div className="mt-4">
        <ErrorBox error={approve.error ?? reject.error} />
      </div>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" disabled={busy} onClick={() => reject.mutate()}>
          Rechazar
        </Button>
        <Button disabled={busy} onClick={() => approve.mutate()}>
          Emitir certificado
        </Button>
      </div>
    </Modal>
  );
}

const CSR_STATUS = {
  pending: { tone: "indigo", label: "Pendiente" },
  approved: { tone: "green", label: "Aprobada" },
  rejected: { tone: "red", label: "Rechazada" },
} as const;

export default function Requests() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"generate" | "upload">("generate");
  const [formKey, setFormKey] = useState(0);
  const [selected, setSelected] = useState<CSR | null>(null);
  const list = useQuery({ queryKey: ["csr"], queryFn: api.csrList });
  const created = () => {
    queryClient.invalidateQueries();
    setFormKey((k) => k + 1); // reinicia el formulario
  };

  return (
    <>
      <PageHeader title="Solicitudes de certificado" subtitle="Recepción de CSR y emisión de certificados de servidor y de cliente" />

      <Card className="mb-6">
        <div role="tablist" className="mb-5 flex gap-1 border-b border-slate-200">
          {(
            [
              ["generate", "Generar en la plataforma"],
              ["upload", "Subir un CSR propio"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
              className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
                tab === key ? "border-indigo-600 text-indigo-700" : "border-transparent text-slate-500 hover:text-slate-700"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        {tab === "generate" ? <GenerateForm key={formKey} onDone={created} /> : <UploadForm key={formKey} onDone={created} />}
      </Card>

      <Card title="Solicitudes recibidas">
        <ErrorBox error={list.error} />
        {list.data?.length === 0 ? (
          <Empty>Aún no hay solicitudes.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead>
                <tr>
                  <th className={TH}>N.º</th>
                  <th className={TH}>Nombre</th>
                  <th className={TH}>Tipo</th>
                  <th className={TH}>Clave</th>
                  <th className={TH}>Recibida</th>
                  <th className={TH}>Estado</th>
                  <th className={TH}></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {list.data?.map((csr) => (
                  <tr key={csr.id}>
                    <td className={`${TD} tabular-nums text-slate-500`}>{csr.id}</td>
                    <td className={`${TD} font-medium text-slate-900`}>{csr.common_name}</td>
                    <td className={TD}>{TYPE_LABEL[csr.cert_type]}</td>
                    <td className={TD}>{csr.key_algorithm}</td>
                    <td className={TD}>{fmtDateTime(csr.created_at)}</td>
                    <td className={TD}>
                      <Badge tone={CSR_STATUS[csr.status].tone}>{CSR_STATUS[csr.status].label}</Badge>
                      {csr.reject_reason && <span className="ml-2 text-xs text-slate-500">{csr.reject_reason}</span>}
                    </td>
                    <td className={`${TD} text-right`}>
                      {csr.status === "pending" && (
                        <Button variant="secondary" onClick={() => setSelected(csr)}>
                          Revisar
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {selected && <ApproveModal csr={selected} onClose={() => setSelected(null)} />}
    </>
  );
}
