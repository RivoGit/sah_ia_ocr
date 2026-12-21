import clsx from "clsx";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Building2, Check, ChevronsUpDown, Lock, Search, Settings2 } from "lucide-react";
import { useAuth } from "@/lib/auth";
import { t } from "@/lib/i18n";

/** Organisation ouverte et changement d'organisation, sous le logo. Absent sous le plan Pro (une seule organisation, rien à gérer). */
export default function OrgSwitcher() {
  const { me, isOwner, switchOrg } = useAuth();
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    setQ("");
    const out = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", out);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", out);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  if (!me?.workspace) return null;
  const menu = me.organizations.length > 1 || me.account.can_manage;
  if (!menu && isOwner) return null;
  const shown = me.organizations.filter((o) => o.name.toLowerCase().includes(q.trim().toLowerCase()));

  return (
    <div ref={box} className="relative mx-3 mb-4">
      <button
        className={clsx("flex w-full items-center gap-2.5 rounded-sm border border-line bg-paper px-3 py-2.5 text-left transition", menu && "hover:border-brand-300")}
        disabled={!menu}
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        title={me.workspace.name}
      >
        <Building2 className="h-4 w-4 shrink-0 text-brand" strokeWidth={1.7} />
        <span className="min-w-0 flex-1">
          <span className="block text-[11px] text-muted">{t("Organisation")}</span>
          <span className="block truncate text-sm text-ink">{me.workspace.name}</span>
        </span>
        {menu && <ChevronsUpDown className="h-3.5 w-3.5 shrink-0 text-muted" />}
      </button>
      {open && (
        <div className="absolute inset-x-0 top-full z-30 mt-1 overflow-hidden rounded-sm border border-line bg-paper shadow-lift">
          {me.organizations.length > 8 && (
            <div className="relative border-b border-line">
              <Search className="pointer-events-none absolute left-3 top-3 h-3.5 w-3.5 text-muted" />
              <input className="w-full bg-transparent py-2.5 pl-9 pr-3 text-sm text-ink outline-none" autoFocus placeholder={t("Rechercher…")} aria-label={t("Rechercher…")} value={q} onChange={(e) => setQ(e.target.value)} />
            </div>
          )}
          <div className="max-h-64 overflow-y-auto py-1">
            {shown.map((o) => (
              <button
                key={o.id}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm text-ink hover:bg-surface"
                aria-current={o.id === me.workspace?.id}
                onClick={() => {
                  setOpen(false);
                  if (o.id !== me.workspace?.id) switchOrg(o.id);
                }}
              >
                <span className="min-w-0 flex-1 truncate">{o.name}</span>
                {o.read_only && <Lock className="h-3.5 w-3.5 shrink-0 text-warn" aria-label={t("Lecture seule")} />}
                {o.id === me.workspace?.id && <Check className="h-4 w-4 shrink-0 text-brand" />}
              </button>
            ))}
            {!shown.length && <div className="px-3 py-2 text-sm text-muted">{t("Aucun résultat.")}</div>}
          </div>
          {me.account.can_manage && (
            <Link to="/app/organizations" onClick={() => setOpen(false)} className="flex items-center gap-2 border-t border-line px-3 py-2.5 text-sm text-brand hover:bg-surface">
              <Settings2 className="h-3.5 w-3.5" /> {t("Gérer les organisations")}
            </Link>
          )}
        </div>
      )}
    </div>
  );
}
