export type CertType = "server" | "client";
export type CertStatus = "valid" | "expiring" | "expired" | "revoked";

export interface CA {
  subject: string;
  serial: string;
  not_before: string;
  not_after: string;
  days_remaining: number;
  fingerprint_sha256: string;
  key_algorithm: string;
  created_at: string;
}

export interface CAStatus {
  initialized: boolean;
  ca: CA | null;
}

export interface CSR {
  id: number;
  subject: string;
  common_name: string;
  san: string[];
  key_algorithm: string;
  cert_type: CertType;
  status: "pending" | "approved" | "rejected";
  has_private_key: boolean;
  reject_reason: string | null;
  created_at: string;
  decided_at: string | null;
  certificate_id: number | null;
  pem: string;
}

export interface Certificate {
  id: number;
  serial: string;
  subject: string;
  issuer: string;
  common_name: string;
  cert_type: CertType;
  san: string[];
  key_algorithm: string;
  fingerprint_sha256: string;
  not_before: string;
  not_after: string;
  status: CertStatus;
  days_remaining: number;
  has_private_key: boolean;
  revoked_at: string | null;
  revocation_reason: string | null;
  created_at: string;
  pem: string;
}

export interface CRL {
  crl_number: number;
  this_update: string;
  next_update: string;
  revoked_count: number;
}

export interface Check {
  key: string;
  label: string;
  ok: boolean | null;
  detail: string;
}

export interface CertSummary {
  subject: string;
  issuer: string;
  serial: string;
  not_before: string;
  not_after: string;
  san: string[];
  fingerprint_sha256: string;
  registered_id: number | null;
}

export interface ValidationResult {
  valid: boolean;
  checks: Check[];
  certificate: CertSummary;
}

export interface VerifyResult {
  verdict: "valid" | "altered" | "invalid_signature" | "untrusted";
  valid: boolean;
  altered: boolean;
  checks: Check[];
  document_sha256: string;
  signed_sha256: string;
  algorithm: string | null;
  signed_at: string | null;
  original_filename: string | null;
  signer: CertSummary;
  certificate_checks: Check[];
}

export interface Signature {
  id: number;
  filename: string;
  sha256: string;
  algorithm: string;
  certificate_id: number;
  signer: string;
  signed_at: string;
}

export interface Alerts {
  threshold_days: number;
  expiring: Certificate[];
  ca_expiring: boolean;
  ca_days_remaining: number | null;
}

export interface Stats {
  ca_initialized: boolean;
  certificates: Record<CertStatus | "total", number>;
  pending_csr: number;
  signatures: number;
  crl_number: number | null;
  alert_days: number;
}

async function fail(response: Response): Promise<never> {
  let message = `Error ${response.status}`;
  try {
    const body = await response.json();
    if (typeof body.detail === "string") message = body.detail;
    else if (Array.isArray(body.detail))
      message = body.detail
        .map((d: { loc?: string[]; msg: string }) => `${d.loc?.slice(1).join(".") ?? ""}: ${d.msg}`)
        .join("; ");
  } catch {
    /* respuesta sin JSON */
  }
  throw new Error(message);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, init);
  if (!response.ok) await fail(response);
  return response.json();
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

const form = (fields: Record<string, string | File>): RequestInit => {
  const data = new FormData();
  for (const [key, value] of Object.entries(fields)) data.append(key, value);
  return { method: "POST", body: data };
};

/** Descarga un archivo generado por un POST (p. ej. PKCS#12 con contraseña). */
async function postDownload(path: string, body: unknown, filename: string) {
  const response = await fetch(`/api${path}`, json(body));
  if (!response.ok) await fail(response);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export const api = {
  ca: () => request<CAStatus>("/ca"),
  initCA: (body: object) => request<CA>("/ca/init", json(body)),
  stats: () => request<Stats>("/stats"),
  alerts: (days: number) => request<Alerts>(`/alerts?days=${days}`),
  crl: () => request<CRL | null>("/crl"),
  regenerateCRL: () => request<CRL>("/crl/regenerate", { method: "POST" }),
  csrList: () => request<CSR[]>("/csr"),
  submitCSR: (pem: string, cert_type: CertType) => request<CSR>("/csr", json({ pem, cert_type })),
  generateCSR: (body: object) => request<CSR>("/csr/generate", json(body)),
  approveCSR: (id: number, validity_days: number, cert_type: CertType) =>
    request<Certificate>(`/csr/${id}/approve`, json({ validity_days, cert_type })),
  rejectCSR: (id: number, reason: string) => request<CSR>(`/csr/${id}/reject`, json({ reason })),
  certificates: () => request<Certificate[]>("/certificates"),
  revoke: (id: number, reason: string) =>
    request<Certificate>(`/certificates/${id}/revoke`, json({ reason })),
  pkcs12: (cert: Certificate, password: string) =>
    postDownload(`/certificates/${cert.id}/pkcs12`, { password }, `${cert.common_name}.p12`),
  validate: (input: { file?: File; pem?: string }) =>
    request<ValidationResult>(
      "/validate",
      form(input.file ? { file: input.file } : { pem: input.pem ?? "" }),
    ),
  sign: (file: File, certificateId: number) =>
    request<Signature>("/documents/sign", form({ file, certificate_id: String(certificateId) })),
  signatures: () => request<Signature[]>("/documents/signatures"),
  verify: (file: File, signature: File) =>
    request<VerifyResult>("/documents/verify", form({ file, signature })),
};

export const links = {
  caCert: (format: "pem" | "der") => `/api/ca/certificate?format=${format}`,
  caKey: (format: "pem" | "der") => `/api/ca/public-key?format=${format}`,
  crl: (format: "pem" | "der") => `/api/crl/download?format=${format}`,
  cert: (id: number, format: "pem" | "der" | "chain") =>
    `/api/certificates/${id}/download?format=${format}`,
  signature: (id: number) => `/api/documents/signatures/${id}/download`,
};
