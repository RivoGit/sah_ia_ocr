import clsx from "clsx";
import { useEffect, useRef, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { Building2, CreditCard, FileStack, LayoutDashboard, Lock, LogOut, MailWarning, Menu, Moon, Shapes, ShieldCheck, Sun, Table2, UserCog, X } from "lucide-react";
import { useMutation } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtInt } from "@/lib/format";
import { Logo } from "./Logo";
import { LangSwitch } from "./LangSwitch";
import OcrAssistant from "./OcrAssistant";
import OrgSwitcher from "./OrgSwitcher";
import { Alert, EmptyState, Spinner } from "./ui";
import { t, tk } from "@/lib/i18n";
import type { Me } from "@/lib/types";
import PriceAlert from "@/pages/admin/PriceAlert";
import { ADMIN_PAGES } from "@/pages/admin/AdminLayout";
import "./workspace.css";

/** show : visible selon le compte (organisation ouverte, propriétaire, plan). */
const NAV: { to: string; label: string; icon: typeof Shapes; end?: boolean; show?: (me: Me) => boolean }[] = [
  { to: "/app", label: tk("Tableau de bord"), icon: LayoutDashboard, end: true, show: (me) => !!me.workspace },
  { to: "/app/documents", label: tk("Documents"), icon: FileStack, show: (me) => !!me.workspace },
  { to: "/app/data", label: tk("Données"), icon: Table2, show: (me) => !!me.workspace },
  { to: "/app/templates", label: tk("Modèles"), icon: Shapes, show: (me) => !!me.workspace },
  { to: "/app/organizations", label: tk("Organisations"), icon: Building2, show: (me) => me.account.can_manage },
  { to: "/app/billing", label: tk("Crédits & abonnement"), icon: CreditCard, show: (me) => me.account.role === "owner" },
  { to: "/app/account", label: tk("Mon compte"), icon: UserCog },
  { to: "/app/admin", label: tk("Administration"), icon: ShieldCheck, show: (me) => me.user.is_superadmin },
];

/** Short screens: bring the administration links into view when they open. */
const reveal = (el: HTMLElement | null) => el?.scrollIntoView({ block: "nearest" });

/** Bandeau tant que l'adresse e-mail n'est pas confirmée (traitements bloqués). */
function VerifyBanner({ email }: { email: string }) {
  const resend = useMutation({ mutationFn: () => api("/auth/resend-verification", { method: "POST" }) });
  return (
    <div className="flex flex-wrap items-center gap-3 border-b border-star/30 bg-star/10 px-4 py-2.5 text-sm text-ink md:px-8">
      <MailWarning className="h-4 w-4 shrink-0 text-warn" strokeWidth={1.8} />
      <span className="flex-1">{t("Confirmez votre adresse {email} pour lancer des traitements : ouvrez le lien reçu par e-mail.", { email })}</span>
      {resend.isSuccess ? (
        <span className="text-ok">{t("E-mail envoyé.")}</span>
      ) : (
        <button className="link text-sm" disabled={resend.isPending} onClick={() => resend.mutate()}>
          {resend.isError ? (resend.error as Error).message : t("Renvoyer l'e-mail")}
        </button>
      )}
    </div>
  );
}

/** Mode clair par défaut ; seul un clic de l'utilisateur est enregistré (relu par public/theme-init.js). */
function useTheme() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  const choose = (next: boolean) => {
    document.documentElement.classList.toggle("dark", next);
    setDark(next);
    try {
      localStorage.setItem("sahia-theme-choice", next ? "dark" : "light");
    } catch {
      /* stockage indisponible */
    }
  };
  return [dark, choose] as const;
}

