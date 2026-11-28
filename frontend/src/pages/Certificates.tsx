import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { type CertStatus, type Certificate, api, links } from "../api";
import {
  Button,
  Card,
  DataList,
  Empty,
  ErrorBox,
  Field,
  Input,
  LinkButton,
  Modal,
  PageHeader,
  Select,
  StatusBadge,
  TD,
  TH,
  TYPE_LABEL,
  fmtDate,
  fmtDateTime,
} from "../ui";

const REASONS: [string, string][] = [
  ["unspecified", "Sin especificar"],
  ["key_compromise", "Clave comprometida"],
  ["superseded", "Reemplazado por otro certificado"],
  ["affiliation_changed", "Cambio de afiliación"],
  ["cessation_of_operation", "Cese de operación"],
  ["privilege_withdrawn", "Privilegio retirado"],
];
const REASON_LABEL = Object.fromEntries(REASONS);

function Detail({ cert, onClose }: { cert: Certificate; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [password, setPassword] = useState("");
  const [reason, setReason] = useState("unspecified");
  const [confirming, setConfirming] = useState(false);
  const p12 = useMutation({ mutationFn: () => api.pkcs12(cert, password), onSuccess: () => setPassword("") });
  const revoke = useMutation({
    mutationFn: () => api.revoke(cert.id, reason),
    onSuccess: () => {
      queryClient.invalidateQueries();
      onClose();
    },
  });

  return (
    <Modal title={cert.common_name} onClose={onClose}>
      <DataList
        items={[
          ["Estado", <StatusBadge status={cert.status} />],
          ["Tipo", TYPE_LABEL[cert.cert_type]],
          ["Sujeto", cert.subject],
          ["Emisor", cert.issuer],
          ["Nombres alternativos", cert.san.join(", ") || "ninguno"],
          ["Número de serie", <code className="text-xs">{cert.serial}</code>],
          ["Clave", cert.key_algorithm],
          ["Válido desde", fmtDateTime(cert.not_before)],
          ["Válido hasta", fmtDateTime(cert.not_after)],
          ["Huella SHA-256", <code className="text-xs">{cert.fingerprint_sha256}</code>],
          ...(cert.revoked_at
            ? ([
                ["Revocado", `${fmtDateTime(cert.revoked_at)} · ${REASON_LABEL[cert.revocation_reason ?? ""] ?? cert.revocation_reason}`],
              ] as [string, string][])
            : []),
        ]}
      />

      <h3 className="mb-2 mt-6 text-sm font-semibold text-slate-900">Exportar</h3>
      <div className="flex flex-wrap gap-2">
        <LinkButton href={links.cert(cert.id, "pem")}>PEM</LinkButton>
        <LinkButton href={links.cert(cert.id, "der")}>DER</LinkButton>
        <LinkButton href={links.cert(cert.id, "chain")}>Cadena completa (PEM)</LinkButton>
      </div>
      {cert.has_private_key ? (
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <div className="w-64">
            <Field label="PKCS#12 con clave privada" hint="Contraseña para proteger el archivo (mín. 4 caracteres)">
              <Input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
            </Field>
          </div>
          <Button variant="secondary" className="mb-5" disabled={password.length < 4 || p12.isPending} onClick={() => p12.mutate()}>
            Descargar .p12
          </Button>
        </div>
      ) : (
        <p className="mt-3 text-sm text-slate-500">
          PKCS#12 no disponible: la clave privada está en poder del solicitante (CSR externo).
        </p>
      )}
      <ErrorBox error={p12.error} />

      {cert.status !== "revoked" && (
        <div className="mt-6 border-t border-slate-200 pt-4">
          <h3 className="mb-2 text-sm font-semibold text-slate-900">Revocar certificado</h3>
          <div className="flex flex-wrap items-end gap-2">
            <div className="w-64">
              <Field label="Motivo">
                <Select value={reason} onChange={(e) => setReason(e.target.value)}>
                  {REASONS.map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            {confirming ? (
              <>
                <Button variant="danger" disabled={revoke.isPending} onClick={() => revoke.mutate()}>
                  Confirmar revocación
                </Button>
                <Button variant="secondary" onClick={() => setConfirming(false)}>
                  Cancelar
                </Button>
              </>
            ) : (
              <Button variant="danger" onClick={() => setConfirming(true)}>
                Revocar
              </Button>
            )}
          </div>
          {confirming && <p className="mt-2 text-sm text-red-700">La revocación no se puede deshacer y se publica en la CRL.</p>}
          <div className="mt-2">
            <ErrorBox error={revoke.error} />
          </div>
        </div>
      )}
    </Modal>
  );
}

export default function Certificates() {
  const [filter, setFilter] = useState<CertStatus | "all">("all");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const list = useQuery({ queryKey: ["certificates"], queryFn: api.certificates });
  const rows = list.data?.filter((c) => filter === "all" || c.status === filter);
  const selected = list.data?.find((c) => c.id === selectedId);

  return (
    <>
      <PageHeader title="Certificados emitidos" subtitle="Estado, vencimiento, exportación y revocación">
        <label className="flex items-center gap-2 text-sm text-slate-600">
          Estado
          <Select value={filter} onChange={(e) => setFilter(e.target.value as CertStatus | "all")} className="!w-auto">
            <option value="all">Todos</option>
            <option value="valid">Vigentes</option>
            <option value="expiring">Por vencer</option>
            <option value="expired">Vencidos</option>
            <option value="revoked">Revocados</option>
          </Select>
        </label>
      </PageHeader>

      <Card>
        <ErrorBox error={list.error} />
        {rows?.length === 0 ? (
          <Empty>{list.data?.length ? "Ningún certificado con ese estado." : "Aún no se ha emitido ningún certificado."}</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead>
                <tr>
                  <th className={TH}>Nombre</th>
                  <th className={TH}>Tipo</th>
                  <th className={TH}>N.º de serie</th>
                  <th className={TH}>Emitido</th>
                  <th className={TH}>Vence</th>
                  <th className={TH}>Estado</th>
                  <th className={TH}></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows?.map((cert) => (
                  <tr key={cert.id}>
                    <td className={`${TD} font-medium text-slate-900`}>{cert.common_name}</td>
                    <td className={TD}>{TYPE_LABEL[cert.cert_type]}</td>
                    <td className={TD}>
                      <code className="text-xs text-slate-500" title={cert.serial}>
                        {cert.serial.slice(0, 12)}…
                      </code>
                    </td>
                    <td className={TD}>{fmtDate(cert.not_before)}</td>
                    <td className={TD}>
                      {fmtDate(cert.not_after)}
                      {(cert.status === "valid" || cert.status === "expiring") && (
                        <span className="ml-1.5 text-xs text-slate-500">({cert.days_remaining} días)</span>
                      )}
                    </td>
                    <td className={TD}>
                      <StatusBadge status={cert.status} />
                    </td>
                    <td className={`${TD} text-right`}>
                      <Button variant="secondary" onClick={() => setSelectedId(cert.id)}>
                        Ver
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {selected && <Detail cert={selected} onClose={() => setSelectedId(null)} />}
    </>
  );
}
