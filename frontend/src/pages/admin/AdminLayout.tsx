import clsx from "clsx";
import { Navigate, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { Loading } from "@/components/ui";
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
      <Loading />
    );
  if (!me.user.is_superadmin) return <Navigate to="/app" replace />;
  return (
    <div>
      <h1 className="ui-hello mb-6">{t("Administration")}</h1>
      <nav className="mb-8 flex gap-1 overflow-x-auto shadow-[inset_0_-1px_rgb(var(--line))]">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.end}
            className={({ isActive }) =>
              clsx(
                "whitespace-nowrap border-b-2 px-3.5 py-3 text-[15px] transition",
                isActive ? "border-brand font-normal text-brand" : "border-transparent text-muted hover:text-ink",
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