export default function AppLayout() {
  const { me, meError, isOwner, logout } = useAuth();
  const navigate = useNavigate();
  const [dark, setDark] = useTheme();
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const orgId = me?.workspace?.id;
  useEffect(() => setOpen(false), [location.pathname, orgId]);
  // le document affiché n'existe pas dans la nouvelle organisation : retour à la liste
  const lastOrg = useRef(orgId);
  useEffect(() => {
    if (lastOrg.current && orgId && lastOrg.current !== orgId && location.pathname.startsWith("/app/documents/")) navigate("/app/documents", { replace: true });
    lastOrg.current = orgId;
  }, [orgId, location.pathname, navigate]);

  const inAdmin = location.pathname.startsWith("/app/admin");
  const credits = me?.credits;
  const initials = (me?.user.full_name || me?.user.email || "?")
    .split(/[\s@.]+/)
    .slice(0, 2)
    .map((s) => s[0]?.toUpperCase())
    .join("");

  const sidebar = (
    <div className="flex h-full flex-col">
      <Link to="/app" className="px-5 pb-5 pt-5">
        <Logo />
      </Link>
      <OrgSwitcher />
      <nav className="min-h-0 flex-1 space-y-0.5 overflow-y-auto px-3 pb-3">
        {NAV.filter((n) => me && (!n.show || n.show(me))).map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              clsx("ui-nav", isActive && "is-on")
            }
          >
            <span className="ui-hex"><Icon className="h-[17px] w-[17px]" strokeWidth={1.7} /></span>
            {t(label)}
          </NavLink>
        ))}
        {inAdmin && me?.user.is_superadmin && (
          <div className="ws-sub" ref={reveal}>
            {ADMIN_PAGES.map((p) => (
              <NavLink key={p.to} to={p.to} end={p.end} className={({ isActive }) => clsx(isActive && "is-on")}>
                {t(p.label)}
              </NavLink>
            ))}
          </div>
        )}
      </nav>
      {credits && me?.workspace && !inAdmin && (
        <Link to={isOwner ? "/app/billing" : "/app"} className="mx-3 mb-3 block rounded-sm border border-line bg-paper px-3 py-2.5 transition hover:border-brand-300">
          <div className="flex items-center justify-between text-xs text-muted">
            <span>{t("Crédits disponibles")}</span>
            <span className="badge bg-star/15 px-2 text-[11px] text-warn">{me?.plan.name}</span>
          </div>
          <div className="mt-0.5 text-xl font-normal text-ink">{credits.unlimited ? t("Illimités") : fmtInt(Math.max(credits.available, 0))}</div>
          {credits.held > 0 && <div className="text-xs text-muted">{t("{n} réservés en cours", { n: fmtInt(credits.held) })}</div>}
        </Link>
      )}
      <div className="flex items-center justify-between border-t border-line px-5 pt-3 text-xs text-muted">
        <span>{t("Langue")}</span>
        <LangSwitch />
      </div>
      <div className="flex items-center gap-3 px-5 py-4">
        <div className="grid h-9 w-9 place-items-center rounded-full bg-brand-50 text-sm font-normal text-brand">{initials}</div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm text-ink">{me?.user.full_name || me?.workspace?.name}</div>
          <div className="truncate text-xs text-muted">{me?.user.email}</div>
        </div>
        <button className="btn-ghost p-2" onClick={() => setDark(!dark)} title={dark ? t("Mode clair") : t("Mode sombre")}>
          {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>
        <button className="btn-ghost p-2" onClick={logout} title={t("Se déconnecter")}>
          <LogOut className="h-4 w-4" />
        </button>
      </div>
    </div>
  );

  if (!me)
    return (
      <div className="grid h-full place-items-center p-6 text-muted">
        {meError ? <Alert tone="error">{meError.message}</Alert> : <Spinner className="h-6 w-6" />}
      </div>
    );

  // pages qui ne dépendent pas d'une organisation : toujours ouvertes
  const accountPage = /^\/app\/(account|admin|billing|organizations)\b/.test(location.pathname);
  const ownerPage = /^\/app\/(billing|organizations)\b/.test(location.pathname);
  const page =
    ownerPage && !isOwner ? (
      <Navigate to="/app" replace />
    ) : !me.workspace && !accountPage ? (
      <EmptyState
        icon={<Lock className="h-6 w-6" strokeWidth={1.6} />}
        title={me.account.blocked ? t("Accès indisponible") : t("Aucune organisation")}
        text={me.account.blocked || t("Le propriétaire du compte ne vous a donné accès à aucune organisation pour l'instant.")}
      />
    ) : (
      <Outlet key={orgId} />
    );

  return (
    <div className="ws flex h-full">
      <aside className="ws-side hidden w-[248px] shrink-0 border-r border-line lg:block">{sidebar}</aside>
      {open && (
        <div className="ui-veil fixed inset-0 z-40 bg-ink/40 lg:hidden" onClick={() => setOpen(false)}>
          <aside className="ui-drawer ws-side h-full w-[280px]" onClick={(e) => e.stopPropagation()}>
            {sidebar}
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between ws-side border-b border-line px-4 py-3 lg:hidden">
          <div className="flex min-w-0 items-center gap-3">
            <Logo compact />
            {me.organizations.length > 1 && <span className="truncate border-l border-line pl-3 text-sm text-ink-soft">{me.workspace?.name}</span>}
          </div>
          <button className="btn-ghost p-2" onClick={() => setOpen(!open)} aria-label={t("Menu")}>
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </header>
        {me.require_email_verification && !me.user.email_verified && <VerifyBanner email={me.user.email} />}
        {me.workspace?.read_only && (
          <div className="flex flex-wrap items-center gap-3 border-b border-star/30 bg-star/10 px-4 py-2.5 text-sm text-ink md:px-8">
            <Lock className="h-4 w-4 shrink-0 text-warn" strokeWidth={1.8} />
            <span className="flex-1">{t("« {name} » est en lecture seule : les organisations supplémentaires demandent le plan Pro.", { name: me.workspace.name })}</span>
            <Link to="/app/billing" className="link text-sm">{t("Voir les plans")}</Link>
          </div>
        )}
        <div className="flex min-h-0 flex-1 flex-col xl:flex-row">
          {me.user.is_superadmin && <PriceAlert />}
          <main className="relative min-h-0 min-w-0 flex-1 overflow-y-auto">
            <div key={location.pathname.split("/").slice(0, 3).join("/")} className="ui-page mx-auto max-w-[1680px] px-4 pb-32 pt-6 md:px-8 md:pt-7">
              {page}
            </div>
          </main>
        </div>
      </div>
      {/* kept mounted in the administration, only hidden: an open conversation is not lost */}
      {me.workspace && <div hidden={inAdmin}><OcrAssistant key={orgId} /></div>}
    </div>
  );
}
