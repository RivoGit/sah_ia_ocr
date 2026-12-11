import clsx from "clsx";
import { Navigate, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { Spinner } from "@/components/ui";
import { t, tk } from "@/lib/i18n";

const TABS = [
  { to: "/app/admin", label: tk("Vue d'ensemble"), end: true },
  { to: "/app/admin/users", label: tk("Utilisateurs") },
  { to: "/app/admin/documents", label: tk("Documents") },
  { to: "/app/admin/plans", label: tk("Plans & tarifs") },
  { to: "/app/admin/templates", label: tk("Modèles système") },
  { to: "/app/admin/payments", label: tk("Paiements") },
  { to: "/app/admin/audit", label: tk("Journal d'audit") },
];

export default function AdminLayout() {
  const { me } = useAuth();
  if (!me)
    return (
      <div className="grid h-64 place-items-center text-muted">
        <Spinner className="h-6 w-6" />
      </div>
    );
  if (!me.user.is_superadmin) return <Navigate to="/app" replace />;
  return (
    <div>
      <div className="mb-2 flex items-center gap-2">
        <span className="badge bg-ink text-paper dark:bg-brand dark:text-white">{t("Super-admin")}</span>
        <span className="eyebrow">{t("Administration")}</span>
      </div>
      <nav className="mb-8 flex gap-1 overflow-x-auto border-b border-line">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.end}
            className={({ isActive }) =>
              clsx(
                "-mb-px whitespace-nowrap border-b-2 px-3.5 py-2.5 text-sm transition",
                isActive ? "border-brand font-medium text-brand" : "border-transparent text-muted hover:text-ink",
              )
            }
          >
            {t(tab.label)}
          </NavLink>
        ))}
      </nav>
      <Outlet />
    </div>
  );
}
