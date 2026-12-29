import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { Loading } from "@/components/ui";
import { t, tk } from "@/lib/i18n";

/** Administration pages, listed in the sidebar (AppLayout); the open one gives the page its title. */
export const ADMIN_PAGES = [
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
  const { pathname } = useLocation();
  if (!me)
    return (
      <Loading />
    );
  if (!me.user.is_superadmin) return <Navigate to="/app" replace />;
  // a detail page (one user) shows its own title
  const page = ADMIN_PAGES.find((p) => p.to === pathname.replace(/\/$/, ""));
  return (
    <div>
      {page && <h1 className="ui-hello mb-5">{t(page.label)}</h1>}
      <Outlet />
    </div>
  );
}
