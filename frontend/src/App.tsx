import { useQuery } from "@tanstack/react-query";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { api } from "./api";
import Authority from "./pages/Authority";
import Certificates from "./pages/Certificates";
import Dashboard from "./pages/Dashboard";
import Documents from "./pages/Documents";
import Requests from "./pages/Requests";
import Validate from "./pages/Validate";

const NAV = [
  { to: "/", label: "Panel" },
  { to: "/autoridad", label: "Autoridad (CA)" },
  { to: "/solicitudes", label: "Solicitudes (CSR)" },
  { to: "/certificados", label: "Certificados" },
  { to: "/validar", label: "Validar certificado" },
  { to: "/documentos", label: "Firmar y verificar" },
];

export default function App() {
  const stats = useQuery({ queryKey: ["stats"], queryFn: api.stats });
  const pending = stats.data?.pending_csr ?? 0;

  return (
    <div className="min-h-screen md:flex">
      <aside className="shrink-0 border-b border-slate-200 bg-white md:min-h-screen md:w-60 md:border-b-0 md:border-r">
        <div className="px-5 py-5">
          <p className="text-lg font-bold text-indigo-700">CertAuthority</p>
          <p className="text-xs text-slate-500">CA de laboratorio · PKI y firmas</p>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-3 md:flex-col">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === "/"}
              className={({ isActive }) =>
                `flex items-center justify-between whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium ${
                  isActive ? "bg-indigo-50 text-indigo-700" : "text-slate-600 hover:bg-slate-100"
                }`
              }
            >
              {item.label}
              {item.to === "/solicitudes" && pending > 0 && (
                <span className="ml-2 rounded-full bg-indigo-600 px-1.5 text-xs text-white">{pending}</span>
              )}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 flex-1 px-4 py-6 sm:px-8">
        <div className="mx-auto max-w-6xl">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/autoridad" element={<Authority />} />
            <Route path="/solicitudes" element={<Requests />} />
            <Route path="/certificados" element={<Certificates />} />
            <Route path="/validar" element={<Validate />} />
            <Route path="/documentos" element={<Documents />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}
