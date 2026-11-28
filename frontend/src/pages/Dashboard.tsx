import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Card, Empty, ErrorBox, PageHeader, Select, TD, TH, TYPE_LABEL, fmtDate } from "../ui";

function Stat({ label, value, tone = "text-slate-900" }: { label: string; value: number | string; tone?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <p className="text-sm text-slate-500">{label}</p>
      <p className={`mt-1 text-3xl font-semibold tabular-nums ${tone}`}>{value}</p>
    </div>
  );
}

export default function Dashboard() {
  const [days, setDays] = useState(30);
  const stats = useQuery({ queryKey: ["stats"], queryFn: api.stats });
  const alerts = useQuery({ queryKey: ["alerts", days], queryFn: () => api.alerts(days) });
  const s = stats.data;

  return (
    <>
      <PageHeader title="Panel" subtitle="Estado general de la autoridad certificadora" />
      <ErrorBox error={stats.error ?? alerts.error} />

      {s && !s.ca_initialized && (
        <div className="mb-6 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          La autoridad certificadora aún no está inicializada.{" "}
          <Link to="/autoridad" className="font-semibold underline">
            Crear la CA raíz
          </Link>{" "}
          para empezar a emitir certificados.
        </div>
      )}

      {s && (
        <div className="mb-6 grid grid-cols-2 gap-4 lg:grid-cols-5">
          <Stat label="Vigentes" value={s.certificates.valid} tone="text-emerald-700" />
          <Stat label="Por vencer" value={s.certificates.expiring} tone="text-amber-700" />
          <Stat label="Vencidos" value={s.certificates.expired} />
          <Stat label="Revocados" value={s.certificates.revoked} tone="text-red-700" />
          <Stat label="Solicitudes pendientes" value={s.pending_csr} tone="text-indigo-700" />
        </div>
      )}

      <Card>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-slate-900">Alertas de vencimiento</h2>
          <label className="flex items-center gap-2 text-sm text-slate-600">
            Vencen en los próximos
            <Select value={days} onChange={(e) => setDays(Number(e.target.value))} className="!w-auto">
              {[7, 15, 30, 60, 90].map((d) => (
                <option key={d} value={d}>
                  {d} días
                </option>
              ))}
            </Select>
          </label>
        </div>

        {alerts.data?.ca_expiring && (
          <p role="alert" className="mb-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            El certificado raíz de la CA vence en {alerts.data.ca_days_remaining} días.
          </p>
        )}

        {alerts.data && alerts.data.expiring.length === 0 ? (
          <Empty>Ningún certificado vence en los próximos {days} días.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200">
              <thead>
                <tr>
                  <th className={TH}>Nombre</th>
                  <th className={TH}>Tipo</th>
                  <th className={TH}>Vence</th>
                  <th className={TH}>Días restantes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {alerts.data?.expiring.map((cert) => (
                  <tr key={cert.id}>
                    <td className={`${TD} font-medium text-slate-900`}>{cert.common_name}</td>
                    <td className={TD}>{TYPE_LABEL[cert.cert_type]}</td>
                    <td className={TD}>{fmtDate(cert.not_after)}</td>
                    <td className={`${TD} font-semibold tabular-nums ${cert.days_remaining <= 7 ? "text-red-700" : "text-amber-700"}`}>
                      {cert.days_remaining}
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
